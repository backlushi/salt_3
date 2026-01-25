import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:salt_on_kitchen/core/models/recipe_model.dart';
import 'package:salt_on_kitchen/core/providers/dio_provider.dart';

class RecipeCardImproved extends ConsumerWidget {
  final Recipe recipe;
  final VoidCallback? onTap;
  final bool isFavorite; // Добавлено для состояния

  const RecipeCardImproved({
    super.key,
    required this.recipe,
    this.onTap,
    this.isFavorite = false,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return Card(
      margin: const EdgeInsets.only(right: 16, bottom: 8),
      elevation: 3,
      shadowColor: Colors.teal.withValues(alpha: 0.2),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
      child: SizedBox(
        width: 200,
        height: 260, // Фиксированная высота для предотвращения RenderFlex overflow
        child: GestureDetector(
          onTap: onTap,
          child: Stack(
            children: [
              Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  ClipRRect(
                    borderRadius: const BorderRadius.vertical(top: Radius.circular(20)),
                    child: Image.network(
                      recipe.imageUrl,
                      height: 140,
                      width: double.infinity,
                      fit: BoxFit.cover,
                      errorBuilder: (_, __, ___) => Container(
                        height: 140,
                        decoration: BoxDecoration(
                          gradient: LinearGradient(
                            colors: [Colors.teal.shade300, Colors.teal.shade600],
                          ),
                        ),
                        child: const Icon(Icons.restaurant_rounded, size: 50, color: Colors.white70),
                      ),
                    ),
                  ),
                  Padding(
                    padding: const EdgeInsets.all(12),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          recipe.title,
                          style: const TextStyle(fontSize: 14, fontWeight: FontWeight.bold),
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                        ),
                        const SizedBox(height: 8),
                        ElevatedButton(
                          onPressed: recipe.canCook ? onTap : null, // По ТЗ — "Сделать" ведёт в деталь
                          style: ElevatedButton.styleFrom(
                            backgroundColor: recipe.canCook ? Colors.teal : Colors.grey,
                            minimumSize: const Size(double.infinity, 36),
                          ),
                          child: Text(
                            recipe.canCook ? 'Сделать' : 'Недостающие',
                            style: const TextStyle(fontSize: 12),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
              // Звёздочка избранного в правом верхнем углу
              Positioned(
                top: 8,
                right: 8,
                child: IconButton(
                  icon: Icon(
                    isFavorite ? Icons.star : Icons.star_border,
                    color: isFavorite ? Colors.amber : Colors.white,
                    shadows: const [Shadow(color: Colors.black54, blurRadius: 4)],
                  ),
                  onPressed: () async {
                    final apiService = ref.read(apiServiceProvider);
                    await apiService.toggleFavorite(recipe.id, !isFavorite);
                    // TODO: Обновить UI после добавления в избранное (через setState или провайдер)
                  },
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}