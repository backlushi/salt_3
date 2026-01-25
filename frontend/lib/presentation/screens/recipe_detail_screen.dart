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

  /// ✅ FIXED: Modal for confirming bought ingredients with input fields
  /// FIX: Dispose controllers AFTER dialog closes to prevent "used after being disposed" error
  Future<List<Map<String, dynamic>>?> _showBoughtIngredientsModal(
    List<Map<String, dynamic>> ingredientsToFill,
    List<Map<String, dynamic>> missing,
    String hint,
  ) async {
    final controllers = <String, TextEditingController>{};
    final unitControllers = <String, TextEditingController>{};

    // Initialize controllers for each ingredient
    for (final ing in ingredientsToFill) {
      final name = ing['name'] as String;
      controllers[name] = TextEditingController(text: (ing['needed_grams'] ?? '').toString());
      unitControllers[name] = TextEditingController(text: ing['unit'] ?? 'г');
    }

    // ✅ FIX: Show dialog and dispose controllers AFTER it closes
    final result = await showDialog<List<Map<String, dynamic>>>(
      context: context,
      barrierDismissible: false,  // ✅ Prevent accidental dismiss
      builder: (context) => AlertDialog(
        title: const Text('Купили нужные продукты?'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (hint.isNotEmpty) ...[
                Text(hint, style: const TextStyle(fontSize: 14, color: Colors.blue)),
                const SizedBox(height: 12),
              ],
              const Text('Введите количество купленных продуктов:', style: TextStyle(fontWeight: FontWeight.bold)),
              const SizedBox(height: 12),
              ...ingredientsToFill.map((ing) {
                final name = ing['name'] as String;
                return Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(name, style: const TextStyle(fontWeight: FontWeight.w500)),
                      const SizedBox(height: 4),
                      Row(
                        children: [
                          Expanded(
                            flex: 2,
                            child: TextField(
                              controller: controllers[name],
                              keyboardType: TextInputType.number,
                              decoration: const InputDecoration(
                                labelText: 'Граммы',
                                border: OutlineInputBorder(),
                                isDense: true,
                              ),
                            ),
                          ),
                          const SizedBox(width: 8),
                          Expanded(
                            child: TextField(
                              controller: unitControllers[name],
                              decoration: const InputDecoration(
                                labelText: 'Ед.',
                                border: OutlineInputBorder(),
                                isDense: true,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                );
              }),
              const SizedBox(height: 16),
              const Text(
                'Поддержка: ручной ввод / OCR чека / голос / PDF',
                style: TextStyle(fontSize: 12, color: Colors.grey),
              ),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () {
              // ✅ FIX: Just close, dispose happens below
              Navigator.pop(context, null);
            },
            child: const Text('Отмена'),
          ),
          FilledButton(
            onPressed: () {
              // ✅ FIX: Save values BEFORE closing
              final confirmedIngredients = <Map<String, dynamic>>[];
              for (final ing in ingredientsToFill) {
                final name = ing['name'] as String;
                final grams = double.tryParse(controllers[name]?.text ?? '') ?? 0;
                final unit = unitControllers[name]?.text ?? 'г';
                confirmedIngredients.add({
                  'name': name,
                  'normalized_name': ing['normalized_name'] ?? name,
                  'ingredient_uri_id': ing['ingredient_uri_id'],
                  'bought_grams': grams,
                  'bought_unit': unit,
                });
              }
              // ✅ FIX: Close dialog with data
              Navigator.pop(context, confirmedIngredients);
            },
            child: const Text('Подтвердить'),
          ),
        ],
      ),
    );

    // ✅ FIX: Dispose controllers AFTER dialog fully closes using postFrameCallback
    // This ensures the dialog is completely removed from widget tree before disposing
    WidgetsBinding.instance.addPostFrameCallback((_) {
      for (final c in controllers.values) {
        c.dispose();
      }
      for (final c in unitControllers.values) {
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

  /// FIXED: Показать диалог со списком покупок и создать список через API
  Future<void> _showShoppingListDialog(Recipe recipe) async {
    await showDialog(
      context: context,
      builder: (context) => Consumer(
        builder: (context, ref, _) {
          final questionnaireState = ref.watch(questionnaireProvider);
          final favoriteStore = questionnaireState.favoriteStore;

          return AlertDialog(
            title: const Text('Список покупок'),
            content: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('Нужно докупить:'),
                  const SizedBox(height: 12),
                  ...recipe.missingIngredients.map((ing) => Padding(
                    padding: const EdgeInsets.only(bottom: 4),
                    child: Text(
                      '• ${ing['name']} - ${ing['quantity'] ?? ing['amount'] ?? ''} ${ing['unit'] ?? 'г'}',
                      style: const TextStyle(fontSize: 15),
                    ),
                  )),
                ],
              ),
            ),
            actions: [
              // FIXED: Кнопка "Пропустить"
              TextButton(
                onPressed: () => Navigator.of(context).pop(),
                child: const Text('Пропустить'),
              ),

              // FIXED: Кнопка "В магазин" - редирект в магазин пользователя
              if (favoriteStore != null && favoriteStore.isNotEmpty)
                OutlinedButton.icon(
                  onPressed: () async {
                    final navigator = Navigator.of(context);
                    final messenger = ScaffoldMessenger.of(context);

                    try {
                      final apiService = ref.read(apiServiceProvider);

                      // FIXED: Создаем список покупок в системе
                      await apiService.createShoppingList(widget.recipeId);

                      // Analytics: log order placed event
                      final analytics = ref.read(analyticsServiceProvider);
                      await analytics.logOrderPlaced(widget.recipeId, recipe.missingIngredients.length);

                      // FIXED: Формируем список продуктов для поиска
                      final ingredients = recipe.missingIngredients
                          .map((ing) => ing['name'] as String? ?? '')
                          .where((name) => name.isNotEmpty)
                          .join(', ');

                      // FIXED: Формируем URL магазина с поисковым запросом
                      String storeUrl = favoriteStore;
                      if (!storeUrl.startsWith('http://') && !storeUrl.startsWith('https://')) {
                        storeUrl = 'https://$storeUrl';
                      }

                      // FIXED: Добавляем параметры поиска для популярных магазинов
                      final uri = Uri.parse(storeUrl);
                      final searchQuery = ingredients;

                      Uri finalUri;
                      if (uri.host.contains('ozon.ru')) {
                        finalUri = uri.replace(queryParameters: {'text': searchQuery});
                      } else if (uri.host.contains('yandex.ru') || uri.host.contains('market.yandex.ru')) {
                        finalUri = uri.replace(path: '/search', queryParameters: {'text': searchQuery});
                      } else if (uri.host.contains('sbermarket.ru') || uri.host.contains('perekrestok.ru')) {
                        finalUri = uri.replace(queryParameters: {'q': searchQuery});
                      } else {
                        // Для неизвестных магазинов просто открываем главную страницу
                        finalUri = uri;
                      }

                      // FIXED: Редирект в магазин
                      if (await canLaunchUrl(finalUri)) {
                        await launchUrl(finalUri, mode: LaunchMode.externalApplication);
                        navigator.pop();

                        if (mounted) {
                          messenger.showSnackBar(
                            const SnackBar(content: Text('Список покупок создан! Открываем магазин...')),
                          );
                        }
                      } else {
                        if (mounted) {
                          messenger.showSnackBar(
                            SnackBar(content: Text('Не удалось открыть магазин: $storeUrl'), backgroundColor: Colors.orange),
                          );
                        }
                      }
                    } catch (e) {
                      if (mounted) {
                        messenger.showSnackBar(
                          SnackBar(content: Text('Ошибка: $e'), backgroundColor: Colors.red),
                        );
                      }
                    }
                  },
                  icon: const Icon(Icons.store),
                  label: const Text('В магазин'),
                  style: OutlinedButton.styleFrom(
                    foregroundColor: Colors.teal,
                  ),
                ),

              // FIXED: Кнопка "Заказать" - создание списка без редиректа
              FilledButton.icon(
                onPressed: () async {
                  final navigator = Navigator.of(context);
                  final messenger = ScaffoldMessenger.of(context);
                  navigator.pop();
                  try {
                    // FIXED: POST /create_shopping_list
                    final apiService = ref.read(apiServiceProvider);
                    await apiService.createShoppingList(widget.recipeId);

                    // Analytics: log order placed
                    final analytics = ref.read(analyticsServiceProvider);
                    await analytics.logOrderPlaced(widget.recipeId, recipe.missingIngredients.length);

                    if (mounted) {
                      messenger.showSnackBar(
                        const SnackBar(content: Text('Список покупок создан!')),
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
                icon: const Icon(Icons.shopping_bag),
                label: const Text('Заказать'),
              ),

              // Кнопка "Поделиться" - создать список и отправить в Telegram
              OutlinedButton.icon(
                onPressed: () async {
                  final navigator = Navigator.of(context);
                  final messenger = ScaffoldMessenger.of(context);

                  try {
                    // Создаем список покупок в системе
                    final apiService = ref.read(apiServiceProvider);
                    await apiService.createShoppingList(widget.recipeId);

                    // Analytics: log order placed (share)
                    final analytics = ref.read(analyticsServiceProvider);
                    await analytics.logOrderPlaced(widget.recipeId, recipe.missingIngredients.length);

                    // Формируем текст для отправки
                    final buffer = StringBuffer();
                    buffer.writeln('🛒 Список покупок');
                    buffer.writeln('📌 ${recipe.title}:');
                    buffer.writeln('');

                    for (final ing in recipe.missingIngredients) {
                      final name = ing['name'] ?? '';
                      final quantity = ing['quantity'] ?? ing['amount'] ?? '';
                      final unit = ing['unit'] ?? 'г';
                      buffer.writeln('  • $name — $quantity $unit');
                    }

                    buffer.writeln('');
                    buffer.writeln('📱 Отправлено из Salt App');

                    navigator.pop();

                    // Отправляем через системный интерфейс (Telegram и т.д.)
                    await Share.share(
                      buffer.toString(),
                      subject: 'Список покупок: ${recipe.title}',
                    );

                    if (mounted) {
                      messenger.showSnackBar(
                        const SnackBar(content: Text('Список добавлен и готов к отправке!')),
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
                icon: const Icon(Icons.share),
                label: const Text('Поделиться'),
                style: OutlinedButton.styleFrom(
                  foregroundColor: Colors.blue,
                ),
              ),
            ],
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
