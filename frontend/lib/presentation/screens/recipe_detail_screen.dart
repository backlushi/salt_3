import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:share_plus/share_plus.dart';
import 'package:salt_on_kitchen/core/models/recipe_model.dart';
import 'package:salt_on_kitchen/core/providers/dio_provider.dart';
import 'package:salt_on_kitchen/core/providers/analytics_provider.dart';
import 'package:salt_on_kitchen/core/providers/questionnaire_provider.dart'; // FIXED: Import для получения favorite_store
import 'package:salt_on_kitchen/presentation/screens/recipes_screen.dart'; // FIXED: Import для selectedRecipeIdProvider и recipeFeedsProvider
import 'package:url_launcher/url_launcher.dart'; // FIXED: Import для редиректа в магазин
import 'dart:async';

/// Унифицированная карта единиц измерения
/// Ключ - короткий код для хранения, Значение - полное название для отображения
const Map<String, String> unitMap = {
  'г': 'Граммы',
  'кг': 'Килограммы',
  'мл': 'Миллилитры',
  'л': 'Литры',
  'шт': 'Штуки',
  'банка': 'Банка',
  'пачка': 'Пачка',
  'пучок': 'Пучок',
  'зубчик': 'Зубчик',
  'головка': 'Головка чеснока',
  'веточка': 'Веточка',
  'упаковка': 'Упаковка',
  'ст.л.': 'Столовая ложка',
  'ч.л.': 'Чайная ложка',
  'щепотка': 'Щепотка',
  'по вкусу': 'По вкусу',
  'стакан': 'Стакан',
};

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

  // FIXED: Show rating dialog
  Future<int?> _showRatingDialog() async {
    int selectedRating = 0;
    return showDialog<int>(
      context: context,
      builder: (context) => StatefulBuilder(
        builder: (context, setState) => AlertDialog(
          title: const Text('Как вам рецепт?'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Text('Оцените рецепт:'),
              const SizedBox(height: 16),
              Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: List.generate(5, (index) {
                  return IconButton(
                    icon: Icon(
                      index < selectedRating ? Icons.star : Icons.star_border,
                      color: Colors.amber,
                      size: 32,
                    ),
                    onPressed: () {
                      setState(() => selectedRating = index + 1);
                    },
                  );
                }),
              ),
            ],
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context, 0),
              child: const Text('Пропустить'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(context, selectedRating),
              child: const Text('Готово'),
            ),
          ],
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

  /// Современный модал подтверждения покупки с Material 3
  Future<List<Map<String, dynamic>>?> _showBoughtIngredientsModal(
    List<Map<String, dynamic>> ingredientsToFill,
    List<Map<String, dynamic>> missing,
    String hint,
  ) async {
    final controllers = <String, TextEditingController>{};
    final selectedUnits = <String, String>{};

    for (final ing in ingredientsToFill) {
      final name = ing['name'] as String;
      final quantity = ing['bought_value'] ?? ing['shortage_grams'] ?? ing['needed_grams'] ?? 0;
      controllers[name] = TextEditingController(text: quantity.toString());
      final unit = ing['bought_unit'] ?? ing['unit'] ?? 'г';
      selectedUnits[name] = unit;
    }

    final result = await showModalBottomSheet<List<Map<String, dynamic>>>(
      context: context,
      isScrollControlled: true,
      isDismissible: false,
      enableDrag: false,
      backgroundColor: Colors.transparent,
      builder: (context) => StatefulBuilder(
        builder: (context, setModalState) {
          return Container(
            constraints: BoxConstraints(
              maxHeight: MediaQuery.of(context).size.height * 0.9,
            ),
            decoration: const BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
            ),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                // Handle bar
                Container(
                  margin: const EdgeInsets.only(top: 12),
                  width: 40,
                  height: 4,
                  decoration: BoxDecoration(
                    color: Colors.grey[300],
                    borderRadius: BorderRadius.circular(2),
                  ),
                ),

                // Header
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 16, 12, 8),
                  child: Row(
                    children: [
                      Container(
                        padding: const EdgeInsets.all(10),
                        decoration: BoxDecoration(
                          color: Colors.green[50],
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: Icon(Icons.shopping_bag, color: Colors.green[700], size: 24),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text(
                              'Подтверждение покупки',
                              style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
                            ),
                            Text(
                              '${ingredientsToFill.length} продуктов',
                              style: TextStyle(fontSize: 13, color: Colors.grey[600]),
                            ),
                          ],
                        ),
                      ),
                      IconButton(
                        icon: const Icon(Icons.close),
                        onPressed: () => Navigator.pop(context, null),
                      ),
                    ],
                  ),
                ),

                // Hint
                if (hint.isNotEmpty)
                  Container(
                    margin: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: Colors.blue[50],
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: Colors.blue[100]!),
                    ),
                    child: Row(
                      children: [
                        Icon(Icons.info_outline, color: Colors.blue[700], size: 20),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(hint, style: TextStyle(fontSize: 13, color: Colors.blue[800])),
                        ),
                      ],
                    ),
                  ),

                const Divider(height: 1),

                // Subtitle
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 12, 20, 8),
                  child: Row(
                    children: [
                      Icon(Icons.edit_note, size: 18, color: Colors.grey[600]),
                      const SizedBox(width: 8),
                      Text(
                        'Укажите количество купленных продуктов',
                        style: TextStyle(fontSize: 13, color: Colors.grey[600], fontWeight: FontWeight.w500),
                      ),
                    ],
                  ),
                ),

                // Ingredients list
                Flexible(
                  child: ListView.builder(
                    shrinkWrap: true,
                    padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
                    itemCount: ingredientsToFill.length,
                    itemBuilder: (context, index) {
                      final ing = ingredientsToFill[index];
                      final name = ing['name'] as String;
                      final shortageDisplay = ing['shortage_display'] ?? '';

                      return Container(
                        margin: const EdgeInsets.only(bottom: 12),
                        padding: const EdgeInsets.all(16),
                        decoration: BoxDecoration(
                          color: Colors.grey[50],
                          borderRadius: BorderRadius.circular(16),
                          border: Border.all(color: Colors.grey[200]!),
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              children: [
                                Container(
                                  padding: const EdgeInsets.all(8),
                                  decoration: BoxDecoration(
                                    color: Colors.orange[100],
                                    borderRadius: BorderRadius.circular(10),
                                  ),
                                  child: Icon(Icons.shopping_basket, color: Colors.orange[700], size: 18),
                                ),
                                const SizedBox(width: 12),
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      Text(name, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600)),
                                      if (shortageDisplay.isNotEmpty)
                                        Container(
                                          margin: const EdgeInsets.only(top: 4),
                                          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                                          decoration: BoxDecoration(
                                            color: Colors.red[100],
                                            borderRadius: BorderRadius.circular(8),
                                          ),
                                          child: Text(
                                            'Не хватает: $shortageDisplay',
                                            style: TextStyle(fontSize: 11, color: Colors.red[700]),
                                          ),
                                        ),
                                    ],
                                  ),
                                ),
                              ],
                            ),
                            const SizedBox(height: 16),
                            Row(
                              children: [
                                Expanded(
                                  flex: 3,
                                  child: TextField(
                                    controller: controllers[name],
                                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                                    decoration: InputDecoration(
                                      labelText: 'Количество',
                                      labelStyle: TextStyle(fontSize: 13, color: Colors.grey[600]),
                                      filled: true,
                                      fillColor: Colors.white,
                                      border: OutlineInputBorder(
                                        borderRadius: BorderRadius.circular(12),
                                        borderSide: BorderSide(color: Colors.grey[300]!),
                                      ),
                                      enabledBorder: OutlineInputBorder(
                                        borderRadius: BorderRadius.circular(12),
                                        borderSide: BorderSide(color: Colors.grey[300]!),
                                      ),
                                      focusedBorder: OutlineInputBorder(
                                        borderRadius: BorderRadius.circular(12),
                                        borderSide: BorderSide(color: Colors.green[400]!, width: 2),
                                      ),
                                      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                                    ),
                                    style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w500),
                                  ),
                                ),
                                const SizedBox(width: 12),
                                Expanded(
                                  flex: 2,
                                  child: Container(
                                    padding: const EdgeInsets.symmetric(horizontal: 12),
                                    decoration: BoxDecoration(
                                      color: Colors.white,
                                      borderRadius: BorderRadius.circular(12),
                                      border: Border.all(color: Colors.grey[300]!),
                                    ),
                                    child: DropdownButtonHideUnderline(
                                      child: DropdownButton<String>(
                                        value: selectedUnits[name],
                                        isExpanded: true,
                                        icon: Icon(Icons.keyboard_arrow_down, color: Colors.grey[600]),
                                        items: unitMap.keys.map((key) => DropdownMenuItem(
                                          value: key,
                                          child: Text(key, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w500)),
                                        )).toList(),
                                        onChanged: (value) {
                                          if (value != null) {
                                            setModalState(() => selectedUnits[name] = value);
                                          }
                                        },
                                      ),
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          ],
                        ),
                      );
                    },
                  ),
                ),

                // Input hints
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 8),
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      _buildHintChip(Icons.edit, 'Ручной'),
                      const SizedBox(width: 8),
                      _buildHintChip(Icons.document_scanner, 'Чек'),
                      const SizedBox(width: 8),
                      _buildHintChip(Icons.mic, 'Голос'),
                    ],
                  ),
                ),

                // Action buttons
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: Colors.white,
                    boxShadow: [
                      BoxShadow(
                        color: const Color.fromRGBO(0, 0, 0, 0.05),
                        blurRadius: 10,
                        offset: const Offset(0, -4),
                      ),
                    ],
                  ),
                  child: Row(
                    children: [
                      Expanded(
                        child: OutlinedButton(
                          onPressed: () => Navigator.pop(context, null),
                          style: OutlinedButton.styleFrom(
                            padding: const EdgeInsets.symmetric(vertical: 14),
                            side: BorderSide(color: Colors.grey[400]!),
                            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                          ),
                          child: const Text('Отмена'),
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        flex: 2,
                        child: FilledButton.icon(
                          onPressed: () {
                            final confirmedIngredients = <Map<String, dynamic>>[];
                            for (final ing in ingredientsToFill) {
                              final name = ing['name'] as String;
                              final grams = double.tryParse(controllers[name]?.text ?? '') ?? 0;
                              final unit = selectedUnits[name] ?? 'г';
                              confirmedIngredients.add({
                                'name': name,
                                'normalized_name': ing['normalized_name'] ?? name,
                                'ingredient_uri_id': ing['ingredient_uri_id'],
                                'foodon_uri': ing['foodon_uri'] ?? '',
                                'bought_grams': grams,
                                'bought_unit': unit,
                              });
                            }
                            Navigator.pop(context, confirmedIngredients);
                          },
                          icon: const Icon(Icons.check_circle_outline, size: 18),
                          label: const Text('Подтвердить'),
                          style: FilledButton.styleFrom(
                            backgroundColor: Colors.green[600],
                            padding: const EdgeInsets.symmetric(vertical: 14),
                            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          );
        },
      ),
    );

    WidgetsBinding.instance.addPostFrameCallback((_) {
      for (final c in controllers.values) {
        c.dispose();
      }
    });

    return result;
  }

  Widget _buildHintChip(IconData icon, String label) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        color: Colors.grey[100],
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: Colors.grey[300]!),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 14, color: Colors.grey[600]),
          const SizedBox(width: 4),
          Text(label, style: TextStyle(fontSize: 11, color: Colors.grey[600])),
        ],
      ),
    );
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

  /// Получить отображаемое количество ингредиента
  String _getIngredientDisplay(Map<String, dynamic> ing) {
    // Приоритет: original_value -> shortage_display -> quantity_grams
    final originalValue = ing['original_value'];
    if (originalValue != null && originalValue.toString().isNotEmpty) {
      return originalValue.toString();
    }

    final shortageDisplay = ing['shortage_display'];
    if (shortageDisplay != null && shortageDisplay.toString().isNotEmpty) {
      return shortageDisplay.toString();
    }

    final quantityGrams = ing['quantity_grams'];
    final unit = ing['unit'] ?? 'г';
    if (quantityGrams != null) {
      final qty = (quantityGrams is num) ? quantityGrams : double.tryParse(quantityGrams.toString()) ?? 0;
      if (qty >= 1000 && (unit == 'г' || unit == 'мл')) {
        return '${(qty / 1000).toStringAsFixed(1)} ${unit == 'г' ? 'кг' : 'л'}';
      }
      return '${qty.toStringAsFixed(0)} $unit';
    }

    return '';
  }

  /// REDESIGNED: Современный диалог списка покупок с Material 3
  Future<void> _showShoppingListDialog(Recipe recipe) async {
    await showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (context) => Consumer(
        builder: (context, ref, _) {
          final questionnaireState = ref.watch(questionnaireProvider);
          final favoriteStore = questionnaireState.favoriteStore;

          return Container(
            constraints: BoxConstraints(
              maxHeight: MediaQuery.of(context).size.height * 0.85,
            ),
            decoration: const BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
            ),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                // Handle bar
                Container(
                  margin: const EdgeInsets.only(top: 12),
                  width: 40,
                  height: 4,
                  decoration: BoxDecoration(
                    color: Colors.grey[300],
                    borderRadius: BorderRadius.circular(2),
                  ),
                ),

                // Header
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 16, 20, 8),
                  child: Row(
                    children: [
                      Container(
                        padding: const EdgeInsets.all(10),
                        decoration: BoxDecoration(
                          color: Colors.red[50],
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: Icon(Icons.shopping_cart, color: Colors.red[700], size: 24),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text(
                              'Нужно докупить',
                              style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
                            ),
                            Text(
                              '${recipe.missingIngredients.length} продуктов',
                              style: TextStyle(fontSize: 13, color: Colors.grey[600]),
                            ),
                          ],
                        ),
                      ),
                      IconButton(
                        icon: const Icon(Icons.close),
                        onPressed: () => Navigator.pop(context),
                      ),
                    ],
                  ),
                ),

                const Divider(height: 1),

                // Ingredients list
                Flexible(
                  child: ListView.builder(
                    shrinkWrap: true,
                    padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
                    itemCount: recipe.missingIngredients.length,
                    itemBuilder: (context, index) {
                      final ing = recipe.missingIngredients[index];
                      final name = ing['name'] ?? 'Продукт';
                      final displayQty = _getIngredientDisplay(ing);

                      return Container(
                        margin: const EdgeInsets.only(bottom: 8),
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          color: Colors.grey[50],
                          borderRadius: BorderRadius.circular(12),
                          border: Border.all(color: Colors.grey[200]!),
                        ),
                        child: Row(
                          children: [
                            Container(
                              width: 8,
                              height: 8,
                              decoration: BoxDecoration(
                                color: Colors.red[400],
                                shape: BoxShape.circle,
                              ),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Text(
                                name,
                                style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w500),
                              ),
                            ),
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                              decoration: BoxDecoration(
                                color: Colors.red[100],
                                borderRadius: BorderRadius.circular(8),
                              ),
                              child: Text(
                                displayQty.isEmpty ? 'нет' : displayQty,
                                style: TextStyle(
                                  fontSize: 13,
                                  fontWeight: FontWeight.w600,
                                  color: Colors.red[700],
                                ),
                              ),
                            ),
                          ],
                        ),
                      );
                    },
                  ),
                ),

                // Action buttons
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: Colors.white,
                    boxShadow: [
                      BoxShadow(
                        color: const Color.fromRGBO(0, 0, 0, 0.05),
                        blurRadius: 10,
                        offset: const Offset(0, -4),
                      ),
                    ],
                  ),
                  child: Column(
                    children: [
                      // Main action - Сохранить в список
                      SizedBox(
                        width: double.infinity,
                        child: FilledButton.icon(
                          onPressed: () async {
                            final navigator = Navigator.of(context);
                            final messenger = ScaffoldMessenger.of(context);
                            try {
                              final apiService = ref.read(apiServiceProvider);
                              await apiService.createShoppingList(widget.recipeId);
                              final analytics = ref.read(analyticsServiceProvider);
                              await analytics.logOrderPlaced(widget.recipeId, recipe.missingIngredients.length);
                              navigator.pop();
                              if (mounted) {
                                messenger.showSnackBar(
                                  const SnackBar(
                                    content: Row(
                                      children: [
                                        Icon(Icons.check_circle, color: Colors.white),
                                        SizedBox(width: 8),
                                        Text('Список покупок создан!'),
                                      ],
                                    ),
                                    backgroundColor: Colors.green,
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
                          icon: const Icon(Icons.add_shopping_cart),
                          label: const Text('Сохранить в список покупок'),
                          style: FilledButton.styleFrom(
                            backgroundColor: Colors.teal,
                            padding: const EdgeInsets.symmetric(vertical: 14),
                            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                          ),
                        ),
                      ),
                      const SizedBox(height: 12),

                      // Secondary actions
                      Row(
                        children: [
                          // Share button
                          Expanded(
                            child: OutlinedButton.icon(
                              onPressed: () async {
                                final navigator = Navigator.of(context);
                                try {
                                  final apiService = ref.read(apiServiceProvider);
                                  await apiService.createShoppingList(widget.recipeId);

                                  final buffer = StringBuffer();
                                  buffer.writeln('🛒 Список покупок');
                                  buffer.writeln('📌 ${recipe.title}');
                                  buffer.writeln('');
                                  for (final ing in recipe.missingIngredients) {
                                    final name = ing['name'] ?? '';
                                    final qty = _getIngredientDisplay(ing);
                                    buffer.writeln('  • $name — $qty');
                                  }
                                  buffer.writeln('');
                                  buffer.writeln('📱 Salt App');

                                  navigator.pop();
                                  await Share.share(buffer.toString(), subject: 'Список покупок: ${recipe.title}');
                                } catch (e) {
                                  // ignore
                                }
                              },
                              icon: const Icon(Icons.share, size: 18),
                              label: const Text('Поделиться'),
                              style: OutlinedButton.styleFrom(
                                padding: const EdgeInsets.symmetric(vertical: 12),
                                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                              ),
                            ),
                          ),
                          const SizedBox(width: 12),

                          // Store button
                          if (favoriteStore != null && favoriteStore.isNotEmpty)
                            Expanded(
                              child: OutlinedButton.icon(
                                onPressed: () async {
                                  final navigator = Navigator.of(context);
                                  final messenger = ScaffoldMessenger.of(context);
                                  try {
                                    final apiService = ref.read(apiServiceProvider);
                                    await apiService.createShoppingList(widget.recipeId);

                                    String storeUrl = favoriteStore;
                                    if (!storeUrl.startsWith('http')) storeUrl = 'https://$storeUrl';

                                    final uri = Uri.parse(storeUrl);
                                    final ingredients = recipe.missingIngredients
                                        .map((ing) => ing['name'] as String? ?? '')
                                        .where((n) => n.isNotEmpty)
                                        .join(', ');

                                    Uri finalUri = uri;
                                    if (uri.host.contains('ozon.ru')) {
                                      finalUri = uri.replace(queryParameters: {'text': ingredients});
                                    } else if (uri.host.contains('yandex.ru')) {
                                      finalUri = uri.replace(path: '/search', queryParameters: {'text': ingredients});
                                    }

                                    if (await canLaunchUrl(finalUri)) {
                                      await launchUrl(finalUri, mode: LaunchMode.externalApplication);
                                      navigator.pop();
                                    }
                                  } catch (e) {
                                    if (mounted) {
                                      messenger.showSnackBar(
                                        SnackBar(content: Text('Ошибка: $e'), backgroundColor: Colors.red),
                                      );
                                    }
                                  }
                                },
                                icon: const Icon(Icons.store, size: 18),
                                label: const Text('В магазин'),
                                style: OutlinedButton.styleFrom(
                                  padding: const EdgeInsets.symmetric(vertical: 12),
                                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                                ),
                              ),
                            ),
                        ],
                      ),
                    ],
                  ),
                ),
              ],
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
          backgroundColor: Colors.green,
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
  /// ТЗ: В шагах - кнопка "Добавить в инвентарь" для забытого
  void _addProductFromStep() {
    // TODO: Открыть add_product_modal с предзаполненными данными из текущего шага
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('Функция добавления в разработке')),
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
            background: Image.network(
                recipe.imageUrl,
                fit: BoxFit.cover,
                errorBuilder: (_, __, ___) => Container(color: Colors.grey[300]),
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
                            color: isSelected ? Colors.green : Colors.teal,
                            width: isSelected ? 2.0 : 1.5,
                          ),
                          backgroundColor: isSelected ? Colors.green.withValues(alpha: 0.1) : null,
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
                ...recipe.availableIngredients.map((ing) => Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Row(
                        children: [
                          const Icon(
                            Icons.check_circle,
                            size: 20,
                            color: Colors.green,
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Text(
                              '${ing['name']} - ${ing['original_value'] ?? ing['quantity_grams']?.toString() ?? ''} ${ing['unit'] ?? 'г'}',
                              style: const TextStyle(fontSize: 15),
                            ),
                          ),
                        ],
                      ),
                    )),
                // Частично доступные ингредиенты (оранжевая галочка)
                ...recipe.partialAvailableIngredients.map((ing) => Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Row(
                        children: [
                          const Icon(
                            Icons.check_circle_outline,
                            size: 20,
                            color: Colors.orange,
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Text(
                              '${ing['name']} - ${ing['original_value'] ?? ing['quantity_grams']?.toString() ?? ''} ${ing['unit'] ?? 'г'} (частично)',
                              style: const TextStyle(fontSize: 15),
                            ),
                          ),
                        ],
                      ),
                    )),
                // Недостающие ингредиенты (серый крестик)
                ...recipe.missingIngredients.map((ing) => Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Row(
                        children: [
                          const Icon(
                            Icons.cancel,
                            size: 20,
                            color: Colors.grey,
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Text(
                              '${ing['name']} - ${ing['original_value'] ?? ing['quantity_grams']?.toString() ?? ''} ${ing['unit'] ?? 'г'} (нет в наличии)',
                              style: TextStyle(fontSize: 15, color: Colors.grey[600]),
                            ),
                          ),
                        ],
                      ),
                    )),

                const SizedBox(height: 24),

                // Кнопка "Нужно докупить продукты" - если есть недостающие ингредиенты
                if (recipe.missingIngredients.isNotEmpty)
                  SizedBox(
                    width: double.infinity,
                    child: ElevatedButton.icon(
                      onPressed: () {
                        // TODO: Implement create shopping list
                        _showShoppingListDialog(recipe);
                      },
                      icon: const Icon(Icons.shopping_cart),
                      label: const Text('Нужно докупить продукты'),
                      style: ElevatedButton.styleFrom(
                        backgroundColor: Colors.red,
                        foregroundColor: Colors.white,
                        padding: const EdgeInsets.symmetric(vertical: 16),
                        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                        elevation: 2,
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
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: Colors.blue[50],
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: Colors.blue[200]!),
                  ),
                  child: Row(
                    children: [
                      Icon(Icons.info_outline, color: Colors.blue[700]),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Text(
                          'Нажмите "Начать готовить" чтобы увидеть пошаговые инструкции',
                          style: TextStyle(fontSize: 14, color: Colors.blue[800]),
                        ),
                      ),
                    ],
                  ),
                ),

                const SizedBox(height: 32),

                // Кнопка "Начать готовить"
                SizedBox(
                  width: double.infinity,
                  child: FilledButton.icon(
                    onPressed: () => _startCooking(recipe),
                    icon: const Icon(Icons.play_arrow),
                    label: const Text('Начать готовить'),
                    style: FilledButton.styleFrom(
                      padding: const EdgeInsets.symmetric(vertical: 16),
                      backgroundColor: Colors.teal,
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(12),
                      ),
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
            color: Colors.teal,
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
    return Padding(
      padding: const EdgeInsets.all(24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // Изображение шага (если есть)
          if (step['image'] != null)
            ClipRRect(
              borderRadius: BorderRadius.circular(16),
              child: Image.network(
                step['image'],
                height: 200,
                fit: BoxFit.cover,
                errorBuilder: (_, __, ___) => const SizedBox.shrink(),
              ),
            ),

          const SizedBox(height: 24),

          // Текст инструкции
          Expanded(
            child: SingleChildScrollView(
              child: Text(
                step['text'] ?? 'Нет описания',
                style: const TextStyle(fontSize: 18, height: 1.6),
              ),
            ),
          ),

          const SizedBox(height: 24),

          // Кнопка "Добавить в инвентарь"
          OutlinedButton.icon(
            onPressed: _addProductFromStep,
            icon: const Icon(Icons.add_shopping_cart),
            label: const Text('Забыли продукт? Добавить'),
            style: OutlinedButton.styleFrom(
              padding: const EdgeInsets.symmetric(vertical: 12),
            ),
          ),

          const SizedBox(height: 16),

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
                    icon: const Icon(Icons.arrow_back),
                    label: const Text('Назад'),
                  ),
                )
              else
                const Spacer(),

              const SizedBox(width: 16),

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
                        icon: const Icon(Icons.arrow_forward),
                        label: const Text('Далее'),
                      )
                    : FilledButton.icon(
                        onPressed: _finishCooking,
                        icon: const Icon(Icons.check),
                        label: const Text('Завершить'),
                        style: FilledButton.styleFrom(
                          backgroundColor: Colors.green,
                        ),
                      ),
              ),
            ],
          ),
        ],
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
