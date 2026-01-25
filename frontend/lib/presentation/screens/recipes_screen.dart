import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:salt_on_kitchen/core/models/recipe_model.dart';
import 'package:salt_on_kitchen/core/providers/dio_provider.dart';
import 'package:go_router/go_router.dart';

final recipeFeedsProvider = FutureProvider.autoDispose<Map<String, List<Recipe>>>((ref) async {
  final apiService = ref.read(apiServiceProvider);
  return await apiService.fetchRecipeFeeds();
});

// FIXED: Provider to track selected recipe ID
final selectedRecipeIdProvider = StateProvider<String?>((ref) => null);

// NEW: Provider for favorite recipe IDs
final favoriteRecipeIdsProvider = StateNotifierProvider<FavoriteRecipeIdsNotifier, Set<String>>((ref) {
  return FavoriteRecipeIdsNotifier(ref);
});

class FavoriteRecipeIdsNotifier extends StateNotifier<Set<String>> {
  final Ref ref;

  FavoriteRecipeIdsNotifier(this.ref) : super({}) {
    _loadFavorites();
  }

  Future<void> _loadFavorites() async {
    try {
      final apiService = ref.read(apiServiceProvider);
      final favorites = await apiService.fetchFavorites();
      state = favorites.map((r) => r.id).toSet();
    } catch (e) {
      print('Error loading favorites: $e');
    }
  }

  Future<void> toggle(String recipeId) async {
    final apiService = ref.read(apiServiceProvider);
    final isFavorite = state.contains(recipeId);

    try {
      if (isFavorite) {
        await apiService.removeFromFavorites(recipeId);
        state = {...state}..remove(recipeId);
      } else {
        await apiService.addToFavorites(recipeId);
        state = {...state, recipeId};
      }
    } catch (e) {
      print('Error toggling favorite: $e');
      rethrow;
    }
  }

  bool isFavorite(String recipeId) => state.contains(recipeId);
}

/// Бесконечный скролл для ленты рецептов
/// При свайпе вправо подгружается следующий рецепт: R1,R2,R3 -> R1,R2,R3,R4 -> ...
class RecipesScreen extends ConsumerStatefulWidget {
  const RecipesScreen({super.key});

  @override
  ConsumerState<RecipesScreen> createState() => _RecipesScreenState();
}

class _RecipesScreenState extends ConsumerState<RecipesScreen> {
  // Динамические списки рецептов для каждой ленты
  List<Recipe> _bestMatchesRecipes = [];
  List<Recipe> _recommendationsRecipes = [];

  // Флаги загрузки для каждой ленты
  bool _isLoadingBestMatches = false;
  bool _isLoadingRecommendations = false;

  // Флаги "больше нет рецептов"
  bool _noMoreBestMatches = false;
  bool _noMoreRecommendations = false;

  // ScrollController для каждой ленты
  final ScrollController _bestMatchesController = ScrollController();
  final ScrollController _recommendationsController = ScrollController();

  @override
  void initState() {
    super.initState();
    _bestMatchesController.addListener(_onBestMatchesScroll);
    _recommendationsController.addListener(_onRecommendationsScroll);
  }

  @override
  void dispose() {
    _bestMatchesController.removeListener(_onBestMatchesScroll);
    _recommendationsController.removeListener(_onRecommendationsScroll);
    _bestMatchesController.dispose();
    _recommendationsController.dispose();
    super.dispose();
  }

  /// Детекция свайпа вправо до конца списка best_matches
  void _onBestMatchesScroll() {
    if (_isLoadingBestMatches || _noMoreBestMatches) return;

    final maxScroll = _bestMatchesController.position.maxScrollExtent;
    final currentScroll = _bestMatchesController.position.pixels;

    // Загружаем когда осталось 100 пикселей до конца
    if (currentScroll >= maxScroll - 100) {
      _loadMoreRecipes('best_matches');
    }
  }

  /// Детекция свайпа вправо до конца списка recommendations
  void _onRecommendationsScroll() {
    if (_isLoadingRecommendations || _noMoreRecommendations) return;

    final maxScroll = _recommendationsController.position.maxScrollExtent;
    final currentScroll = _recommendationsController.position.pixels;

    if (currentScroll >= maxScroll - 100) {
      _loadMoreRecipes('recommendations');
    }
  }

  /// Подгрузка следующего рецепта для ленты
  Future<void> _loadMoreRecipes(String feedType) async {
    if (feedType == 'best_matches') {
      if (_isLoadingBestMatches || _noMoreBestMatches) return;
      setState(() => _isLoadingBestMatches = true);
    } else {
      if (_isLoadingRecommendations || _noMoreRecommendations) return;
      setState(() => _isLoadingRecommendations = true);
    }

    try {
      final apiService = ref.read(apiServiceProvider);

      // Собираем ID уже показанных рецептов
      final excludeIds = feedType == 'best_matches'
          ? _bestMatchesRecipes.map((r) => r.id).toList()
          : _recommendationsRecipes.map((r) => r.id).toList();

      // Загружаем 1 новый рецепт
      final newRecipes = await apiService.fetchNextRecipes(
        feed: feedType,
        excludeIds: excludeIds,
        limit: 1,
      );

      if (!mounted) return;

      if (newRecipes.isEmpty) {
        // Больше рецептов нет
        setState(() {
          if (feedType == 'best_matches') {
            _noMoreBestMatches = true;
          } else {
            _noMoreRecommendations = true;
          }
        });
      } else {
        // Добавляем новый рецепт в конец списка
        setState(() {
          if (feedType == 'best_matches') {
            _bestMatchesRecipes = [..._bestMatchesRecipes, ...newRecipes];
          } else {
            _recommendationsRecipes = [..._recommendationsRecipes, ...newRecipes];
          }
        });
      }
    } catch (e) {
      print('Error loading more recipes: $e');
    } finally {
      if (mounted) {
        setState(() {
          if (feedType == 'best_matches') {
            _isLoadingBestMatches = false;
          } else {
            _isLoadingRecommendations = false;
          }
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final feedsAsync = ref.watch(recipeFeedsProvider);
    final selectedRecipeId = ref.watch(selectedRecipeIdProvider);
    final favoriteIds = ref.watch(favoriteRecipeIdsProvider);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Рецепты'),
        elevation: 0,
        backgroundColor: Colors.transparent,
      ),
      body: feedsAsync.when(
        data: (feeds) {
          // Инициализируем локальные списки из feeds (только при первой загрузке)
          final backendBestMatches = (feeds['best_matches'] as List<dynamic>?)?.cast<Recipe>() ?? [];
          final backendRecommendations = (feeds['recommendations'] as List<dynamic>?)?.cast<Recipe>() ?? [];

          // Если локальные списки пустые - инициализируем из backend
          if (_bestMatchesRecipes.isEmpty && backendBestMatches.isNotEmpty) {
            WidgetsBinding.instance.addPostFrameCallback((_) {
              if (mounted) {
                setState(() {
                  _bestMatchesRecipes = backendBestMatches;
                });
              }
            });
          }
          if (_recommendationsRecipes.isEmpty && backendRecommendations.isNotEmpty) {
            WidgetsBinding.instance.addPostFrameCallback((_) {
              if (mounted) {
                setState(() {
                  _recommendationsRecipes = backendRecommendations;
                });
              }
            });
          }

          // Используем локальные списки если они есть, иначе backend
          final bestMatches = _bestMatchesRecipes.isNotEmpty ? _bestMatchesRecipes : backendBestMatches;
          final recommendations = _recommendationsRecipes.isNotEmpty ? _recommendationsRecipes : backendRecommendations;

          // Синхронизируем selected_recipe_id из backend ответа
          final backendSelectedId = feeds['selected_recipe_id'] as String?;
          if (backendSelectedId != null && backendSelectedId != selectedRecipeId) {
            Future.microtask(() {
              ref.read(selectedRecipeIdProvider.notifier).state = backendSelectedId;
            });
          }

          return RefreshIndicator(
            onRefresh: () async {
              // При pull-to-refresh сбрасываем локальные списки
              setState(() {
                _bestMatchesRecipes = [];
                _recommendationsRecipes = [];
                _noMoreBestMatches = false;
                _noMoreRecommendations = false;
              });
              ref.invalidate(recipeFeedsProvider);
            },
            child: SingleChildScrollView(
              physics: const AlwaysScrollableScrollPhysics(),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  // Лента 1: Подходящие по ингредиентам
                  _buildFeedSection(
                    context,
                    ref,
                    title: 'Подходящие рецепты',
                    subtitle: 'По вашим продуктам',
                    recipes: bestMatches,
                    showIngredientMatch: true,
                    selectedRecipeId: selectedRecipeId,
                    feedType: 'best_matches',
                    favoriteIds: favoriteIds,
                    scrollController: _bestMatchesController,
                    isLoading: _isLoadingBestMatches,
                    noMore: _noMoreBestMatches,
                  ),

                  const SizedBox(height: 24),

                  // Лента 2: Рекомендации на основе истории
                  _buildFeedSection(
                    context,
                    ref,
                    title: 'Рекомендации',
                    subtitle: 'На основе ваших предпочтений',
                    recipes: recommendations,
                    showIngredientMatch: false,
                    selectedRecipeId: selectedRecipeId,
                    feedType: 'recommendations',
                    favoriteIds: favoriteIds,
                    scrollController: _recommendationsController,
                    isLoading: _isLoadingRecommendations,
                    noMore: _noMoreRecommendations,
                  ),
                ],
              ),
            ),
          );
        },
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (err, _) => Center(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                const Icon(Icons.error_outline, size: 64, color: Colors.red),
                const SizedBox(height: 16),
                const Text(
                  'Ошибка загрузки рецептов',
                  style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
                ),
                const SizedBox(height: 8),
                Text(
                  err.toString(),
                  textAlign: TextAlign.center,
                  style: TextStyle(color: Colors.grey[600]),
                ),
                const SizedBox(height: 24),
                ElevatedButton.icon(
                  onPressed: () => ref.invalidate(recipeFeedsProvider),
                  icon: const Icon(Icons.refresh),
                  label: const Text('Повторить'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildFeedSection(
    BuildContext context,
    WidgetRef ref, {
    required String title,
    required String subtitle,
    required List<Recipe> recipes,
    required bool showIngredientMatch,
    required String? selectedRecipeId,
    required String feedType,
    required Set<String> favoriteIds,
    required ScrollController scrollController,
    required bool isLoading,
    required bool noMore,
  }) {
    if (recipes.isEmpty) return const SizedBox.shrink();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                title,
                style: const TextStyle(fontSize: 22, fontWeight: FontWeight.bold),
              ),
              const SizedBox(height: 4),
              Text(
                subtitle,
                style: TextStyle(fontSize: 14, color: Colors.grey[600]),
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        SizedBox(
          height: 320,
          child: ListView.builder(
            controller: scrollController,
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 16),
            // +1 для индикатора загрузки
            itemCount: recipes.length + (isLoading ? 1 : 0),
            itemBuilder: (context, index) {
              // Индикатор загрузки в конце
              if (index == recipes.length) {
                return Container(
                  width: 60,
                  alignment: Alignment.center,
                  child: const CircularProgressIndicator(),
                );
              }

              final recipe = recipes[index];
              final isSelected = recipe.id == selectedRecipeId;
              final isFavorite = favoriteIds.contains(recipe.id);
              return _buildRecipeCard(context, ref, recipe, showIngredientMatch, isSelected, feedType, isFavorite);
            },
          ),
        ),
        // Индикатор "больше нет рецептов"
        if (noMore)
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: Text(
              'Все рецепты загружены',
              style: TextStyle(fontSize: 12, color: Colors.grey[500]),
            ),
          ),
        const SizedBox(height: 16),
      ],
    );
  }

  Widget _buildRecipeCard(BuildContext context, WidgetRef ref, Recipe recipe, bool showMatch, bool isSelected, String feedType, bool isFavorite) {
    final totalIngredients = recipe.availableIngredients.length +
        recipe.partialAvailableIngredients.length +
        recipe.missingIngredients.length;
    final availableCount = recipe.availableIngredients.length +
        recipe.partialAvailableIngredients.length;

    return GestureDetector(
      onTap: () => context.push('/recipe/${recipe.id}'),
      child: Container(
        width: 200,
        margin: const EdgeInsets.only(right: 12),
        child: Card(
          clipBehavior: Clip.antiAlias,
          color: isSelected ? Colors.green.withValues(alpha: 0.1) : null,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(16),
            side: BorderSide(
              color: isSelected ? Colors.green : Colors.green.withValues(alpha: 0.3),
              width: isSelected ? 2.5 : 1.5,
            ),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              // Изображение
              Stack(
                children: [
                  Image.network(
                    recipe.imageUrl,
                    height: 140,
                    width: double.infinity,
                    fit: BoxFit.cover,
                    errorBuilder: (_, __, ___) => Container(
                      height: 140,
                      color: Colors.grey[300],
                      child: const Icon(Icons.restaurant, size: 60, color: Colors.grey),
                    ),
                  ),
                  // Favorite star button (top-left)
                  Positioned(
                    top: 4,
                    left: 4,
                    child: Material(
                      color: Colors.transparent,
                      child: InkWell(
                        borderRadius: BorderRadius.circular(20),
                        onTap: () async {
                          try {
                            await ref.read(favoriteRecipeIdsProvider.notifier).toggle(recipe.id);
                            if (context.mounted) {
                              ScaffoldMessenger.of(context).showSnackBar(
                                SnackBar(
                                  content: Text(isFavorite ? 'Удалено из избранного' : 'Добавлено в избранное'),
                                  duration: const Duration(seconds: 1),
                                ),
                              );
                            }
                          } catch (e) {
                            if (context.mounted) {
                              ScaffoldMessenger.of(context).showSnackBar(
                                SnackBar(content: Text('Ошибка: $e')),
                              );
                            }
                          }
                        },
                        child: Container(
                          padding: const EdgeInsets.all(6),
                          decoration: BoxDecoration(
                            color: Colors.black.withValues(alpha: 0.4),
                            shape: BoxShape.circle,
                          ),
                          child: Icon(
                            isFavorite ? Icons.star : Icons.star_border,
                            color: isFavorite ? Colors.amber : Colors.white,
                            size: 22,
                          ),
                        ),
                      ),
                    ),
                  ),
                  // Show "Готово" only if consumed within last 24 hours
                  if (recipe.consumedAt != null &&
                      DateTime.now().difference(recipe.consumedAt!).inHours < 24)
                    Positioned(
                      top: 8,
                      right: 8,
                      child: Container(
                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                        decoration: BoxDecoration(
                          color: Colors.green,
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: const Text(
                          'Готово',
                          style: TextStyle(color: Colors.white, fontSize: 12),
                        ),
                      ),
                    ),
                ],
              ),

              // Название и информация
              Padding(
                padding: const EdgeInsets.all(12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      recipe.title,
                      style: const TextStyle(fontSize: 15, fontWeight: FontWeight.bold),
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                    const SizedBox(height: 8),
                    if (showMatch && totalIngredients > 0)
                      Text(
                        'У вас есть $availableCount из $totalIngredients',
                        style: const TextStyle(fontSize: 12, color: Colors.amber),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                    if (recipe.cooktime != null)
                      Text(
                        recipe.cooktime!,
                        style: TextStyle(fontSize: 12, color: Colors.grey[600]),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                    const SizedBox(height: 8),
                    // Select/Unselect button
                    SizedBox(
                      width: double.infinity,
                      child: FilledButton.tonal(
                        onPressed: () async {
                          try {
                            final apiService = ref.read(apiServiceProvider);
                            if (isSelected) {
                              await apiService.unselectRecipe();
                              ref.read(selectedRecipeIdProvider.notifier).state = null;
                              ref.invalidate(recipeFeedsProvider);
                              if (context.mounted) {
                                ScaffoldMessenger.of(context).showSnackBar(
                                  const SnackBar(content: Text('Выбор отменён')),
                                );
                              }
                            } else {
                              await apiService.selectRecipe(recipe.id, feedType: feedType);
                              ref.read(selectedRecipeIdProvider.notifier).state = recipe.id;
                              ref.invalidate(recipeFeedsProvider);
                              if (context.mounted) {
                                ScaffoldMessenger.of(context).showSnackBar(
                                  SnackBar(content: Text('Рецепт "${recipe.title}" выбран')),
                                );
                              }
                            }
                          } catch (e) {
                            if (context.mounted) {
                              ScaffoldMessenger.of(context).showSnackBar(
                                SnackBar(content: Text('Ошибка: $e')),
                              );
                            }
                          }
                        },
                        style: FilledButton.styleFrom(
                          backgroundColor: isSelected ? Colors.green : null,
                          foregroundColor: isSelected ? Colors.white : null,
                          padding: const EdgeInsets.symmetric(vertical: 8),
                        ),
                        child: Text(
                          isSelected ? 'Отменить выбор' : 'Выбрать',
                          style: const TextStyle(fontSize: 12),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
