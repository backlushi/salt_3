import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:salt_on_kitchen/core/models/recipe_model.dart';
import 'package:salt_on_kitchen/core/providers/dio_provider.dart';
import 'package:salt_on_kitchen/core/services/notification_service.dart';
import 'package:salt_on_kitchen/core/utils/utils.dart'; // ADDED: Import getErrorMessage
import '../widgets/recipe_card_improved.dart'; // FIXED: Use RecipeCardImproved
import '../widgets/add_product_modal.dart'; // ADDED: Import add_product_modal

final recipeStateProvider = StateNotifierProvider<RecipeStateNotifier, RecipeState>((ref) {
  return RecipeStateNotifier(ref);
});

class RecipeState {
  final List<Recipe> recommendations; // Feed 1: Random/популярные (3 рецепта)
  final List<Recipe> bestMatches; // Feed 2: Best ingredient matches (3 рецепта)
  final bool isLoading;
  final String? error;

  RecipeState({
    this.recommendations = const [],
    this.bestMatches = const [],
    this.isLoading = false,
    this.error,
  });

  RecipeState copyWith({
    List<Recipe>? recommendations,
    List<Recipe>? bestMatches,
    bool? isLoading,
    String? error,
    bool clearError = false,
  }) {
    return RecipeState(
      recommendations: recommendations ?? this.recommendations,
      bestMatches: bestMatches ?? this.bestMatches,
      isLoading: isLoading ?? this.isLoading,
      error: clearError ? null : (error ?? this.error),
    );
  }
}

class RecipeStateNotifier extends StateNotifier<RecipeState> {
  final Ref ref;

  RecipeStateNotifier(this.ref) : super(RecipeState()) {
    fetchInitialData();
  }

  Future<void> fetchInitialData() async {
    state = state.copyWith(isLoading: true, clearError: true);
    try {
      final apiService = ref.read(apiServiceProvider);
      // НОВЫЙ: Используем /recipes/feeds endpoint для 2 лент
      final feeds = await apiService.fetchRecipeFeeds();

      print('[DEBUG] fetchRecipeFeeds result: $feeds');

      // Безопасное извлечение списков рецептов
      final recommendations = (feeds['recommendations'] as List<dynamic>?)
              ?.map((e) => e as Recipe)
              .toList() ?? <Recipe>[];
      final bestMatches = (feeds['best_matches'] as List<dynamic>?)
              ?.map((e) => e as Recipe)
              .toList() ?? <Recipe>[];

      print('[DEBUG] recommendations count: ${recommendations.length}');
      print('[DEBUG] bestMatches count: ${bestMatches.length}');

      state = state.copyWith(
        recommendations: recommendations,
        bestMatches: bestMatches,
        isLoading: false,
        clearError: true,
      );
    } catch (e, stackTrace) {
      print('[ERROR] fetchInitialData failed: $e');
      print('[STACK] $stackTrace');
      state = state.copyWith(
        isLoading: false,
        error: 'Не удалось загрузить данные: ${getErrorMessage(e)}',
        recommendations: [],
        bestMatches: [],
      );
    }
  }

  /// Подгрузить ещё рецепты для ленты "Подходящие рецепты"
  /// Вызывается когда пользователь доскроллил до конца
  Future<void> loadMoreBestMatches() async {
    try {
      final apiService = ref.read(apiServiceProvider);
      final excludeIds = [
        ...state.bestMatches.map((r) => r.id),
        ...state.recommendations.map((r) => r.id),
      ];

      final newRecipes = await apiService.fetchNextRecipes(
        feed: 'best_matches',
        excludeIds: excludeIds,
        limit: 3, // Подгружаем сразу 3
      );

      if (newRecipes.isNotEmpty) {
        state = state.copyWith(
          bestMatches: [...state.bestMatches, ...newRecipes],
          clearError: true,
        );
        print('[DEBUG] Loaded ${newRecipes.length} more best_matches');
      }
    } catch (e) {
      print('[ERROR] loadMoreBestMatches: $e');
    }
  }

  /// Подгрузить ещё рецепты для ленты "Рекомендации"
  Future<void> loadMoreRecommendations() async {
    try {
      final apiService = ref.read(apiServiceProvider);
      final excludeIds = [
        ...state.recommendations.map((r) => r.id),
        ...state.bestMatches.map((r) => r.id),
      ];

      final newRecipes = await apiService.fetchNextRecipes(
        feed: 'recommendations',
        excludeIds: excludeIds,
        limit: 3,
      );

      if (newRecipes.isNotEmpty) {
        state = state.copyWith(
          recommendations: [...state.recommendations, ...newRecipes],
          clearError: true,
        );
        print('[DEBUG] Loaded ${newRecipes.length} more recommendations');
      }
    } catch (e) {
      print('[ERROR] loadMoreRecommendations: $e');
    }
  }

  Future<void> consumeRecipe(String recipeId) async {
    try {
      final apiService = ref.read(apiServiceProvider);
      final notificationService = ref.read(notificationServiceProvider);
      final response = await apiService.consumeRecipe(recipeId, confirm: true);
      if (response['status'] == 'partial') {
        state = state.copyWith(
          error: 'Недостаточно ингредиентов: ${response['missing'].map((m) => "${m['name']}: нужно ${m['needed']} г").join(", ")}',
        );
      } else {
        // Ищем рецепт в обоих списках
        final recipe = state.bestMatches.firstWhere(
          (r) => r.id == recipeId,
          orElse: () => state.recommendations.firstWhere(
            (r) => r.id == recipeId,
            orElse: () => Recipe(id: recipeId, title: 'Рецепт', imageUrl: '', description: ''),
          ),
        );
        await notificationService.scheduleNotification(recipeId, recipe.title);
        state = state.copyWith(error: 'Рецепт успешно приготовлен', clearError: false);
      }
      await fetchInitialData();
    } catch (e) {
      state = state.copyWith(error: 'Не удалось приготовить рецепт: ${getErrorMessage(e)}');
    }
  }
}

class HomeScreen extends ConsumerWidget {
  const HomeScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final recipeState = ref.watch(recipeStateProvider);
    final recipeNotifier = ref.read(recipeStateProvider.notifier);

    ref.listen<RecipeState>(recipeStateProvider, (_, state) {
      if (state.error != null) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(state.error!),
            duration: const Duration(seconds: 3),
          ),
        );
      }

      // ADDED: Show motivation dialog if all recipes have canCook=false (empty inventory)
      if (!state.isLoading &&
          state.bestMatches.isNotEmpty &&
          state.bestMatches.every((r) => !r.canCook) &&
          state.recommendations.every((r) => !r.canCook)) {
        WidgetsBinding.instance.addPostFrameCallback((_) {
          showMotivationDialog(context);
        });
      }
    });

    return Scaffold(
      appBar: AppBar(title: const Text('Рецепты')),
      // ADDED: FAB for quick product add
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => showAddProductModal(context),
        icon: const Icon(Icons.add),
        label: const Text('Добавить продукт'),
        backgroundColor: Colors.teal,
      ),
      body: recipeState.isLoading
          ? const Center(child: CircularProgressIndicator())
          // FIXED: Added retry button when error and no data
          : recipeState.error != null && recipeState.recommendations.isEmpty && recipeState.bestMatches.isEmpty
              ? Center(
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      const Icon(Icons.error_outline, size: 64, color: Colors.red),
                      const SizedBox(height: 16),
                      Text('Ошибка: ${recipeState.error}'),
                      const SizedBox(height: 16),
                      ElevatedButton.icon(
                        onPressed: recipeNotifier.fetchInitialData,
                        icon: const Icon(Icons.refresh),
                        label: const Text('Повторить'),
                      ),
                    ],
                  ),
                )
              : RefreshIndicator(
                  onRefresh: recipeNotifier.fetchInitialData,
                  child: SingleChildScrollView(
                    physics: const AlwaysScrollableScrollPhysics(),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        // Feed 1: Рекомендации (random/популярные)
                        const Padding(
                          padding: EdgeInsets.all(12.0),
                          child: Text(
                            'Рекомендации',
                            style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
                          ),
                        ),
                        recipeState.recommendations.isEmpty
                            ? const Padding(
                                padding: EdgeInsets.all(16.0),
                                child: Center(
                                  child: Column(
                                    mainAxisSize: MainAxisSize.min,
                                    children: [
                                      Icon(Icons.restaurant, size: 48, color: Colors.grey),
                                      SizedBox(height: 8),
                                      Text(
                                        'Нет рекомендаций',
                                        style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                                      ),
                                      Text(
                                        'Попробуйте обновить',
                                        style: TextStyle(fontSize: 12, color: Colors.grey),
                                      ),
                                    ],
                                  ),
                                ),
                              )
                            : SizedBox(
                                height: 210,
                                child: NotificationListener<ScrollNotification>(
                                  onNotification: (scrollInfo) {
                                    // Подгружаем когда доскроллили до 80% списка
                                    if (scrollInfo.metrics.pixels >= scrollInfo.metrics.maxScrollExtent * 0.8) {
                                      recipeNotifier.loadMoreRecommendations();
                                    }
                                    return false;
                                  },
                                  child: ListView.builder(
                                    scrollDirection: Axis.horizontal,
                                    itemCount: recipeState.recommendations.length,
                                    itemBuilder: (context, index) {
                                      final recipe = recipeState.recommendations[index];
                                      return GestureDetector(
                                        onTap: () => context.push('/recipe/${recipe.id}'),
                                        child: RecipeCardImproved(recipe: recipe),
                                      );
                                    },
                                  ),
                                ),
                              ),

                        // Feed 2: Подходящие рецепты (best matches by ingredients)
                        const Padding(
                          padding: EdgeInsets.all(12.0),
                          child: Text(
                            'Подходящие рецепты',
                            style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
                          ),
                        ),
                        recipeState.bestMatches.isEmpty
                            ? const Padding(
                                padding: EdgeInsets.all(16.0),
                                child: Center(
                                  child: Column(
                                    mainAxisSize: MainAxisSize.min,
                                    children: [
                                      Icon(Icons.search_off, size: 48, color: Colors.grey),
                                      SizedBox(height: 8),
                                      Text(
                                        'Нет подходящих рецептов',
                                        style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                                      ),
                                      Text(
                                        'Добавьте продукты в инвентарь',
                                        style: TextStyle(fontSize: 12, color: Colors.grey),
                                      ),
                                    ],
                                  ),
                                ),
                              )
                            : SizedBox(
                                height: 210,
                                child: NotificationListener<ScrollNotification>(
                                  onNotification: (scrollInfo) {
                                    // Подгружаем когда доскроллили до 80% списка
                                    if (scrollInfo.metrics.pixels >= scrollInfo.metrics.maxScrollExtent * 0.8) {
                                      recipeNotifier.loadMoreBestMatches();
                                    }
                                    return false;
                                  },
                                  child: ListView.builder(
                                    scrollDirection: Axis.horizontal,
                                    itemCount: recipeState.bestMatches.length,
                                    itemBuilder: (context, index) {
                                      final recipe = recipeState.bestMatches[index];
                                      return GestureDetector(
                                        onTap: () => context.push('/recipe/${recipe.id}'),
                                        child: RecipeCardImproved(recipe: recipe),
                                      );
                                    },
                                  ),
                                ),
                              ),
                      ],
                    ),
                  ),
                ),
    );
  }
}

/// ADDED: Motivation dialog for empty inventory
void showMotivationDialog(BuildContext context) {
  showDialog(
    context: context,
    barrierDismissible: true,
    builder: (context) => AlertDialog(
      title: Row(
        children: [
          Icon(Icons.kitchen, color: Colors.teal),
          const SizedBox(width: 8),
          const Text('Добавьте продукты'),
        ],
      ),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(Icons.shopping_basket, size: 64, color: Colors.grey[400]),
          const SizedBox(height: 16),
          const Text(
            'Для персональных рекомендаций добавьте продукты из вашей кухни',
            textAlign: TextAlign.center,
            style: TextStyle(fontSize: 16),
          ),
          const SizedBox(height: 8),
          Text(
            'Мы подберем рецепты на основе ваших ингредиентов!',
            textAlign: TextAlign.center,
            style: TextStyle(fontSize: 14, color: Colors.grey[600]),
          ),
        ],
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(),
          child: const Text('Позже'),
        ),
        ElevatedButton.icon(
          onPressed: () {
            Navigator.of(context).pop();
            showAddProductModal(context);
          },
          icon: const Icon(Icons.add),
          label: const Text('Добавить продукты'),
          style: ElevatedButton.styleFrom(backgroundColor: Colors.teal),
        ),
      ],
    ),
  );
}
