import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:cached_network_image/cached_network_image.dart';
import 'package:shadcn_ui/shadcn_ui.dart';
import 'package:salt_on_kitchen/core/models/recipe_model.dart';
import 'package:salt_on_kitchen/core/providers/dio_provider.dart';

/// Определяет тип приёма пищи по времени суток
enum MealType { breakfast, lunch, dinner }

MealType getCurrentMealType() {
  final hour = DateTime.now().hour;
  if (hour >= 6 && hour < 12) return MealType.breakfast;
  if (hour >= 12 && hour < 17) return MealType.lunch;
  return MealType.dinner;
}

String getMealLabel(MealType type) {
  switch (type) {
    case MealType.breakfast: return 'Завтрак';
    case MealType.lunch: return 'Обед';
    case MealType.dinner: return 'Ужин';
  }
}

String getMealGreeting(MealType type) {
  switch (type) {
    case MealType.breakfast: return 'Доброе утро! Готовим завтрак';
    case MealType.lunch: return 'Время обеда! Что приготовим?';
    case MealType.dinner: return 'Добрый вечер! Готовим ужин';
  }
}

IconData getMealIcon(MealType type) {
  switch (type) {
    case MealType.breakfast: return Icons.wb_sunny_outlined;
    case MealType.lunch: return Icons.wb_cloudy_outlined;
    case MealType.dinner: return Icons.nightlight_outlined;
  }
}

/// Провайдер для рецепта "Сегодня" - топ-1 по подходящим ингредиентам
final todayRecipeProvider = FutureProvider<Recipe?>((ref) async {
  final apiService = ref.read(apiServiceProvider);
  try {
    final recipes = await apiService.fetchAvailableRecipes(limit: 1);
    return recipes.isNotEmpty ? recipes.first : null;
  } catch (e) {
    return null;
  }
});

/// Экран "Сегодня" - минималистичный, помещается на экране без скролла
class TodayScreenImproved extends ConsumerWidget {
  const TodayScreenImproved({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final todayRecipeAsync = ref.watch(todayRecipeProvider);
    final shadTheme = ShadTheme.of(context);
    final mealType = getCurrentMealType();

    return Scaffold(
      backgroundColor: shadTheme.colorScheme.background,
      appBar: AppBar(
        title: Row(
          children: [
            Icon(getMealIcon(mealType), size: 22),
            const SizedBox(width: 8),
            Text(getMealLabel(mealType), style: shadTheme.textTheme.h4),
          ],
        ),
        elevation: 0,
        backgroundColor: Colors.transparent,
        actions: [
          ShadButton.ghost(
            onPressed: () => ref.invalidate(todayRecipeProvider),
            child: const Icon(Icons.refresh, size: 20),
          ),
        ],
      ),
      body: todayRecipeAsync.when(
        loading: () => Center(
          child: CircularProgressIndicator(color: shadTheme.colorScheme.primary),
        ),
        error: (error, stack) => _buildErrorState(context, ref, error, shadTheme),
        data: (recipe) {
          if (recipe == null) {
            return _buildEmptyState(context, ref, shadTheme);
          }
          return _buildRecipeCard(context, ref, recipe, shadTheme, mealType);
        },
      ),
    );
  }

  /// Карточка рецепта
  Widget _buildRecipeCard(BuildContext context, WidgetRef ref, Recipe recipe, ShadThemeData shadTheme, MealType mealType) {
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // Заголовок с приёмом пищи
            Text(
              getMealGreeting(mealType),
              style: shadTheme.textTheme.muted,
            ),
            const SizedBox(height: 4),
            Text(
              recipe.title,
              style: shadTheme.textTheme.h3,
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
            ),

            const SizedBox(height: 12),

            // Фото рецепта
            Expanded(
              flex: 3,
              child: ShadCard(
                padding: EdgeInsets.zero,
                child: ClipRRect(
                  borderRadius: BorderRadius.circular(12),
                  child: CachedNetworkImage(
                    imageUrl: recipe.imageUrl,
                    width: double.infinity,
                    height: double.infinity,
                    fit: BoxFit.cover,
                    placeholder: (context, url) => Container(
                      color: shadTheme.colorScheme.muted,
                      child: Center(child: CircularProgressIndicator(strokeWidth: 2, color: shadTheme.colorScheme.primary)),
                    ),
                    errorWidget: (context, url, error) => _buildPlaceholderImage(shadTheme),
                  ),
                ),
              ),
            ),

            const SizedBox(height: 12),

            // Краткая инфо + статус ингредиентов
            Row(
              children: [
                if (recipe.difficulty != null) ...[
                  ShadBadge.secondary(child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(Icons.speed, size: 14, color: shadTheme.colorScheme.secondaryForeground),
                      const SizedBox(width: 4),
                      Text(recipe.difficulty!),
                    ],
                  )),
                  const SizedBox(width: 8),
                ],
                if (recipe.cooktime != null)
                  ShadBadge.secondary(child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(Icons.timer_outlined, size: 14, color: shadTheme.colorScheme.secondaryForeground),
                      const SizedBox(width: 4),
                      Text(recipe.cooktime!),
                    ],
                  )),
                const Spacer(),
                _buildIngredientStatus(recipe, shadTheme),
              ],
            ),

            const SizedBox(height: 12),

            // Кнопка "Приготовить" с подсказкой
            ShadTooltip(
              builder: (context) => const Text('Нажмите, чтобы посмотреть рецепт и начать готовить'),
              child: ShadButton(
                onPressed: () => context.push('/recipe/${recipe.id}'),
                size: ShadButtonSize.lg,
                leading: const Padding(
                  padding: EdgeInsets.only(right: 8),
                  child: Icon(Icons.play_arrow, size: 20),
                ),
                child: const Text('Приготовить'),
              ),
            ),
          ],
        ),
      ),
    );
  }

  /// Статус ингредиентов
  Widget _buildIngredientStatus(Recipe recipe, ShadThemeData shadTheme) {
    if (recipe.canCook) {
      return ShadBadge(
        backgroundColor: const Color(0xFF16A34A),
        child: const Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.check_circle, color: Colors.white, size: 14),
            SizedBox(width: 4),
            Text('Всё есть', style: TextStyle(color: Colors.white)),
          ],
        ),
      );
    } else if (recipe.canCookPartial == true) {
      return ShadBadge(
        backgroundColor: const Color(0xFFF59E0B),
        child: const Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.warning_amber, color: Colors.white, size: 14),
            SizedBox(width: 4),
            Text('Частично', style: TextStyle(color: Colors.white)),
          ],
        ),
      );
    }
    return const SizedBox.shrink();
  }

  Widget _buildPlaceholderImage(ShadThemeData shadTheme) {
    return Container(
      decoration: BoxDecoration(
        color: shadTheme.colorScheme.muted,
        borderRadius: BorderRadius.circular(12),
      ),
      child: Icon(Icons.restaurant, size: 60, color: shadTheme.colorScheme.mutedForeground),
    );
  }

  /// Пустое состояние
  Widget _buildEmptyState(BuildContext context, WidgetRef ref, ShadThemeData shadTheme) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Container(
              width: 80,
              height: 80,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: shadTheme.colorScheme.muted,
              ),
              child: Icon(Icons.restaurant_menu, size: 40, color: shadTheme.colorScheme.mutedForeground),
            ),
            const SizedBox(height: 20),
            Text('Нет рекомендаций', style: shadTheme.textTheme.h4),
            const SizedBox(height: 8),
            Text(
              'Добавьте продукты для персональных рекомендаций',
              style: shadTheme.textTheme.muted,
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 20),
            ShadTooltip(
              builder: (context) => const Text('Перейти к управлению продуктами на кухне'),
              child: ShadButton.outline(
                onPressed: () => context.push('/kitchen'),
                leading: const Padding(
                  padding: EdgeInsets.only(right: 8),
                  child: Icon(Icons.add, size: 18),
                ),
                child: const Text('Добавить продукты'),
              ),
            ),
          ],
        ),
      ),
    );
  }

  /// Ошибка
  Widget _buildErrorState(BuildContext context, WidgetRef ref, Object error, ShadThemeData shadTheme) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            ShadAlert.destructive(
              icon: const Icon(Icons.error_outline, size: 20),
              title: const Text('Ошибка загрузки'),
              description: Text(error.toString(), maxLines: 2, overflow: TextOverflow.ellipsis),
            ),
            const SizedBox(height: 16),
            ShadButton.outline(
              onPressed: () => ref.invalidate(todayRecipeProvider),
              leading: const Padding(
                padding: EdgeInsets.only(right: 8),
                child: Icon(Icons.refresh, size: 18),
              ),
              child: const Text('Повторить'),
            ),
          ],
        ),
      ),
    );
  }
}
