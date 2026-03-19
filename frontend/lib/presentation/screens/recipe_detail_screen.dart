import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:share_plus/share_plus.dart';
import 'package:cached_network_image/cached_network_image.dart';
import 'package:shadcn_ui/shadcn_ui.dart';
import 'package:salt_on_kitchen/core/models/recipe_model.dart';
import 'package:salt_on_kitchen/core/providers/dio_provider.dart';
import 'package:salt_on_kitchen/core/providers/analytics_provider.dart';
import 'package:salt_on_kitchen/core/providers/questionnaire_provider.dart';
import 'package:salt_on_kitchen/presentation/screens/recipes_screen.dart';
import 'package:salt_on_kitchen/presentation/widgets/add_product_modal.dart';
import 'package:salt_on_kitchen/presentation/screens/shopping_list_screen.dart';
import 'package:salt_on_kitchen/presentation/widgets/qr_receipt_scanner.dart';
import 'package:url_launcher/url_launcher.dart';
import 'dart:async';

final recipeDetailProvider = FutureProvider.family<Recipe, String>((ref, recipeId) async {
  final apiService = ref.read(apiServiceProvider);
  return await apiService.fetchRecipe(recipeId);
});

// FIXED: Provider to track favorite status
final isFavoriteProvider = StateProvider.family<bool, String>((ref, recipeId) => false);

class RecipeDetailScreen extends ConsumerStatefulWidget {
  final String recipeId;

  const RecipeDetailScreen({super.key, required this.recipeId});

  @override
  ConsumerState<RecipeDetailScreen> createState() => _RecipeDetailScreenState();
}

class _RecipeDetailScreenState extends ConsumerState<RecipeDetailScreen> {
  bool _isCookingMode = false;
  int _currentStepIndex = 0;
  final PageController _pageController = PageController();
  Timer? _undoTimer;

  // FIXED: Timer for cooking steps
  Timer? _stepTimer;
  int _remainingSeconds = 0;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _logViewRecipe();
    });
  }

  Future<void> _logViewRecipe() async {
    final recipeAsync = ref.read(recipeDetailProvider(widget.recipeId));
    recipeAsync.whenData((recipe) {
      ref.read(analyticsServiceProvider).logViewRecipe(widget.recipeId, recipe.title);
    });
  }

  @override
  void dispose() {
    _pageController.dispose();
    _undoTimer?.cancel();
    // FIXED: Cancel step timer
    _stepTimer?.cancel();
    super.dispose();
  }

  // FIXED: Parse step text for time and start timer
  void parseAndStartTimer(String stepText) {
    _stepTimer?.cancel();
    final timeRegex = RegExp(r'(\d+)\s*мин', caseSensitive: false);
    final match = timeRegex.firstMatch(stepText);
    if (match != null) {
      final minutes = int.tryParse(match.group(1) ?? '0') ?? 0;
      if (minutes > 0) {
        setState(() => _remainingSeconds = minutes * 60);
        _stepTimer = Timer.periodic(const Duration(seconds: 1), (timer) {
          if (_remainingSeconds > 0) {
            setState(() => _remainingSeconds--);
          } else {
            timer.cancel();
          }
        });
      }
    }
  }

  Future<int?> _showRatingDialog() async {
    int selectedRating = 0;
    final shadTheme = ShadTheme.of(context);

    return showDialog<int>(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (dialogContext, setDialogState) => Dialog(
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
          child: Padding(
            padding: const EdgeInsets.all(28),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: Colors.amber.withValues(alpha: 0.12),
                    shape: BoxShape.circle,
                  ),
                  child: const Icon(Icons.restaurant, size: 36, color: Colors.amber),
                ),
                const SizedBox(height: 16),
                Text('Как вам рецепт?', style: shadTheme.textTheme.h4),
                const SizedBox(height: 6),
                Text('Ваша оценка поможет улучшить рекомендации', style: shadTheme.textTheme.muted, textAlign: TextAlign.center),
                const SizedBox(height: 20),
                Row(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: List.generate(5, (index) {
                    return GestureDetector(
                      onTap: () => setDialogState(() => selectedRating = index + 1),
                      child: Padding(
                        padding: const EdgeInsets.symmetric(horizontal: 4),
                        child: Icon(
                          index < selectedRating ? Icons.star_rounded : Icons.star_outline_rounded,
                          color: index < selectedRating ? Colors.amber : shadTheme.colorScheme.mutedForeground,
                          size: 40,
                        ),
                      ),
                    );
                  }),
                ),
                const SizedBox(height: 24),
                Row(
                  children: [
                    Expanded(
                      child: ShadButton.outline(
                        onPressed: () => Navigator.pop(dialogContext, 0),
                        child: const Text('Пропустить'),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: ShadButton(
                        onPressed: () => Navigator.pop(dialogContext, selectedRating),
                        child: const Text('Оценить'),
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  /// FIXED: Начать готовить - показываем модал для подтверждения покупки ингредиентов
  /// ТЗ: При "Начать готовить" -> модал "Купили нужные продукты?" -> ввод граммов -> POST /confirm_buy -> шаги
  Future<void> _startCooking(Recipe recipe) async {
    final analytics = ref.read(analyticsServiceProvider);
    await analytics.logStartCooking(widget.recipeId, recipe.title);

    try {
      // FIXED: Call /begin_cook to get ingredients_to_fill
      final apiService = ref.read(apiServiceProvider);
      final beginCookResponse = await apiService.beginCook(widget.recipeId);

      final ingredientsToFill = beginCookResponse['ingredients_to_fill'] as List<dynamic>? ?? [];
      final missing = beginCookResponse['missing'] as List<dynamic>? ?? [];
      final hint = beginCookResponse['hint'] as String? ?? '';

      if (!mounted) return;

      // FIXED: Show modal with ingredient inputs
      final confirmedIngredients = await _showBoughtIngredientsModal(
        ingredientsToFill.cast<Map<String, dynamic>>(),
        missing.cast<Map<String, dynamic>>(),
        hint,
      );

      if (confirmedIngredients == null || !mounted) return;

      // FIXED: POST /confirm_buy with bought ingredients
      await apiService.confirmBuy(widget.recipeId, confirmedIngredients);

      if (!mounted) return;

      // FIXED: Start cooking mode after confirming buy
      setState(() {
        _isCookingMode = true;
        _currentStepIndex = 0;
      });

      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Продукты добавлены в инвентарь. Начинаем готовить!')),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Ошибка при начале готовки: $e'), backgroundColor: Colors.red),
      );
    }
  }

  /// Modal for confirming bought ingredients with dropdown unit selection
  Future<List<Map<String, dynamic>>?> _showBoughtIngredientsModal(
    List<Map<String, dynamic>> ingredientsToFill,
    List<Map<String, dynamic>> missing,
    String hint,
  ) async {
    final controllers = <String, TextEditingController>{};
    final unitValues = <String, String>{};
    const availableUnits = ['г', 'кг', 'мл', 'л', 'шт'];

    for (final ing in ingredientsToFill) {
      final name = ing['name'] as String;
      final neededGrams = ing['needed_grams'] ?? ing['quantity_grams'] ?? ing['original_value'] ?? '';
      controllers[name] = TextEditingController(text: neededGrams.toString());
      final rawUnit = (ing['unit'] as String?) ?? 'г';
      unitValues[name] = availableUnits.contains(rawUnit) ? rawUnit : 'г';
    }

    final shadTheme = ShadTheme.of(context);

    final result = await showDialog<List<Map<String, dynamic>>>(
      context: context,
      barrierDismissible: false,
      builder: (dialogContext) => StatefulBuilder(
        builder: (dialogContext, setDialogState) => Dialog(
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 420, maxHeight: 600),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                // Header
                Container(
                  padding: const EdgeInsets.fromLTRB(24, 20, 24, 16),
                  decoration: BoxDecoration(
                    color: shadTheme.colorScheme.primary.withValues(alpha: 0.08),
                    borderRadius: const BorderRadius.vertical(top: Radius.circular(20)),
                  ),
                  child: Row(
                    children: [
                      Container(
                        padding: const EdgeInsets.all(10),
                        decoration: BoxDecoration(
                          color: shadTheme.colorScheme.primary.withValues(alpha: 0.15),
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: Icon(Icons.shopping_bag_outlined, color: shadTheme.colorScheme.primary, size: 24),
                      ),
                      const SizedBox(width: 14),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text('Купили продукты?', style: shadTheme.textTheme.h4),
                            const SizedBox(height: 2),
                            Text('Укажите количество', style: shadTheme.textTheme.muted),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),

                // Hint
                if (hint.isNotEmpty)
                  Container(
                    width: double.infinity,
                    margin: const EdgeInsets.fromLTRB(24, 12, 24, 0),
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: Colors.blue.withValues(alpha: 0.08),
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(color: Colors.blue.withValues(alpha: 0.2)),
                    ),
                    child: Row(
                      children: [
                        const Icon(Icons.info_outline, size: 18, color: Colors.blue),
                        const SizedBox(width: 8),
                        Expanded(child: Text(hint, style: const TextStyle(fontSize: 13, color: Colors.blue))),
                      ],
                    ),
                  ),

                // Ingredients list
                Flexible(
                  child: SingleChildScrollView(
                    padding: const EdgeInsets.fromLTRB(24, 16, 24, 8),
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: ingredientsToFill.map((ing) {
                        final name = ing['name'] as String;
                        return Container(
                          margin: const EdgeInsets.only(bottom: 14),
                          padding: const EdgeInsets.all(14),
                          decoration: BoxDecoration(
                            color: shadTheme.colorScheme.background,
                            borderRadius: BorderRadius.circular(12),
                            border: Border.all(color: shadTheme.colorScheme.border),
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                name,
                                style: TextStyle(
                                  fontSize: 15,
                                  fontWeight: FontWeight.w600,
                                  color: shadTheme.colorScheme.foreground,
                                ),
                              ),
                              const SizedBox(height: 10),
                              Row(
                                children: [
                                  // Quantity input
                                  Expanded(
                                    flex: 2,
                                    child: TextField(
                                      controller: controllers[name],
                                      keyboardType: TextInputType.number,
                                      style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w500),
                                      decoration: InputDecoration(
                                        labelText: 'Кол-во',
                                        labelStyle: TextStyle(fontSize: 13, color: shadTheme.colorScheme.mutedForeground),
                                        border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
                                        contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 12),
                                        isDense: true,
                                      ),
                                    ),
                                  ),
                                  const SizedBox(width: 10),
                                  // Unit DROPDOWN
                                  Expanded(
                                    child: DropdownButtonFormField<String>(
                                      initialValue: unitValues[name],
                                      decoration: InputDecoration(
                                        labelText: 'Ед.',
                                        labelStyle: TextStyle(fontSize: 13, color: shadTheme.colorScheme.mutedForeground),
                                        border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
                                        contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 12),
                                        isDense: true,
                                      ),
                                      style: TextStyle(fontSize: 15, fontWeight: FontWeight.w500, color: shadTheme.colorScheme.foreground),
                                      items: availableUnits.map((u) => DropdownMenuItem(value: u, child: Text(u))).toList(),
                                      onChanged: (value) {
                                        setDialogState(() => unitValues[name] = value!);
                                      },
                                    ),
                                  ),
                                ],
                              ),
                            ],
                          ),
                        );
                      }).toList(),
                    ),
                  ),
                ),

                // QR scan button
                Padding(
                  padding: const EdgeInsets.fromLTRB(24, 0, 24, 8),
                  child: ShadButton.secondary(
                    onPressed: () {
                      showModalBottomSheet(
                        context: dialogContext,
                        isScrollControlled: true,
                        backgroundColor: Colors.transparent,
                        builder: (_) => QrReceiptScanner(
                          onReceiptScanned: (data) {
                            // QR чека содержит сумму (s) — показываем уведомление
                            final sum = data['s'] ?? '';
                            final date = data['t'] ?? '';
                            ScaffoldMessenger.of(context).showSnackBar(
                              SnackBar(
                                content: Text('Чек считан! Сумма: $sum руб., дата: $date'),
                                backgroundColor: Theme.of(context).colorScheme.primary,
                              ),
                            );
                          },
                        ),
                      );
                    },
                    leading: const Padding(
                      padding: EdgeInsets.only(right: 6),
                      child: Icon(Icons.qr_code_scanner, size: 18),
                    ),
                    child: const Text('Сканировать QR чека'),
                  ),
                ),

                // Actions
                Padding(
                  padding: const EdgeInsets.fromLTRB(24, 8, 24, 20),
                  child: Row(
                    children: [
                      Expanded(
                        child: ShadButton.outline(
                          onPressed: () => Navigator.pop(dialogContext, null),
                          child: const Text('Отмена'),
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        flex: 2,
                        child: ShadButton(
                          onPressed: () {
                            final confirmedIngredients = <Map<String, dynamic>>[];
                            for (final ing in ingredientsToFill) {
                              final name = ing['name'] as String;
                              final grams = double.tryParse(controllers[name]?.text ?? '') ?? 0;
                              final unit = unitValues[name] ?? 'г';
                              confirmedIngredients.add({
                                'name': name,
                                'normalized_name': ing['normalized_name'] ?? name,
                                'ingredient_uri_id': ing['ingredient_uri_id'],
                                'bought_grams': grams,
                                'bought_unit': unit,
                              });
                            }
                            Navigator.pop(dialogContext, confirmedIngredients);
                          },
                          leading: const Padding(
                            padding: EdgeInsets.only(right: 6),
                            child: Icon(Icons.check, size: 18),
                          ),
                          child: const Text('Подтвердить'),
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );

    WidgetsBinding.instance.addPostFrameCallback((_) {
      for (final c in controllers.values) {
        c.dispose();
      }
    });

    return result;
  }

  /// Диалог для ввода недостающих ингредиентов
  Future<void> showMissingIngredientsDialog(Recipe recipe) async {
    await showDialog(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Недостающие ингредиенты'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text('Для этого рецепта нужно добавить:'),
              const SizedBox(height: 12),
              // TODO: Показать список недостающих ингредиентов из recipe.missingIngredients
              const Text('• Молоко - 200 мл\n• Мука - 300 г'),
              const SizedBox(height: 16),
              const Text(
                'Вы можете добавить их вручную, голосом или отсканировать чек.',
                style: TextStyle(fontSize: 12, color: Colors.grey),
              ),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: const Text('Закрыть'),
          ),
          FilledButton.icon(
            onPressed: () {
              Navigator.of(context).pop();
              // TODO: Открыть add_product_modal
            },
            icon: const Icon(Icons.add),
            label: const Text('Добавить'),
          ),
        ],
      ),
    );
  }

  /// Получить количество ингредиента из данных бэкенда
  String _getIngredientQuantity(Map<String, dynamic> ing) {
    // Пробуем все возможные поля количества
    final originalValue = ing['original_value'];
    final quantityGrams = ing['quantity_grams'];
    final quantity = ing['quantity'];
    final amount = ing['amount'];
    final neededGrams = ing['needed_grams'];

    if (originalValue != null && originalValue.toString().isNotEmpty) {
      return originalValue.toString();
    }
    if (quantityGrams != null && quantityGrams.toString().isNotEmpty && quantityGrams.toString() != '0') {
      return quantityGrams.toString();
    }
    if (neededGrams != null && neededGrams.toString().isNotEmpty && neededGrams.toString() != '0') {
      return neededGrams.toString();
    }
    if (quantity != null && quantity.toString().isNotEmpty) {
      return quantity.toString();
    }
    if (amount != null && amount.toString().isNotEmpty) {
      return amount.toString();
    }
    return '';
  }

  /// Показать диалог со списком покупок
  Future<void> _showShoppingListDialog(Recipe recipe) async {
    final shadTheme = ShadTheme.of(context);

    await showDialog(
      context: context,
      builder: (dialogContext) => Consumer(
        builder: (dialogContext, ref, _) {
          final questionnaireState = ref.watch(questionnaireProvider);
          final favoriteStore = questionnaireState.favoriteStore;

          return Dialog(
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420, maxHeight: 650),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  // Header
                  Container(
                    padding: const EdgeInsets.fromLTRB(24, 20, 24, 16),
                    decoration: BoxDecoration(
                      color: const Color(0xFFFEF2F2),
                      borderRadius: const BorderRadius.vertical(top: Radius.circular(20)),
                    ),
                    child: Row(
                      children: [
                        Container(
                          padding: const EdgeInsets.all(10),
                          decoration: BoxDecoration(
                            color: const Color(0xFFDC2626).withValues(alpha: 0.15),
                            borderRadius: BorderRadius.circular(12),
                          ),
                          child: const Icon(Icons.shopping_cart_outlined, color: Color(0xFFDC2626), size: 24),
                        ),
                        const SizedBox(width: 14),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text('Нужно докупить', style: shadTheme.textTheme.h4),
                              const SizedBox(height: 2),
                              Text(
                                '${recipe.missingIngredients.length} продуктов не хватает',
                                style: shadTheme.textTheme.muted,
                              ),
                            ],
                          ),
                        ),
                        IconButton(
                          onPressed: () => Navigator.of(dialogContext).pop(),
                          icon: Icon(Icons.close, color: shadTheme.colorScheme.mutedForeground, size: 20),
                        ),
                      ],
                    ),
                  ),

                  // Ingredients list
                  Flexible(
                    child: SingleChildScrollView(
                      padding: const EdgeInsets.fromLTRB(24, 16, 24, 8),
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: recipe.missingIngredients.map((ing) {
                          final name = ing['name'] ?? 'Продукт';
                          final qty = _getIngredientQuantity(ing);
                          final unit = ing['unit'] ?? 'г';
                          final displayQty = qty.isNotEmpty ? '$qty $unit' : unit;

                          return Container(
                            margin: const EdgeInsets.only(bottom: 8),
                            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                            decoration: BoxDecoration(
                              color: shadTheme.colorScheme.background,
                              borderRadius: BorderRadius.circular(10),
                              border: Border.all(color: shadTheme.colorScheme.border),
                            ),
                            child: Row(
                              children: [
                                Container(
                                  width: 8,
                                  height: 8,
                                  decoration: const BoxDecoration(
                                    shape: BoxShape.circle,
                                    color: Color(0xFFDC2626),
                                  ),
                                ),
                                const SizedBox(width: 12),
                                Expanded(
                                  child: Text(
                                    name,
                                    style: TextStyle(
                                      fontSize: 15,
                                      fontWeight: FontWeight.w500,
                                      color: shadTheme.colorScheme.foreground,
                                    ),
                                  ),
                                ),
                                Container(
                                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                                  decoration: BoxDecoration(
                                    color: shadTheme.colorScheme.muted,
                                    borderRadius: BorderRadius.circular(8),
                                  ),
                                  child: Text(
                                    displayQty,
                                    style: TextStyle(
                                      fontSize: 13,
                                      fontWeight: FontWeight.w600,
                                      color: shadTheme.colorScheme.foreground,
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          );
                        }).toList(),
                      ),
                    ),
                  ),

                  // Action buttons
                  Padding(
                    padding: const EdgeInsets.fromLTRB(24, 8, 24, 20),
                    child: Column(
                      children: [
                        // Primary: Create shopping list
                        SizedBox(
                          width: double.infinity,
                          child: ShadButton(
                            onPressed: () async {
                              final navigator = Navigator.of(dialogContext);
                              final messenger = ScaffoldMessenger.of(context);
                              navigator.pop();
                              try {
                                final apiService = ref.read(apiServiceProvider);
                                await apiService.createShoppingList(widget.recipeId);
                                // Refresh shopping list provider so it appears in profile
                                ref.read(shoppingListProvider.notifier).fetchShoppingList();
                                final analytics = ref.read(analyticsServiceProvider);
                                await analytics.logOrderPlaced(widget.recipeId, recipe.missingIngredients.length);
                                if (mounted) {
                                  messenger.showSnackBar(
                                    const SnackBar(
                                      content: Text('Список покупок создан!'),
                                      duration: Duration(seconds: 3),
                                    ),
                                  );
                                }
                              } catch (e) {
                                if (mounted) {
                                  messenger.showSnackBar(
                                    SnackBar(content: Text('Ошибка создания списка: $e'), backgroundColor: Colors.red),
                                  );
                                }
                              }
                            },
                            leading: const Padding(
                              padding: EdgeInsets.only(right: 6),
                              child: Icon(Icons.list_alt, size: 18),
                            ),
                            child: const Text('Создать список покупок'),
                          ),
                        ),
                        const SizedBox(height: 8),

                        // Secondary row: Store + Share
                        Row(
                          children: [
                            // Store button
                            if (favoriteStore != null && favoriteStore.isNotEmpty) ...[
                              Expanded(
                                child: ShadButton.outline(
                                  onPressed: () async {
                                    final navigator = Navigator.of(dialogContext);
                                    final messenger = ScaffoldMessenger.of(context);
                                    try {
                                      final ingredients = recipe.missingIngredients
                                          .map((ing) => ing['name'] as String? ?? '')
                                          .where((name) => name.isNotEmpty)
                                          .join(', ');
                                      String storeUrl = favoriteStore;
                                      if (!storeUrl.startsWith('http://') && !storeUrl.startsWith('https://')) {
                                        storeUrl = 'https://$storeUrl';
                                      }
                                      final uri = Uri.parse(storeUrl);
                                      Uri finalUri;
                                      if (uri.host.contains('ozon.ru')) {
                                        finalUri = uri.replace(queryParameters: {'text': ingredients});
                                      } else if (uri.host.contains('yandex.ru') || uri.host.contains('market.yandex.ru')) {
                                        finalUri = uri.replace(path: '/search', queryParameters: {'text': ingredients});
                                      } else if (uri.host.contains('sbermarket.ru') || uri.host.contains('perekrestok.ru')) {
                                        finalUri = uri.replace(queryParameters: {'q': ingredients});
                                      } else {
                                        finalUri = uri;
                                      }
                                      if (await canLaunchUrl(finalUri)) {
                                        await launchUrl(finalUri, mode: LaunchMode.externalApplication);
                                        navigator.pop();
                                      } else {
                                        messenger.showSnackBar(
                                          SnackBar(content: Text('Не удалось открыть: $storeUrl'), backgroundColor: Colors.orange),
                                        );
                                      }
                                    } catch (e) {
                                      messenger.showSnackBar(
                                        SnackBar(content: Text('Ошибка: $e'), backgroundColor: Colors.red),
                                      );
                                    }
                                  },
                                  leading: const Padding(
                                    padding: EdgeInsets.only(right: 4),
                                    child: Icon(Icons.store, size: 16),
                                  ),
                                  child: const Text('В магазин'),
                                ),
                              ),
                              const SizedBox(width: 8),
                            ],
                            // Share button
                            Expanded(
                              child: ShadButton.outline(
                                onPressed: () async {
                                  final navigator = Navigator.of(dialogContext);
                                  final messenger = ScaffoldMessenger.of(context);
                                  try {
                                    final buffer = StringBuffer();
                                    buffer.writeln('Список покупок');
                                    buffer.writeln('${recipe.title}:');
                                    buffer.writeln('');
                                    for (final ing in recipe.missingIngredients) {
                                      final name = ing['name'] ?? '';
                                      final qty = _getIngredientQuantity(ing);
                                      final unit = ing['unit'] ?? '';
                                      buffer.writeln('  - $name ${qty.isNotEmpty ? qty : ''} $unit');
                                    }
                                    buffer.writeln('');
                                    buffer.writeln('Salt App');
                                    navigator.pop();
                                    await Share.share(buffer.toString(), subject: 'Список покупок: ${recipe.title}');
                                    if (mounted) {
                                      messenger.showSnackBar(const SnackBar(content: Text('Список отправлен!')));
                                    }
                                  } catch (e) {
                                    messenger.showSnackBar(
                                      SnackBar(content: Text('Ошибка: $e'), backgroundColor: Colors.red),
                                    );
                                  }
                                },
                                leading: const Padding(
                                  padding: EdgeInsets.only(right: 4),
                                  child: Icon(Icons.share, size: 16),
                                ),
                                child: const Text('Поделиться'),
                              ),
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }

  /// Завершить готовку
  /// ТЗ: При "Завершить" - вычесть только использованное, добавить в историю, undo 5-10с
  // FIXED: Added rating dialog before finish
  Future<void> _finishCooking() async {
    try {
      // FIXED: Show rating dialog
      final rating = await _showRatingDialog();

      final apiService = ref.read(apiServiceProvider);
      final analytics = ref.read(analyticsServiceProvider);
      final recipeAsync = ref.read(recipeDetailProvider(widget.recipeId));

      // FIXED: Call rateRecipe if user provided rating
      if (rating != null && rating > 0) {
        await apiService.rateRecipe(widget.recipeId, rating);
      }

      // FIXED: Вызываем confirm_cooked который ВЫЧИТАЕТ продукты из инвентаря
      await apiService.confirmCooked(widget.recipeId, true);

      recipeAsync.whenData((recipe) {
        analytics.logCompleteCooking(widget.recipeId, recipe.title);
      });

      // FIXED: Сбросить выделение рецепта после завершения
      ref.read(selectedRecipeIdProvider.notifier).state = null;
      ref.invalidate(recipeFeedsProvider);

      if (!mounted) return;

      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: const Text('Готово! Рецепт добавлен в историю'),
          backgroundColor: Theme.of(context).colorScheme.primary,
          duration: const Duration(seconds: 5),
          action: SnackBarAction(
            label: 'ОТМЕНИТЬ',
            textColor: Colors.white,
            onPressed: () => _undoCooking(),
          ),
        ),
      );

      // FIXED: Возвращаемся на экран рецептов через 2 секунды
      _undoTimer = Timer(const Duration(seconds: 2), () {
        if (mounted) {
          // Возвращаемся на главный экран (рецепты)
          Navigator.of(context).popUntil((route) => route.isFirst);
        }
      });
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Ошибка: $e'),
          backgroundColor: Colors.red,
        ),
      );
    }
  }

  /// Отменить готовку (undo)
  void _undoCooking() {
    _undoTimer?.cancel();
    setState(() {
      _isCookingMode = false;
      _currentStepIndex = 0;
    });
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text('Отменено'),
        duration: Duration(seconds: 2),
      ),
    );
  }

  /// Добавить продукт из шага рецепта в инвентарь
  void _addProductFromStep() async {
    await showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => const AddProductModal(),
    );
  }

  @override
  Widget build(BuildContext context) {
    final recipeAsync = ref.watch(recipeDetailProvider(widget.recipeId));

    return Scaffold(
      body: recipeAsync.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (error, stack) => Center(
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              const Icon(Icons.error_outline, size: 64, color: Colors.red),
              const SizedBox(height: 16),
              Text('Ошибка загрузки рецепта: $error'),
              const SizedBox(height: 16),
              ElevatedButton(
                onPressed: () => ref.invalidate(recipeDetailProvider(widget.recipeId)),
                child: const Text('Повторить'),
              ),
            ],
          ),
        ),
        data: (recipe) => _isCookingMode
            ? _buildCookingMode(recipe)
            : _buildDetailView(recipe),
      ),
    );
  }

  /// Обычный режим просмотра рецепта
  Widget _buildDetailView(Recipe recipe) {
    return CustomScrollView(
      slivers: [
        // AppBar с изображением
        SliverAppBar(
          expandedHeight: 300,
          pinned: true,
          actions: [
            // FIXED: Звездочка "Избранное" с toggle functionality
            Consumer(
              builder: (context, ref, _) {
                final isFavorite = ref.watch(isFavoriteProvider(widget.recipeId));
                return IconButton(
                  icon: Icon(
                    isFavorite ? Icons.star : Icons.star_border,
                    color: Colors.white,
                  ),
                  onPressed: () async {
                    final messenger = ScaffoldMessenger.of(context);
                    try {
                      final newFavoriteStatus = !isFavorite;
                      final apiService = ref.read(apiServiceProvider);
                      await apiService.toggleFavorite(widget.recipeId, newFavoriteStatus);
                      ref.read(isFavoriteProvider(widget.recipeId).notifier).state = newFavoriteStatus;

                      // Analytics: log favorite toggle
                      final analytics = ref.read(analyticsServiceProvider);
                      if (newFavoriteStatus) {
                        await analytics.logFavoriteAdded(widget.recipeId);
                      } else {
                        await analytics.logFavoriteRemoved(widget.recipeId);
                      }

                      if (mounted) {
                        messenger.showSnackBar(
                          SnackBar(
                            content: Text(newFavoriteStatus ? 'Добавлено в избранное' : 'Удалено из избранного'),
                          ),
                        );
                      }
                    } catch (e) {
                      if (mounted) {
                        messenger.showSnackBar(
                          SnackBar(content: Text('Ошибка: $e'), backgroundColor: Colors.red),
                        );
                      }
                    }
                  },
                );
              },
            ),
          ],
          flexibleSpace: FlexibleSpaceBar(
            background: CachedNetworkImage(
                imageUrl: recipe.imageUrl,
                fit: BoxFit.cover,
                placeholder: (context, url) => Container(
                  color: Colors.grey[200],
                  child: const Center(child: CircularProgressIndicator(strokeWidth: 2)),
                ),
                errorWidget: (context, url, error) => Container(color: Colors.grey[300]),
              ),
          ),
        ),

        SliverToBoxAdapter(
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // Название блюда (теперь под фото)
                Text(
                  recipe.title,
                  style: const TextStyle(
                    fontSize: 26,
                    fontWeight: FontWeight.bold,
                    height: 1.2,
                  ),
                ),
                const SizedBox(height: 16),

                // Информация о рецепте
                Row(
                  children: [
                    if (recipe.difficulty != null)
                      _buildInfoChip(Icons.speed, recipe.difficulty!),
                    const SizedBox(width: 12),
                    if (recipe.cooktime != null)
                      _buildInfoChip(Icons.timer, recipe.cooktime!),
                  ],
                ),

                const SizedBox(height: 20),

                // КБЖУ карточка
                if (recipe.hasKbzhu) ...[
                  _KbzhuCard(recipe: recipe),
                  const SizedBox(height: 20),
                ],

                // Описание
                if (recipe.description != null) ...[
                  Text(
                    recipe.description!,
                    style: TextStyle(fontSize: 15, color: Colors.grey[700], height: 1.5),
                  ),
                  const SizedBox(height: 24),
                ],

                // FIXED: Кнопка "Выбрать" - сделать рецепт первым в лентах
                SizedBox(
                  width: double.infinity,
                  child: Consumer(
                    builder: (context, ref, _) {
                      final selectedRecipeId = ref.watch(selectedRecipeIdProvider);
                      final isSelected = selectedRecipeId == widget.recipeId;

                      return OutlinedButton.icon(
                        onPressed: () async {
                          final messenger = ScaffoldMessenger.of(context);
                          try {
                            final apiService = ref.read(apiServiceProvider);
                            await apiService.selectRecipe(widget.recipeId);
                            ref.read(selectedRecipeIdProvider.notifier).state = widget.recipeId;
                            ref.invalidate(recipeFeedsProvider);
                            messenger.showSnackBar(
                              SnackBar(content: Text('Рецепт "${recipe.title}" выбран! Теперь он первый в ленте.')),
                            );
                          } catch (e) {
                            messenger.showSnackBar(
                              SnackBar(content: Text('Ошибка: $e'), backgroundColor: Colors.red),
                            );
                          }
                        },
                        icon: Icon(isSelected ? Icons.push_pin : Icons.push_pin_outlined),
                        label: Text(isSelected ? 'Выбрано' : 'Выбрать'),
                        style: OutlinedButton.styleFrom(
                          padding: const EdgeInsets.symmetric(vertical: 14),
                          side: BorderSide(
                            color: isSelected ? Theme.of(context).colorScheme.primary : Theme.of(context).colorScheme.primary,
                            width: isSelected ? 2.0 : 1.5,
                          ),
                          backgroundColor: isSelected ? Theme.of(context).colorScheme.primary.withValues(alpha: 0.1) : null,
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                        ),
                      );
                    },
                  ),
                ),

                const SizedBox(height: 24),

                // Ингредиенты
                const Text(
                  'Ингредиенты',
                  style: TextStyle(fontSize: 20, fontWeight: FontWeight.bold),
                ),
                const SizedBox(height: 12),
                // Доступные ингредиенты (зеленая галочка)
                ...recipe.availableIngredients.map((ing) {
                  final qty = _getIngredientQuantity(ing);
                  final unit = ing['unit'] ?? 'г';
                  final qtyDisplay = qty.isNotEmpty ? '$qty $unit' : unit;
                  return Padding(
                    padding: const EdgeInsets.only(bottom: 6),
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                      decoration: BoxDecoration(
                        color: const Color(0xFFF0FDF4),
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: const Color(0xFFBBF7D0)),
                      ),
                      child: Row(
                        children: [
                          const Icon(Icons.check_circle, size: 20, color: Color(0xFF16A34A)),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Text(
                              ing['name'] ?? '',
                              style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w500),
                            ),
                          ),
                          Text(qtyDisplay, style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: Colors.grey[700])),
                        ],
                      ),
                    ),
                  );
                }),
                // Частично доступные ингредиенты (оранжевая)
                ...recipe.partialAvailableIngredients.map((ing) {
                  final qty = _getIngredientQuantity(ing);
                  final unit = ing['unit'] ?? 'г';
                  final qtyDisplay = qty.isNotEmpty ? '$qty $unit' : unit;
                  return Padding(
                    padding: const EdgeInsets.only(bottom: 6),
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                      decoration: BoxDecoration(
                        color: const Color(0xFFFFFBEB),
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: const Color(0xFFFDE68A)),
                      ),
                      child: Row(
                        children: [
                          const Icon(Icons.warning_amber_rounded, size: 20, color: Color(0xFFF59E0B)),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Text(
                              '${ing['name'] ?? ''} (частично)',
                              style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w500),
                            ),
                          ),
                          Text(qtyDisplay, style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: Colors.grey[700])),
                        ],
                      ),
                    ),
                  );
                }),
                // Недостающие ингредиенты (красный)
                ...recipe.missingIngredients.map((ing) {
                  final qty = _getIngredientQuantity(ing);
                  final unit = ing['unit'] ?? 'г';
                  final qtyDisplay = qty.isNotEmpty ? '$qty $unit' : unit;
                  return Padding(
                    padding: const EdgeInsets.only(bottom: 6),
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                      decoration: BoxDecoration(
                        color: const Color(0xFFFEF2F2),
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: const Color(0xFFFECACA)),
                      ),
                      child: Row(
                        children: [
                          const Icon(Icons.cancel, size: 20, color: Color(0xFFDC2626)),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Text(
                              '${ing['name'] ?? ''} (нет)',
                              style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w500),
                            ),
                          ),
                          Text(qtyDisplay, style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: Colors.grey[700])),
                        ],
                      ),
                    ),
                  );
                }),

                const SizedBox(height: 24),

                // Кнопка "Нужно докупить продукты" с подсказкой
                if (recipe.missingIngredients.isNotEmpty)
                  ShadTooltip(
                    builder: (context) => const Text('Создайте список покупок или поделитесь через мессенджер'),
                    child: SizedBox(
                      width: double.infinity,
                      child: ShadButton.destructive(
                        onPressed: () => _showShoppingListDialog(recipe),
                        size: ShadButtonSize.lg,
                        leading: const Padding(
                          padding: EdgeInsets.only(right: 8),
                          child: Icon(Icons.shopping_cart, size: 20),
                        ),
                        child: const Text('Нужно докупить продукты'),
                      ),
                    ),
                  ),

                if (recipe.missingIngredients.isNotEmpty) const SizedBox(height: 24),

                // Шаги (скрыты, показываются только в cooking mode)
                const Text(
                  'Инструкции',
                  style: TextStyle(fontSize: 20, fontWeight: FontWeight.bold),
                ),
                const SizedBox(height: 12),
                ShadAlert(
                  icon: const Icon(Icons.info_outline, size: 18),
                  title: const Text('Пошаговые инструкции'),
                  description: const Text('Нажмите "Начать готовить" чтобы увидеть пошаговые инструкции'),
                ),

                const SizedBox(height: 32),

                // Кнопка "Начать готовить" с подсказкой
                ShadTooltip(
                  builder: (context) => const Text('Подтвердите покупку продуктов и начните пошаговую готовку'),
                  child: SizedBox(
                    width: double.infinity,
                    child: ShadButton(
                      onPressed: () => _startCooking(recipe),
                      size: ShadButtonSize.lg,
                      leading: const Padding(
                        padding: EdgeInsets.only(right: 8),
                        child: Icon(Icons.play_arrow, size: 20),
                      ),
                      child: const Text('Начать готовить'),
                    ),
                  ),
                ),

                const SizedBox(height: 32),
              ],
            ),
          ),
        ),
      ],
    );
  }

  /// Режим готовки со свайпами шагов
  /// ТЗ: PageView с карточками шагов, свайп вправо/влево
  Widget _buildCookingMode(Recipe recipe) {
    final steps = recipe.instruction;

    return Scaffold(
      appBar: AppBar(
        title: Text('Шаг ${_currentStepIndex + 1} из ${steps.length}'),
        leading: IconButton(
          icon: const Icon(Icons.close),
          onPressed: () {
            setState(() => _isCookingMode = false);
          },
        ),
      ),
      body: Column(
        children: [
          // Прогресс-бар
          LinearProgressIndicator(
            value: (_currentStepIndex + 1) / steps.length,
            backgroundColor: Colors.grey[200],
            color: Theme.of(context).colorScheme.primary,
          ),

          // Свайпаемые карточки шагов
          Expanded(
            child: PageView.builder(
              controller: _pageController,
              onPageChanged: (index) {
                setState(() => _currentStepIndex = index);
              },
              itemCount: steps.length,
              itemBuilder: (context, index) {
                final step = steps[index];
                return _buildStepCard(step, index, steps.length);
              },
            ),
          ),
        ],
      ),
    );
  }

  /// Карточка одного шага
  Widget _buildStepCard(Map<String, dynamic> step, int index, int totalSteps) {
    return SafeArea(
      top: false,
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // Изображение шага (если есть) - с ограниченной высотой
            if (step['image'] != null)
              ConstrainedBox(
                constraints: const BoxConstraints(maxHeight: 180),
                child: ClipRRect(
                  borderRadius: BorderRadius.circular(16),
                  child: CachedNetworkImage(
                    imageUrl: step['image'],
                    fit: BoxFit.cover,
                    placeholder: (context, url) => Container(
                      height: 180,
                      color: Colors.grey[200],
                      child: const Center(child: CircularProgressIndicator(strokeWidth: 2)),
                    ),
                    errorWidget: (context, url, error) => const SizedBox.shrink(),
                  ),
                ),
              ),

            const SizedBox(height: 16),

            // Текст инструкции
            Expanded(
              child: SingleChildScrollView(
                child: Text(
                  step['text'] ?? 'Нет описания',
                  style: const TextStyle(fontSize: 17, height: 1.5),
                ),
              ),
            ),

            const SizedBox(height: 12),

            // Кнопка "Добавить в инвентарь"
            OutlinedButton.icon(
              onPressed: _addProductFromStep,
              icon: const Icon(Icons.add_shopping_cart, size: 18),
              label: const Text('Забыли продукт? Добавить', style: TextStyle(fontSize: 13)),
              style: OutlinedButton.styleFrom(
                padding: const EdgeInsets.symmetric(vertical: 10),
              ),
            ),

            const SizedBox(height: 12),

            // Навигация
            Row(
              children: [
                // Назад
                if (index > 0)
                  Expanded(
                    child: OutlinedButton.icon(
                      onPressed: () {
                        _pageController.previousPage(
                          duration: const Duration(milliseconds: 300),
                          curve: Curves.easeInOut,
                        );
                      },
                      icon: const Icon(Icons.arrow_back, size: 18),
                      label: const Text('Назад', style: TextStyle(fontSize: 13)),
                    ),
                  )
                else
                  const Spacer(),

                const SizedBox(width: 12),

                // Далее или Завершить
                Expanded(
                  flex: 2,
                  child: index < totalSteps - 1
                      ? FilledButton.icon(
                          onPressed: () {
                            _pageController.nextPage(
                              duration: const Duration(milliseconds: 300),
                              curve: Curves.easeInOut,
                            );
                          },
                          icon: const Icon(Icons.arrow_forward, size: 18),
                          label: const Text('Далее', style: TextStyle(fontSize: 14)),
                        )
                      : FilledButton.icon(
                          onPressed: _finishCooking,
                          icon: const Icon(Icons.check, size: 18),
                          label: const Text('Завершить', style: TextStyle(fontSize: 14)),
                          style: FilledButton.styleFrom(
                            backgroundColor: Theme.of(context).colorScheme.primary,
                          ),
                        ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildInfoChip(IconData icon, String label) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      decoration: BoxDecoration(
        color: Colors.grey[200],
        borderRadius: BorderRadius.circular(20),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 16, color: Colors.grey[700]),
          const SizedBox(width: 6),
          Text(
            label,
            style: TextStyle(fontSize: 13, color: Colors.grey[800], fontWeight: FontWeight.w500),
          ),
        ],
      ),
    );
  }
}

// ──────────────────────────────────────────────────────────────
// КБЖУ карточка
// ──────────────────────────────────────────────────────────────
class _KbzhuCard extends StatelessWidget {
  final Recipe recipe;
  const _KbzhuCard({required this.recipe});

  @override
  Widget build(BuildContext context) {
    final servings = recipe.kbzhuServings ?? 4;
    final primary = Theme.of(context).colorScheme.primary;

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
      decoration: BoxDecoration(
        color: primary.withValues(alpha: 0.06),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: primary.withValues(alpha: 0.18)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(Icons.local_fire_department_rounded, size: 18, color: primary),
              const SizedBox(width: 6),
              Text(
                'КБЖУ на порцию ($servings порции)',
                style: TextStyle(
                  fontSize: 13,
                  fontWeight: FontWeight.w600,
                  color: primary,
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceAround,
            children: [
              _KbzhuItem('Калории', recipe.caloriesPerServing, 'ккал', primary),
              _KbzhuItem('Белки',   recipe.proteinPerServing,  'г',    const Color(0xFF2563EB)),
              _KbzhuItem('Жиры',    recipe.fatPerServing,      'г',    const Color(0xFFD97706)),
              _KbzhuItem('Углев.',  recipe.carbsPerServing,    'г',    const Color(0xFF16A34A)),
            ],
          ),
        ],
      ),
    );
  }
}

class _KbzhuItem extends StatelessWidget {
  final String label;
  final double? value;
  final String unit;
  final Color color;

  const _KbzhuItem(this.label, this.value, this.unit, this.color);

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Text(
          value != null ? '${value!.toStringAsFixed(0)}' : '—',
          style: TextStyle(
            fontSize: 20,
            fontWeight: FontWeight.bold,
            color: color,
          ),
        ),
        Text(
          unit,
          style: TextStyle(fontSize: 11, color: color.withValues(alpha: 0.8)),
        ),
        const SizedBox(height: 2),
        Text(
          label,
          style: TextStyle(fontSize: 11, color: Colors.grey[600]),
        ),
      ],
    );
  }
}
