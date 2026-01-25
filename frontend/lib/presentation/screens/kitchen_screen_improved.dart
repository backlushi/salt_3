import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:salt_on_kitchen/core/models/product_model.dart';
import 'package:salt_on_kitchen/core/providers/dio_provider.dart';
import 'package:salt_on_kitchen/core/utils/utils.dart';
import 'package:salt_on_kitchen/presentation/screens/main_screen.dart';

final inventoryProvider = StateNotifierProvider<InventoryNotifier, InventoryState>((ref) {
  return InventoryNotifier(ref);
});

class InventoryState {
  final Map<StorageZone, List<Product>> inventory;
  final bool isLoading;
  final String? error;

  InventoryState({
    this.inventory = const {},
    this.isLoading = false,
    this.error,
  });

  InventoryState copyWith({
    Map<StorageZone, List<Product>>? inventory,
    bool? isLoading,
    String? error,
    bool clearError = false,
  }) {
    return InventoryState(
      inventory: inventory ?? this.inventory,
      isLoading: isLoading ?? this.isLoading,
      error: clearError ? null : (error ?? this.error),
    );
  }
}

class InventoryNotifier extends StateNotifier<InventoryState> {
  final Ref ref;

  InventoryNotifier(this.ref) : super(InventoryState()) {
    fetchInventory();
  }

  Future<void> fetchInventory() async {
    state = state.copyWith(isLoading: true, clearError: true);
    try {
      final apiService = ref.read(apiServiceProvider);
      final rawInventory = await apiService.fetchInventory();

      // Конвертируем Map<String, List<Product>> в Map<StorageZone, List<Product>>
      final Map<StorageZone, List<Product>> inventory = {};
      rawInventory.forEach((key, value) {
        final zone = _parseZone(key);
        inventory[zone] = value;
      });

      state = state.copyWith(
        inventory: inventory,
        isLoading: false,
        clearError: true,
      );
    } catch (e) {
      state = state.copyWith(
        isLoading: false,
        error: 'Не удалось загрузить инвентарь: ${getErrorMessage(e)}',
      );
    }
  }

  StorageZone _parseZone(String zoneName) {
    switch (zoneName.toLowerCase()) {
      case 'fridge':
      case 'холодильник':
        return StorageZone.fridge;
      case 'uppercabinet':
      case 'upper_cabinet':
      case 'верхний шкаф':
        return StorageZone.upperCabinet;
      case 'lowercabinet':
      case 'lower_cabinet':
      case 'нижний шкаф':
        return StorageZone.lowerCabinet;
      case 'table':
      case 'стол':
        return StorageZone.table;
      default:
        return StorageZone.fridge; // Default to fridge if unknown
    }
  }

  Future<void> deleteProduct(String productId) async {
    try {
      final apiService = ref.read(apiServiceProvider);
      await apiService.deleteProduct(productId);
      await fetchInventory();
    } catch (e) {
      state = state.copyWith(error: 'Ошибка удаления: ${getErrorMessage(e)}');
    }
  }
}

class KitchenScreenImproved extends ConsumerWidget {
  const KitchenScreenImproved({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final inventoryState = ref.watch(inventoryProvider);
    final appMode = ref.watch(appModeProvider);
    final isAdvanced = appMode == AppMode.advanced;

    ref.listen<InventoryState>(inventoryProvider, (_, state) {
      if (state.error != null) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(state.error!)),
        );
      }
    });

    return Scaffold(
      appBar: AppBar(
        title: const Text('Моя кухня'),
        elevation: 0,
        backgroundColor: Colors.transparent,
        actions: [
          IconButton(
            icon: const Icon(Icons.refresh),
            onPressed: () => ref.read(inventoryProvider.notifier).fetchInventory(),
            tooltip: 'Обновить',
          ),
        ],
      ),
      body: inventoryState.isLoading
          ? const Center(child: CircularProgressIndicator())
          : inventoryState.inventory.isEmpty
              ? _buildEmptyState(context)
              : RefreshIndicator(
                  onRefresh: () => ref.read(inventoryProvider.notifier).fetchInventory(),
                  child: isAdvanced
                      ? _buildAdvancedMode(context, ref, inventoryState)
                      : _buildSimpleMode(context, ref, inventoryState),
                ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () async {
          final result = await context.push('/add-product');
          if (result == true && context.mounted) {
            ref.read(inventoryProvider.notifier).fetchInventory();
          }
        },
        icon: const Icon(Icons.add),
        label: const Text('Добавить продукт'),
        backgroundColor: Colors.teal,
      ),
    );
  }

  // Helper: форматирование даты для отображения
  String _formatDate(DateTime? date) {
    if (date == null) return '';
    final now = DateTime.now();
    final diff = now.difference(date);

    if (diff.inDays == 0) {
      return 'Сегодня';
    } else if (diff.inDays == 1) {
      return 'Вчера';
    } else if (diff.inDays < 7) {
      return '${diff.inDays} дн. назад';
    } else {
      return '${date.day}.${date.month}.${date.year}';
    }
  }

  // Простой режим: плоский список всех продуктов
  Widget _buildSimpleMode(BuildContext context, WidgetRef ref, InventoryState state) {
    final allProducts = state.inventory.values.expand((list) => list).toList();

    return ListView.builder(
      padding: const EdgeInsets.all(16),
      itemCount: allProducts.length,
      itemBuilder: (context, index) {
        final product = allProducts[index];
        final dateStr = _formatDate(product.createdAt);
        return Card(
          margin: const EdgeInsets.only(bottom: 8),
          child: ListTile(
            leading: const Icon(Icons.inventory_2, color: Colors.teal),
            title: Text(product.name),
            subtitle: Text('${product.quantity} ${product.unit}${dateStr.isNotEmpty ? ' • $dateStr' : ''}'),
            trailing: IconButton(
              icon: const Icon(Icons.delete, color: Colors.red),
              onPressed: () => ref.read(inventoryProvider.notifier).deleteProduct(product.id),
            ),
          ),
        );
      },
    );
  }

  // Продвинутый режим: группировка по зонам
  Widget _buildAdvancedMode(BuildContext context, WidgetRef ref, InventoryState state) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        ...StorageZone.values.map((zone) {
          final products = state.inventory[zone] ?? [];
          if (products.isEmpty) return const SizedBox.shrink();

          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 8),
                child: Row(
                  children: [
                    Icon(_getZoneIcon(zone), color: Colors.teal),
                    const SizedBox(width: 8),
                    Text(
                      zoneLabel(zone),
                      style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
                    ),
                    const Spacer(),
                    Chip(
                      label: Text('${products.length}'),
                      backgroundColor: Colors.teal[100],
                    ),
                  ],
                ),
              ),
              ...products.map((product) {
                final dateStr = _formatDate(product.createdAt);
                return Card(
                  margin: const EdgeInsets.only(bottom: 8),
                  child: ListTile(
                    title: Text(product.name),
                    subtitle: Text('${product.quantity} ${product.unit}${dateStr.isNotEmpty ? ' • $dateStr' : ''}'),
                    trailing: IconButton(
                      icon: const Icon(Icons.delete, color: Colors.red),
                      onPressed: () => ref.read(inventoryProvider.notifier).deleteProduct(product.id),
                    ),
                  ),
                );
              }),
              const SizedBox(height: 16),
            ],
          );
        }),
      ],
    );
  }

  Widget _buildEmptyState(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(Icons.kitchen, size: 80, color: Colors.grey[300]),
            const SizedBox(height: 24),
            Text(
              'Инвентарь пуст',
              style: TextStyle(
                fontSize: 24,
                fontWeight: FontWeight.bold,
                color: Colors.grey[800],
              ),
            ),
            const SizedBox(height: 12),
            Text(
              'Добавьте продукты, чтобы получить персональные рекомендации рецептов',
              style: TextStyle(
                fontSize: 15,
                color: Colors.grey[600],
                height: 1.4,
              ),
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 16),
            Text(
              'Используйте кнопку + внизу экрана',
              style: TextStyle(
                fontSize: 14,
                color: Colors.grey[500],
                fontStyle: FontStyle.italic,
              ),
              textAlign: TextAlign.center,
            ),
          ],
        ),
      ),
    );
  }

  IconData _getZoneIcon(StorageZone zone) {
    switch (zone) {
      case StorageZone.fridge:
        return Icons.kitchen;
      case StorageZone.upperCabinet:
        return Icons.food_bank;
      case StorageZone.lowerCabinet:
        return Icons.inventory_2;
      case StorageZone.table:
        return Icons.table_restaurant;
      case StorageZone.unassigned:
        return Icons.help_outline;
    }
  }
}
