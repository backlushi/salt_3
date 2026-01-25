import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:salt_on_kitchen/core/models/recipe_model.dart';
import 'package:salt_on_kitchen/core/providers/dio_provider.dart';

/// Провайдер для рецепта "Сегодня" - топ-1 по подходящим ингредиентам
/// Вкладка "Рецепты" начинается со второго рецепта, чтобы не было повторений
final todayRecipeProvider = FutureProvider<Recipe?>((ref) async {
  final apiService = ref.read(apiServiceProvider);
  try {
    // Топ-1 рецепт по подходящим ингредиентам
    final recipes = await apiService.fetchAvailableRecipes(limit: 1);
    return recipes.isNotEmpty ? recipes.first : null;
  } catch (e) {
    return null;
  }
});

/// Экран "Сегодня" - минималистичный, с одним рецептом и кнопкой "Сделать"
/// ТЗ: не давить, предлагать, мягко. Если инвентаря мало - мотивация добавить продукты
class TodayScreenImproved extends ConsumerWidget {
  const TodayScreenImproved({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final todayRecipeAsync = ref.watch(todayRecipeProvider);

    return Scaffold(
      backgroundColor: Colors.grey[50],
      appBar: AppBar(
        title: const Text('Сегодня', style: TextStyle(fontWeight: FontWeight.w600)),
        elevation: 0,
        backgroundColor: Colors.transparent,
        actions: [
          // Рефреш кнопка
          IconButton(
            icon: const Icon(Icons.refresh),
            onPressed: () => ref.invalidate(todayRecipeProvider),
            tooltip: 'Обновить',
          ),
        ],
      ),
      body: todayRecipeAsync.when(
        loading: () => Center(
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              CircularProgressIndicator(color: Colors.teal),
              const SizedBox(height: 16),
              Text('Подбираем рецепт для вас...', style: TextStyle(color: Colors.grey[600])),
            ],
          ),
        ),
        error: (error, stack) => _buildErrorState(context, ref, error),
        data: (recipe) {
          if (recipe == null) {
            return _buildEmptyState(context, ref);
          }

          return _buildRecipeCard(context, ref, recipe);
        },
      ),
    );
  }

  /// Карточка рецепта - минималистичная, с акцентом на кнопку "Сделать"
  Widget _buildRecipeCard(BuildContext context, WidgetRef ref, Recipe recipe) {
    return SingleChildScrollView(
      padding: const EdgeInsets.all(24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // Приветствие
          Text(
            'Готовим сегодня',
            style: TextStyle(fontSize: 14, color: Colors.grey[600], fontWeight: FontWeight.w500),
          ),
          const SizedBox(height: 8),

          // Название рецепта
          Text(
            recipe.title,
            style: const TextStyle(fontSize: 28, fontWeight: FontWeight.bold, height: 1.2),
          ),

          const SizedBox(height: 24),

          // Фото рецепта
          ClipRRect(
            borderRadius: BorderRadius.circular(20),
            child: Image.network(
              recipe.imageUrl,
              height: 280,
              width: double.infinity,
              fit: BoxFit.cover,
              errorBuilder: (_, __, ___) => _buildPlaceholderImage(),
            ),
          ),

          const SizedBox(height: 24),

          // Краткая инфо (сложность, время)
          Row(
            children: [
              if (recipe.difficulty != null) ...[
                _buildInfoChip(Icons.speed, recipe.difficulty!),
                const SizedBox(width: 12),
              ],
              if (recipe.cooktime != null) _buildInfoChip(Icons.timer_outlined, recipe.cooktime!),
            ],
          ),

          const SizedBox(height: 24),

          const SizedBox(height: 32),

          // Кнопка "Приготовить"
          ElevatedButton(
            onPressed: () => context.push('/recipe/${recipe.id}'),
            style: ElevatedButton.styleFrom(
              backgroundColor: Colors.teal,
              padding: const EdgeInsets.symmetric(vertical: 18),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
              elevation: 0,
            ),
            child: const Text(
              'Сделать',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.w600),
            ),
          ),

          const SizedBox(height: 16),

          // Статус доступности ингредиентов
          _buildIngredientStatus(recipe),
        ],
      ),
    );
  }

  /// Статус ингредиентов - лаконично, без паники
  Widget _buildIngredientStatus(Recipe recipe) {
    if (recipe.canCook) {
      return Container(
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: Colors.green[50],
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: Colors.green[200]!),
        ),
        child: Row(
          children: [
            Icon(Icons.check_circle_outline, color: Colors.green[700], size: 24),
            const SizedBox(width: 12),
            Expanded(
              child: Text(
                'Все ингредиенты доступны',
                style: TextStyle(fontSize: 15, color: Colors.green[800], fontWeight: FontWeight.w500),
              ),
            ),
          ],
        ),
      );
    } else if (recipe.canCookPartial == true) {
      return Container(
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: Colors.orange[50],
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: Colors.orange[200]!),
        ),
        child: Row(
          children: [
            Icon(Icons.warning_amber_outlined, color: Colors.orange[700], size: 24),
            const SizedBox(width: 12),
            Expanded(
              child: Text(
                'Некоторых продуктов не хватает',
                style: TextStyle(fontSize: 15, color: Colors.orange[800], fontWeight: FontWeight.w500),
              ),
            ),
          ],
        ),
      );
    } else {
      return Container(
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: Colors.blue[50],
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: Colors.blue[200]!),
        ),
        child: Row(
          children: [
            Icon(Icons.info_outline, color: Colors.blue[700], size: 24),
            const SizedBox(width: 12),
            Expanded(
              child: Text(
                'Проверьте список ингредиентов',
                style: TextStyle(fontSize: 15, color: Colors.blue[800], fontWeight: FontWeight.w500),
              ),
            ),
          ],
        ),
      );
    }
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
          Text(label, style: TextStyle(fontSize: 13, color: Colors.grey[800], fontWeight: FontWeight.w500)),
        ],
      ),
    );
  }

  Widget _buildPlaceholderImage() {
    return Container(
      height: 280,
      decoration: BoxDecoration(
        color: Colors.grey[200],
        borderRadius: BorderRadius.circular(20),
      ),
      child: Icon(Icons.restaurant, size: 80, color: Colors.grey[400]),
    );
  }

  /// FIXED: Пустое состояние - мотивация добавить продукты (3.2)
  Widget _buildEmptyState(BuildContext context, WidgetRef ref) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(Icons.restaurant_menu, size: 80, color: Colors.grey[300]),
            const SizedBox(height: 24),
            const Text(
              'Нет рекомендаций',
              style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 12),
            Text(
              'Добавьте продукты из вашей кухни для персональных рекомендаций',
              style: TextStyle(fontSize: 15, color: Colors.grey[600], height: 1.4),
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 32),
            ElevatedButton.icon(
              onPressed: () => context.push('/kitchen'),
              icon: const Icon(Icons.add),
              label: const Text('Добавить продукты'),
              style: ElevatedButton.styleFrom(
                backgroundColor: Colors.teal,
                padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 14),
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
              ),
            ),
          ],
        ),
      ),
    );
  }

  /// FIXED: Ошибка - retry с отображением конкретной ошибки
  Widget _buildErrorState(BuildContext context, WidgetRef ref, Object error) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            const Icon(Icons.error_outline, size: 64, color: Colors.red),
            const SizedBox(height: 16),
            const Text(
              'Ошибка загрузки рецепта',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 8),
            Text(
              error.toString(),
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 14, color: Colors.grey[600]),
            ),
            const SizedBox(height: 24),
            ElevatedButton.icon(
              onPressed: () => ref.invalidate(todayRecipeProvider),
              icon: const Icon(Icons.refresh),
              label: const Text('Повторить'),
              style: ElevatedButton.styleFrom(
                backgroundColor: Colors.teal,
                padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 12),
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
