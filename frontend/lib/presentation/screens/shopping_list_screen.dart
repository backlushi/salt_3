import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:share_plus/share_plus.dart';
import 'package:intl/intl.dart';
import 'package:salt_on_kitchen/core/providers/dio_provider.dart';

final shoppingListProvider = StateNotifierProvider<ShoppingListNotifier, ShoppingListState>((ref) {
  return ShoppingListNotifier(ref);
});

class ShoppingListState {
  final List<Map<String, dynamic>> recipes; // Grouped by recipe
  final bool isLoading;
  final String? error;

  ShoppingListState({
    this.recipes = const [],
    this.isLoading = false,
    this.error,
  });

  ShoppingListState copyWith({
    List<Map<String, dynamic>>? recipes,
    bool? isLoading,
    String? error,
  }) {
    return ShoppingListState(
      recipes: recipes ?? this.recipes,
      isLoading: isLoading ?? this.isLoading,
      error: error ?? this.error,
    );
  }
}

class ShoppingListNotifier extends StateNotifier<ShoppingListState> {
  final Ref ref;

  ShoppingListNotifier(this.ref) : super(ShoppingListState()) {
    fetchShoppingList();
  }

  Future<void> fetchShoppingList() async {
    state = state.copyWith(isLoading: true);
    try {
      final apiService = ref.read(apiServiceProvider);
      final recipes = await apiService.fetchShoppingList();
      state = state.copyWith(recipes: recipes, isLoading: false, error: null);
    } catch (e) {
      state = state.copyWith(isLoading: false, error: 'Не удалось загрузить список: $e');
    }
  }

  Future<void> toggleItemPurchased(String recipeId, int itemId, bool isPurchased) async {
    try {
      final apiService = ref.read(apiServiceProvider);
      await apiService.updateShoppingListItem(itemId, isPurchased);
      // Refresh list
      await fetchShoppingList();
    } catch (e) {
      // Ignore errors for now
    }
  }

  Future<void> deleteRecipeFromList(String recipeId) async {
    try {
      final apiService = ref.read(apiServiceProvider);
      await apiService.deleteShoppingListByRecipe(recipeId);
      await fetchShoppingList();
    } catch (e) {
      state = state.copyWith(error: 'Не удалось удалить: $e');
    }
  }
}

/// Main screen - shows list of recipes with shopping lists
class ShoppingListScreen extends ConsumerWidget {
  const ShoppingListScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final shoppingListState = ref.watch(shoppingListProvider);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Список покупок'),
        actions: [
          IconButton(
            icon: const Icon(Icons.refresh),
            onPressed: () => ref.read(shoppingListProvider.notifier).fetchShoppingList(),
          ),
        ],
      ),
      body: shoppingListState.isLoading
          ? const Center(child: CircularProgressIndicator())
          : shoppingListState.error != null
              ? _buildErrorState(context, ref, shoppingListState.error!)
              : shoppingListState.recipes.isEmpty
                  ? _buildEmptyState()
                  : _buildRecipeList(context, ref, shoppingListState.recipes),
    );
  }

  Widget _buildErrorState(BuildContext context, WidgetRef ref, String error) {
    return Center(
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          const Icon(Icons.error_outline, size: 64, color: Colors.red),
          const SizedBox(height: 16),
          Text('Ошибка: $error', textAlign: TextAlign.center),
          const SizedBox(height: 16),
          ElevatedButton.icon(
            onPressed: () => ref.read(shoppingListProvider.notifier).fetchShoppingList(),
            icon: const Icon(Icons.refresh),
            label: const Text('Повторить'),
          ),
        ],
      ),
    );
  }

  Widget _buildEmptyState() {
    return const Center(
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Icon(Icons.shopping_cart_outlined, size: 64, color: Colors.grey),
          SizedBox(height: 16),
          Text('Список покупок пуст', style: TextStyle(fontSize: 18)),
          SizedBox(height: 8),
          Padding(
            padding: EdgeInsets.symmetric(horizontal: 32),
            child: Text(
              'Нажмите "Заказать" в деталях рецепта,\nчтобы создать список покупок',
              style: TextStyle(color: Colors.grey, fontSize: 14),
              textAlign: TextAlign.center,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildRecipeList(BuildContext context, WidgetRef ref, List<Map<String, dynamic>> recipes) {
    return RefreshIndicator(
      onRefresh: () => ref.read(shoppingListProvider.notifier).fetchShoppingList(),
      child: ListView.builder(
        padding: const EdgeInsets.all(16),
        itemCount: recipes.length,
        itemBuilder: (context, index) {
          final recipe = recipes[index];
          return _RecipeShoppingCard(
            recipe: recipe,
            onTap: () => _navigateToItems(context, recipe),
            onShare: () => _shareRecipeList(context, recipe),
            onDelete: () => _confirmDelete(context, ref, recipe),
          );
        },
      ),
    );
  }

  void _navigateToItems(BuildContext context, Map<String, dynamic> recipe) {
    Navigator.push(
      context,
      MaterialPageRoute(
        builder: (context) => ShoppingListItemsScreen(recipe: recipe),
      ),
    );
  }

  void _shareRecipeList(BuildContext context, Map<String, dynamic> recipe) {
    final title = recipe['recipe_title'] as String? ?? 'Рецепт';
    final items = recipe['items'] as List<dynamic>? ?? [];

    final buffer = StringBuffer();
    buffer.writeln('🛒 Список покупок');
    buffer.writeln('📌 $title');
    buffer.writeln('');

    for (final item in items) {
      final name = item['name'] as String? ?? '';
      final displayQty = item['display_quantity'] as String? ?? '';
      final store = item['store_suggestion'] as String? ?? '';
      final isPurchased = (item['is_purchased'] as int? ?? 0) == 1;

      if (isPurchased) {
        buffer.writeln('  ✅ $name — $displayQty');
      } else {
        buffer.writeln('  ☐ $name — $displayQty${store.isNotEmpty ? ' ($store)' : ''}');
      }
    }

    buffer.writeln('');
    buffer.writeln('📱 Отправлено из Salt App');

    Share.share(buffer.toString(), subject: 'Список покупок: $title');
  }

  void _confirmDelete(BuildContext context, WidgetRef ref, Map<String, dynamic> recipe) {
    final recipeId = recipe['recipe_id'] as String?;
    final title = recipe['recipe_title'] as String? ?? 'Рецепт';

    if (recipeId == null) return;

    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Удалить список?'),
        content: Text('Удалить список покупок для "$title"?'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('Отмена'),
          ),
          ElevatedButton(
            onPressed: () {
              Navigator.pop(ctx);
              ref.read(shoppingListProvider.notifier).deleteRecipeFromList(recipeId);
            },
            style: ElevatedButton.styleFrom(backgroundColor: Colors.red),
            child: const Text('Удалить'),
          ),
        ],
      ),
    );
  }
}

/// Card widget for recipe in shopping list
class _RecipeShoppingCard extends StatelessWidget {
  final Map<String, dynamic> recipe;
  final VoidCallback onTap;
  final VoidCallback onShare;
  final VoidCallback onDelete;

  const _RecipeShoppingCard({
    required this.recipe,
    required this.onTap,
    required this.onShare,
    required this.onDelete,
  });

  @override
  Widget build(BuildContext context) {
    final title = recipe['recipe_title'] as String? ?? 'Без названия';
    final createdAtStr = recipe['created_at'] as String?;
    final itemsCount = recipe['items_count'] as int? ?? 0;
    final items = recipe['items'] as List<dynamic>? ?? [];

    // Count purchased items
    final purchasedCount = items.where((item) => (item['is_purchased'] as int? ?? 0) == 1).length;

    // Format date (with fallback if locale not ready)
    String formattedDate = '';
    if (createdAtStr != null) {
      try {
        final date = DateTime.parse(createdAtStr);
        try {
          formattedDate = DateFormat('dd MMM yyyy, HH:mm', 'ru').format(date);
        } catch (_) {
          // Fallback if Russian locale not initialized
          formattedDate = DateFormat('dd.MM.yyyy HH:mm').format(date);
        }
      } catch (e) {
        formattedDate = createdAtStr;
      }
    }

    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      elevation: 2,
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(12),
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              // Title (can wrap to 2 lines)
              Text(
                title,
                style: const TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w600,
                ),
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
              ),
              const SizedBox(height: 4),

              // Date
              Text(
                formattedDate,
                style: TextStyle(
                  fontSize: 13,
                  color: Colors.grey[600],
                ),
              ),
              const SizedBox(height: 8),

              // Progress indicator
              Row(
                children: [
                  Expanded(
                    child: ClipRRect(
                      borderRadius: BorderRadius.circular(4),
                      child: LinearProgressIndicator(
                        value: itemsCount > 0 ? purchasedCount / itemsCount : 0,
                        backgroundColor: Colors.grey[200],
                        valueColor: AlwaysStoppedAnimation<Color>(
                          purchasedCount == itemsCount ? Colors.green : Colors.teal,
                        ),
                        minHeight: 6,
                      ),
                    ),
                  ),
                  const SizedBox(width: 12),
                  Text(
                    '$purchasedCount / $itemsCount',
                    style: TextStyle(
                      fontSize: 13,
                      color: Colors.grey[600],
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 12),

              // Action buttons
              Row(
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  // Share button
                  IconButton(
                    icon: const Icon(Icons.share, size: 20),
                    onPressed: onShare,
                    tooltip: 'Поделиться',
                    color: Colors.teal,
                  ),
                  // Delete button
                  IconButton(
                    icon: const Icon(Icons.delete_outline, size: 20),
                    onPressed: onDelete,
                    tooltip: 'Удалить',
                    color: Colors.red[400],
                  ),
                  const SizedBox(width: 8),
                  // Open arrow
                  const Icon(Icons.chevron_right, color: Colors.grey),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Screen showing items for a specific recipe's shopping list
class ShoppingListItemsScreen extends ConsumerStatefulWidget {
  final Map<String, dynamic> recipe;

  const ShoppingListItemsScreen({super.key, required this.recipe});

  @override
  ConsumerState<ShoppingListItemsScreen> createState() => _ShoppingListItemsScreenState();
}

class _ShoppingListItemsScreenState extends ConsumerState<ShoppingListItemsScreen> {
  late List<Map<String, dynamic>> items;

  @override
  void initState() {
    super.initState();
    final rawItems = widget.recipe['items'] as List<dynamic>? ?? [];
    items = rawItems.map((e) => Map<String, dynamic>.from(e as Map)).toList();
  }

  @override
  Widget build(BuildContext context) {
    final title = widget.recipe['recipe_title'] as String? ?? 'Список покупок';

    // Group items by store
    final Map<String, List<Map<String, dynamic>>> byStore = {};
    for (final item in items) {
      final store = item['store_suggestion'] as String? ?? 'Другое';
      byStore.putIfAbsent(store, () => []).add(item);
    }

    return Scaffold(
      appBar: AppBar(
        title: Text(title, maxLines: 1, overflow: TextOverflow.ellipsis),
        actions: [
          IconButton(
            icon: const Icon(Icons.share),
            onPressed: () => _shareList(),
            tooltip: 'Поделиться',
          ),
        ],
      ),
      body: items.isEmpty
          ? const Center(child: Text('Список пуст'))
          : ListView(
              padding: const EdgeInsets.all(16),
              children: byStore.entries.map((entry) {
                final storeName = entry.key;
                final storeItems = entry.value;

                return Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    // Store header
                    Padding(
                      padding: const EdgeInsets.only(top: 8, bottom: 8),
                      child: Row(
                        children: [
                          Icon(_getStoreIcon(storeName), size: 20, color: _getStoreColor(storeName)),
                          const SizedBox(width: 8),
                          Text(
                            storeName,
                            style: TextStyle(
                              fontSize: 16,
                              fontWeight: FontWeight.w600,
                              color: _getStoreColor(storeName),
                            ),
                          ),
                        ],
                      ),
                    ),

                    // Items for this store
                    ...storeItems.map((item) => _buildItemTile(item)),

                    const Divider(height: 24),
                  ],
                );
              }).toList(),
            ),
    );
  }

  Widget _buildItemTile(Map<String, dynamic> item) {
    final name = item['name'] as String? ?? '';
    final displayQty = item['display_quantity'] as String? ?? '';
    final isPurchased = (item['is_purchased'] as int? ?? 0) == 1;
    final itemId = item['id'] as int?;

    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: CheckboxListTile(
        value: isPurchased,
        onChanged: (value) async {
          if (itemId != null && value != null) {
            setState(() {
              item['is_purchased'] = value ? 1 : 0;
            });
            await ref.read(shoppingListProvider.notifier).toggleItemPurchased(
              widget.recipe['recipe_id'] as String? ?? '',
              itemId,
              value,
            );
          }
        },
        title: Text(
          name,
          style: TextStyle(
            decoration: isPurchased ? TextDecoration.lineThrough : null,
            color: isPurchased ? Colors.grey : null,
          ),
        ),
        subtitle: Text(displayQty),
        secondary: isPurchased
            ? const Icon(Icons.check_circle, color: Colors.green)
            : const Icon(Icons.shopping_cart_outlined, color: Colors.teal),
        controlAffinity: ListTileControlAffinity.leading,
      ),
    );
  }

  IconData _getStoreIcon(String storeName) {
    switch (storeName.toLowerCase()) {
      case 'vkusvill':
        return Icons.eco;
      case 'пятёрочка':
        return Icons.store;
      case 'магнит':
        return Icons.local_grocery_store;
      default:
        return Icons.shopping_bag;
    }
  }

  Color _getStoreColor(String storeName) {
    switch (storeName.toLowerCase()) {
      case 'vkusvill':
        return Colors.green;
      case 'пятёрочка':
        return Colors.red;
      case 'магнит':
        return Colors.pink;
      default:
        return Colors.teal;
    }
  }

  void _shareList() {
    final title = widget.recipe['recipe_title'] as String? ?? 'Рецепт';

    final buffer = StringBuffer();
    buffer.writeln('🛒 Список покупок');
    buffer.writeln('📌 $title');
    buffer.writeln('');

    // Group by store for sharing
    final Map<String, List<Map<String, dynamic>>> byStore = {};
    for (final item in items) {
      final store = item['store_suggestion'] as String? ?? 'Другое';
      byStore.putIfAbsent(store, () => []).add(item);
    }

    for (final entry in byStore.entries) {
      buffer.writeln('🏪 ${entry.key}:');
      for (final item in entry.value) {
        final name = item['name'] as String? ?? '';
        final displayQty = item['display_quantity'] as String? ?? '';
        final isPurchased = (item['is_purchased'] as int? ?? 0) == 1;

        if (isPurchased) {
          buffer.writeln('  ✅ $name — $displayQty');
        } else {
          buffer.writeln('  ☐ $name — $displayQty');
        }
      }
      buffer.writeln('');
    }

    buffer.writeln('📱 Отправлено из Salt App');

    Share.share(buffer.toString(), subject: 'Список покупок: $title');
  }
}
