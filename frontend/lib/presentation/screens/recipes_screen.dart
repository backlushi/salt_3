import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:cached_network_image/cached_network_image.dart';
import 'package:shadcn_ui/shadcn_ui.dart';
import 'package:salt_on_kitchen/core/models/recipe_model.dart';
import 'package:salt_on_kitchen/core/providers/dio_provider.dart';
import 'package:go_router/go_router.dart';

final recipeFeedsProvider = FutureProvider.autoDispose<Map<String, List<Recipe>>>((ref) async {
  final apiService = ref.read(apiServiceProvider);
  return await apiService.fetchRecipeFeeds();
});

final selectedRecipeIdProvider = StateProvider<String?>((ref) => null);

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

/// Экран рецептов - помещается на экране без вертикального скролла
class RecipesScreen extends ConsumerStatefulWidget {
  const RecipesScreen({super.key});

  @override
  ConsumerState<RecipesScreen> createState() => _RecipesScreenState();
}

class _RecipesScreenState extends ConsumerState<RecipesScreen> {
  List<Recipe> _bestMatchesRecipes = [];
  List<Recipe> _recommendationsRecipes = [];
  bool _isLoadingBestMatches = false;
  bool _isLoadingRecommendations = false;
  bool _noMoreBestMatches = false;
  bool _noMoreRecommendations = false;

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

  void _onBestMatchesScroll() {
    if (_isLoadingBestMatches || _noMoreBestMatches) return;
    final maxScroll = _bestMatchesController.position.maxScrollExtent;
    final currentScroll = _bestMatchesController.position.pixels;
    // FIXED: Load more when near end OR if content doesn't fill screen (maxScroll small)
    if (currentScroll >= maxScroll - 200 || maxScroll < 100) {
      _loadMoreRecipes('best_matches');
    }
  }

  void _onRecommendationsScroll() {
    if (_isLoadingRecommendations || _noMoreRecommendations) return;
    final maxScroll = _recommendationsController.position.maxScrollExtent;
    final currentScroll = _recommendationsController.position.pixels;
    // FIXED: Load more when near end OR if content doesn't fill screen
    if (currentScroll >= maxScroll - 200 || maxScroll < 100) {
      _loadMoreRecipes('recommendations');
    }
  }

  // FIXED: Auto-load more recipes if initial batch is too small
  void _checkAndLoadMoreIfNeeded() {
    // If we have few recipes, try loading more
    if (_bestMatchesRecipes.length < 5 && !_isLoadingBestMatches && !_noMoreBestMatches) {
      _loadMoreRecipes('best_matches');
    }
    if (_recommendationsRecipes.length < 5 && !_isLoadingRecommendations && !_noMoreRecommendations) {
      _loadMoreRecipes('recommendations');
    }
  }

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
      final excludeIds = feedType == 'best_matches'
          ? _bestMatchesRecipes.map((r) => r.id).toList()
          : _recommendationsRecipes.map((r) => r.id).toList();

      final newRecipes = await apiService.fetchNextRecipes(
        feed: feedType,
        excludeIds: excludeIds,
        limit: 3, // FIXED: Load 3 recipes at a time for smoother scrolling
      );

      if (!mounted) return;

      if (newRecipes.isEmpty) {
        setState(() {
          if (feedType == 'best_matches') {
            _noMoreBestMatches = true;
          } else {
            _noMoreRecommendations = true;
          }
        });
      } else {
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

    final shadTheme = ShadTheme.of(context);
    return Scaffold(
      backgroundColor: shadTheme.colorScheme.background,
      appBar: AppBar(
        title: Text('Рецепты', style: shadTheme.textTheme.h4),
        elevation: 0,
        backgroundColor: Colors.transparent,
        actions: [
          ShadButton.ghost(
            onPressed: () {
              setState(() {
                _bestMatchesRecipes = [];
                _recommendationsRecipes = [];
                _noMoreBestMatches = false;
                _noMoreRecommendations = false;
              });
              ref.invalidate(recipeFeedsProvider);
            },
            child: const Icon(Icons.refresh, size: 20),
          ),
        ],
      ),
      body: feedsAsync.when(
        data: (feeds) {
          final backendBestMatches = (feeds['best_matches'] as List<dynamic>?)?.cast<Recipe>() ?? [];
          final backendRecommendations = (feeds['recommendations'] as List<dynamic>?)?.cast<Recipe>() ?? [];

          if (_bestMatchesRecipes.isEmpty && backendBestMatches.isNotEmpty) {
            WidgetsBinding.instance.addPostFrameCallback((_) {
              if (mounted) {
                setState(() => _bestMatchesRecipes = backendBestMatches);
                // FIXED: Auto-load more if initial batch is small
                _checkAndLoadMoreIfNeeded();
              }
            });
          }
          if (_recommendationsRecipes.isEmpty && backendRecommendations.isNotEmpty) {
            WidgetsBinding.instance.addPostFrameCallback((_) {
              if (mounted) {
                setState(() => _recommendationsRecipes = backendRecommendations);
                // FIXED: Auto-load more if initial batch is small
                _checkAndLoadMoreIfNeeded();
              }
            });
          }

          final bestMatches = _bestMatchesRecipes.isNotEmpty ? _bestMatchesRecipes : backendBestMatches;
          final recommendations = _recommendationsRecipes.isNotEmpty ? _recommendationsRecipes : backendRecommendations;

          final backendSelectedId = feeds['selected_recipe_id'] as String?;
          if (backendSelectedId != null && backendSelectedId != selectedRecipeId) {
            Future.microtask(() {
              ref.read(selectedRecipeIdProvider.notifier).state = backendSelectedId;
            });
          }

          // Две ленты на полэкрана каждая, без вертикального скролла
          // Горизонтальный свайп работает независимо для каждой ленты
          return SafeArea(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // Лента 1: Подходящие рецепты (верхняя половина)
                Expanded(
                  child: _buildFeedSection(
                    context,
                    ref,
                    title: 'Подходящие',
                    subtitle: 'По вашим продуктам',
                    recipes: bestMatches,
                    showIngredientMatch: true,
                    selectedRecipeId: selectedRecipeId,
                    feedType: 'best_matches',
                    favoriteIds: favoriteIds,
                    scrollController: _bestMatchesController,
                    isLoading: _isLoadingBestMatches,
                  ),
                ),

                // Разделитель между лентами
                Container(
                  height: 1,
                  margin: const EdgeInsets.symmetric(horizontal: 16),
                  color: Colors.grey[200],
                ),

                // Лента 2: Рекомендации (нижняя половина)
                Expanded(
                  child: _buildFeedSection(
                    context,
                    ref,
                    title: 'Рекомендации',
                    subtitle: 'На основе предпочтений',
                    recipes: recommendations,
                    showIngredientMatch: false,
                    selectedRecipeId: selectedRecipeId,
                    feedType: 'recommendations',
                    favoriteIds: favoriteIds,
                    scrollController: _recommendationsController,
                    isLoading: _isLoadingRecommendations,
                  ),
                ),
              ],
            ),
          );
        },
        loading: () => Center(child: CircularProgressIndicator(color: shadTheme.colorScheme.primary)),
        error: (err, _) => Center(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                ShadAlert.destructive(
                  icon: const Icon(Icons.error_outline, size: 20),
                  title: const Text('Ошибка загрузки'),
                  description: Text(err.toString(), maxLines: 2, overflow: TextOverflow.ellipsis),
                ),
                const SizedBox(height: 16),
                ShadButton.outline(
                  onPressed: () => ref.invalidate(recipeFeedsProvider),
                  leading: const Padding(padding: EdgeInsets.only(right: 8), child: Icon(Icons.refresh, size: 18)),
                  child: const Text('Повторить'),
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
  }) {
    final shadTheme = ShadTheme.of(context);
    if (recipes.isEmpty) {
      return Center(
        child: Text('Нет рецептов', style: shadTheme.textTheme.muted),
      );
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // Заголовок секции
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
          child: Row(
            children: [
              Text(title, style: shadTheme.textTheme.h4),
              const SizedBox(width: 8),
              Text(subtitle, style: shadTheme.textTheme.muted.copyWith(fontSize: 13)),
            ],
          ),
        ),

        // Горизонтальный список карточек
        Expanded(
          child: ListView.builder(
            controller: scrollController,
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 12),
            itemCount: recipes.length + (isLoading ? 1 : 0),
            itemBuilder: (context, index) {
              if (index == recipes.length) {
                return const SizedBox(
                  width: 50,
                  child: Center(child: CircularProgressIndicator(strokeWidth: 2)),
                );
              }

              final recipe = recipes[index];
              final isSelected = recipe.id == selectedRecipeId;
              final isFavorite = favoriteIds.contains(recipe.id);
              return _buildRecipeCard(context, ref, recipe, showIngredientMatch, isSelected, feedType, isFavorite);
            },
          ),
        ),
      ],
    );
  }

  Widget _buildRecipeCard(
    BuildContext context,
    WidgetRef ref,
    Recipe recipe,
    bool showMatch,
    bool isSelected,
    String feedType,
    bool isFavorite,
  ) {
    final shadTheme = ShadTheme.of(context);
    final totalIngredients = recipe.availableIngredients.length +
        recipe.partialAvailableIngredients.length +
        recipe.missingIngredients.length;
    final availableCount = recipe.availableIngredients.length +
        recipe.partialAvailableIngredients.length;

    return GestureDetector(
      onTap: () => context.push('/recipe/${recipe.id}'),
      child: Container(
        width: 160,
        margin: const EdgeInsets.only(right: 12, bottom: 8),
        child: ShadCard(
          padding: EdgeInsets.zero,
          columnMainAxisAlignment: MainAxisAlignment.start,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              // Изображение
              Expanded(
                flex: 3,
                child: Stack(
                  fit: StackFit.expand,
                  children: [
                    ClipRRect(
                      borderRadius: const BorderRadius.vertical(top: Radius.circular(11)),
                      child: CachedNetworkImage(
                        imageUrl: recipe.imageUrl,
                        height: double.infinity,
                        width: double.infinity,
                        fit: BoxFit.cover,
                        memCacheHeight: 300,
                        memCacheWidth: 300,
                        placeholder: (context, url) => Container(color: shadTheme.colorScheme.muted),
                        errorWidget: (context, url, error) => Container(
                          color: shadTheme.colorScheme.muted,
                          child: Icon(Icons.restaurant, size: 40, color: shadTheme.colorScheme.mutedForeground),
                        ),
                      ),
                    ),
                    // Звёздочка избранного
                    Positioned(
                      top: 6,
                      left: 6,
                      child: GestureDetector(
                        onTap: () async {
                          try {
                            await ref.read(favoriteRecipeIdsProvider.notifier).toggle(recipe.id);
                          } catch (e) {
                            if (context.mounted) {
                              ScaffoldMessenger.of(context).showSnackBar(
                                SnackBar(content: Text('Ошибка: $e')),
                              );
                            }
                          }
                        },
                        child: Container(
                          padding: const EdgeInsets.all(4),
                          decoration: BoxDecoration(
                            color: Colors.black.withOpacity(0.4),
                            shape: BoxShape.circle,
                          ),
                          child: Icon(
                            isFavorite ? Icons.star : Icons.star_border,
                            color: isFavorite ? Colors.amber : Colors.white,
                            size: 18,
                          ),
                        ),
                      ),
                    ),
                  ],
                ),
              ),

              // Информация
              Expanded(
                flex: 2,
                child: Padding(
                  padding: const EdgeInsets.all(10),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        recipe.title,
                        style: shadTheme.textTheme.small.copyWith(fontWeight: FontWeight.w600),
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                      ),
                      const Spacer(),
                      if (showMatch && totalIngredients > 0)
                        Text(
                          '$availableCount из $totalIngredients',
                          style: shadTheme.textTheme.muted.copyWith(fontSize: 11),
                        ),
                      const SizedBox(height: 6),
                      // Кнопка выбора
                      SizedBox(
                        width: double.infinity,
                        height: 28,
                        child: isSelected
                            ? ShadButton.secondary(
                                onPressed: () async {
                                  try {
                                    final apiService = ref.read(apiServiceProvider);
                                    await apiService.unselectRecipe();
                                    ref.read(selectedRecipeIdProvider.notifier).state = null;
                                    ref.invalidate(recipeFeedsProvider);
                                  } catch (e) {
                                    if (context.mounted) {
                                      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Ошибка: $e')));
                                    }
                                  }
                                },
                                size: ShadButtonSize.sm,
                                backgroundColor: shadTheme.colorScheme.primary,
                                foregroundColor: shadTheme.colorScheme.primaryForeground,
                                child: const Text('Выбрано', style: TextStyle(fontSize: 11)),
                              )
                            : ShadButton.outline(
                                onPressed: () async {
                                  try {
                                    final apiService = ref.read(apiServiceProvider);
                                    await apiService.selectRecipe(recipe.id, feedType: feedType);
                                    ref.read(selectedRecipeIdProvider.notifier).state = recipe.id;
                                    ref.invalidate(recipeFeedsProvider);
                                  } catch (e) {
                                    if (context.mounted) {
                                      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Ошибка: $e')));
                                    }
                                  }
                                },
                                size: ShadButtonSize.sm,
                                child: const Text('Выбрать', style: TextStyle(fontSize: 11)),
                              ),
                      ),
                    ],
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
