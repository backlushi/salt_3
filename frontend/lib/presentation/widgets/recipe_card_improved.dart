import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:cached_network_image/cached_network_image.dart';
import 'package:salt_on_kitchen/core/models/recipe_model.dart';
import 'package:salt_on_kitchen/core/providers/dio_provider.dart';

class RecipeCardImproved extends ConsumerWidget {
  final Recipe recipe;
  final VoidCallback? onTap;
  final bool isFavorite;

  const RecipeCardImproved({
    super.key,
    required this.recipe,
    this.onTap,
    this.isFavorite = false,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final primary = Theme.of(context).colorScheme.primary;

    return Card(
      margin: const EdgeInsets.only(right: 16, bottom: 8),
      elevation: 3,
      shadowColor: primary.withValues(alpha: 0.18),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
      child: SizedBox(
        width: 200,
        height: recipe.hasKbzhu ? 295 : 260,
        child: GestureDetector(
          onTap: onTap,
          child: Stack(
            children: [
              Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  ClipRRect(
                    borderRadius: const BorderRadius.vertical(top: Radius.circular(20)),
                    child: CachedNetworkImage(
                      imageUrl: recipe.imageUrl,
                      height: 140,
                      width: double.infinity,
                      fit: BoxFit.cover,
                      placeholder: (context, url) => Container(
                        height: 140,
                        color: Colors.grey[200],
                        child: const Center(child: CircularProgressIndicator(strokeWidth: 2)),
                      ),
                      errorWidget: (context, url, error) => Container(
                        height: 140,
                        decoration: BoxDecoration(
                          gradient: LinearGradient(
                            colors: [
                              const Color(0xFFE8642C).withValues(alpha: 0.7),
                              const Color(0xFFE8642C),
                            ],
                          ),
                        ),
                        child: const Icon(Icons.restaurant_rounded, size: 50, color: Colors.white70),
                      ),
                    ),
                  ),
                  Expanded(
                    child: Padding(
                      padding: const EdgeInsets.all(10),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Text(
                            recipe.title,
                            style: const TextStyle(fontSize: 13, fontWeight: FontWeight.bold),
                            maxLines: 2,
                            overflow: TextOverflow.ellipsis,
                          ),

                          // КБЖУ строка (калории на порцию)
                          if (recipe.hasKbzhu) ...[
                            const SizedBox(height: 4),
                            Row(
                              children: [
                                Icon(Icons.local_fire_department_rounded,
                                    size: 13, color: primary),
                                const SizedBox(width: 3),
                                Text(
                                  '${recipe.caloriesPerServing?.toStringAsFixed(0) ?? "—"} ккал/порц.',
                                  style: TextStyle(
                                    fontSize: 11,
                                    color: primary,
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                              ],
                            ),
                          ],

                          const Spacer(),
                          ElevatedButton(
                            onPressed: recipe.canCook ? onTap : null,
                            style: ElevatedButton.styleFrom(
                              backgroundColor: recipe.canCook ? primary : Colors.grey[400],
                              foregroundColor: Colors.white,
                              minimumSize: const Size(double.infinity, 32),
                              padding: const EdgeInsets.symmetric(vertical: 6),
                              shape: RoundedRectangleBorder(
                                borderRadius: BorderRadius.circular(10),
                              ),
                            ),
                            child: Text(
                              recipe.canCook ? 'Готовить' : 'Недостающие',
                              style: const TextStyle(fontSize: 11),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ],
              ),
              // Звёздочка избранного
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