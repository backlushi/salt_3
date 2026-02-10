import 'package:flutter/material.dart';
import 'package:cached_network_image/cached_network_image.dart';

/// Виджет со свайпами для шагов рецепта (Badoo-style)
/// ТЗ: свайп вправо = следующий, влево = предыдущий
/// Встроенный помощник готовки с прогресс-баром и кнопкой "Завершить"
class SwipeableRecipeSteps extends StatefulWidget {
  final List<Map<String, dynamic>> steps; // [{text, image}, ...]
  final String recipeId;
  final Function(int stepIndex) onStepChanged;
  final Function() onComplete;

  const SwipeableRecipeSteps({
    super.key,
    required this.steps,
    required this.recipeId,
    required this.onStepChanged,
    required this.onComplete,
  });

  @override
  _SwipeableRecipeStepsState createState() => _SwipeableRecipeStepsState();
}

class _SwipeableRecipeStepsState extends State<SwipeableRecipeSteps> {
  late PageController _pageController;
  int _currentStep = 0;
  final Set<int> _completedSteps = {};

  @override
  void initState() {
    super.initState();
    _pageController = PageController(initialPage: 0);
  }

  @override
  void dispose() {
    _pageController.dispose();
    super.dispose();
  }

  void _onPageChanged(int index) {
    setState(() => _currentStep = index);
    widget.onStepChanged(index);
  }

  void _toggleStepComplete() {
    setState(() {
      if (_completedSteps.contains(_currentStep)) {
        _completedSteps.remove(_currentStep);
      } else {
        _completedSteps.add(_currentStep);
      }
    });
  }

  void _nextStep() {
    if (_currentStep < widget.steps.length - 1) {
      _pageController.nextPage(
        duration: const Duration(milliseconds: 300),
        curve: Curves.easeInOut,
      );
    }
  }

  void _previousStep() {
    if (_currentStep > 0) {
      _pageController.previousPage(
        duration: const Duration(milliseconds: 300),
        curve: Curves.easeInOut,
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        // Прогресс-бар и заголовок
        _buildHeader(),

        const SizedBox(height: 16),

        // Свайп-карточки шагов
        Expanded(
          child: PageView.builder(
            controller: _pageController,
            onPageChanged: _onPageChanged,
            itemCount: widget.steps.length,
            itemBuilder: (context, index) {
              return _buildStepCard(index);
            },
          ),
        ),

        const SizedBox(height: 16),

        // Навигация (стрелки + чекбокс + завершить)
        _buildNavigation(),
      ],
    );
  }

  /// Заголовок с прогрессом
  Widget _buildHeader() {
    final progress = widget.steps.isEmpty ? 0.0 : (_currentStep + 1) / widget.steps.length;

    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 24),
          child: Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(
                'Шаг ${_currentStep + 1} из ${widget.steps.length}',
                style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
              ),
              Text(
                '${_completedSteps.length}/${widget.steps.length} готово',
                style: TextStyle(fontSize: 14, color: Colors.grey[600]),
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        LinearProgressIndicator(
          value: progress,
          backgroundColor: Colors.grey[200],
          valueColor: const AlwaysStoppedAnimation<Color>(Colors.teal),
          minHeight: 6,
        ),
      ],
    );
  }

  /// Карточка шага (свайп)
  Widget _buildStepCard(int index) {
    final step = widget.steps[index];
    final text = step['text'] as String? ?? '';
    final imageUrl = step['image'] as String?;

    return GestureDetector(
      onHorizontalDragEnd: (details) {
        if (details.primaryVelocity != null) {
          if (details.primaryVelocity! > 0) {
            // Свайп вправо -> предыдущий
            _previousStep();
          } else if (details.primaryVelocity! < 0) {
            // Свайп влево -> следующий
            _nextStep();
          }
        }
      },
      child: Container(
        margin: const EdgeInsets.symmetric(horizontal: 24),
        padding: const EdgeInsets.all(24),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(24),
          boxShadow: [
            BoxShadow(
              color: Colors.black.withValues(alpha: 0.08),
              blurRadius: 20,
              offset: const Offset(0, 4),
            ),
          ],
        ),
        child: SingleChildScrollView(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              // Иконка шага
              Container(
                width: 48,
                height: 48,
                decoration: BoxDecoration(
                  color: _completedSteps.contains(index) ? Colors.green[100] : Colors.teal[50],
                  shape: BoxShape.circle,
                ),
                child: Icon(
                  _completedSteps.contains(index) ? Icons.check : Icons.restaurant,
                  color: _completedSteps.contains(index) ? Colors.green[700] : Colors.teal[700],
                ),
              ),

              const SizedBox(height: 20),

              // Текст шага
              Text(
                text,
                style: TextStyle(
                  fontSize: 18,
                  height: 1.6,
                  color: Colors.grey[800],
                  decoration: _completedSteps.contains(index) ? TextDecoration.lineThrough : null,
                ),
              ),

              const SizedBox(height: 24),

              // Фото шага (если есть)
              if (imageUrl != null && imageUrl.isNotEmpty)
                ClipRRect(
                  borderRadius: BorderRadius.circular(16),
                  child: CachedNetworkImage(
                    imageUrl: imageUrl,
                    height: 200,
                    width: double.infinity,
                    fit: BoxFit.cover,
                    placeholder: (context, url) => Container(
                      height: 200,
                      decoration: BoxDecoration(
                        color: Colors.grey[200],
                        borderRadius: BorderRadius.circular(16),
                      ),
                      child: const Center(child: CircularProgressIndicator(strokeWidth: 2)),
                    ),
                    errorWidget: (context, url, error) => Container(
                      height: 200,
                      decoration: BoxDecoration(
                        color: Colors.grey[200],
                        borderRadius: BorderRadius.circular(16),
                      ),
                      child: Icon(Icons.image_not_supported, size: 48, color: Colors.grey[400]),
                    ),
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }

  /// FIXED: Навигация (Confirm/Skip buttons, стрелки, завершить)
  Widget _buildNavigation() {
    final isLastStep = _currentStep == widget.steps.length - 1;

    return SafeArea(
      top: false,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 12),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            // FIXED: Confirm step / Skip buttons
            Row(
              children: [
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: () {
                      // Skip step without marking as completed
                      _nextStep();
                    },
                    icon: const Icon(Icons.skip_next, size: 18),
                    label: const Text('Пропустить', style: TextStyle(fontSize: 13)),
                    style: OutlinedButton.styleFrom(
                      padding: const EdgeInsets.symmetric(vertical: 12),
                      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                    ),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: FilledButton.icon(
                    onPressed: () {
                      // Mark step as completed and move to next
                      if (!_completedSteps.contains(_currentStep)) {
                        _toggleStepComplete();
                      }
                      _nextStep();
                    },
                    icon: const Icon(Icons.check_circle, size: 18),
                    label: const Text('Подтвердить', style: TextStyle(fontSize: 13)),
                    style: FilledButton.styleFrom(
                      backgroundColor: Colors.green,
                      padding: const EdgeInsets.symmetric(vertical: 12),
                      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                    ),
                  ),
                ),
              ],
            ),

            const SizedBox(height: 12),

            // Стрелки навигации
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                // Кнопка "Назад"
                IconButton.outlined(
                  onPressed: _currentStep > 0 ? _previousStep : null,
                  icon: const Icon(Icons.arrow_back),
                  iconSize: 24,
                  style: IconButton.styleFrom(
                    padding: const EdgeInsets.all(12),
                    shape: const CircleBorder(),
                  ),
                ),

                // Индикатор шагов (точки)
                Row(
                  mainAxisSize: MainAxisSize.min,
                  children: List.generate(
                    widget.steps.length > 5 ? 5 : widget.steps.length,
                    (index) {
                      final displayIndex = widget.steps.length > 5
                          ? (_currentStep < 2
                              ? index
                              : _currentStep > widget.steps.length - 3
                                  ? widget.steps.length - 5 + index
                                  : _currentStep - 2 + index)
                          : index;

                      return Container(
                        margin: const EdgeInsets.symmetric(horizontal: 3),
                        width: displayIndex == _currentStep ? 10 : 6,
                        height: displayIndex == _currentStep ? 10 : 6,
                        decoration: BoxDecoration(
                          color: displayIndex == _currentStep ? Colors.teal : Colors.grey[300],
                          shape: BoxShape.circle,
                        ),
                      );
                    },
                  ),
                ),

                // Кнопка "Вперёд" или "Завершить"
                if (isLastStep)
                  ElevatedButton.icon(
                    onPressed: widget.onComplete,
                    icon: const Icon(Icons.check, size: 18),
                    label: const Text('Завершить', style: TextStyle(fontSize: 13)),
                    style: ElevatedButton.styleFrom(
                      backgroundColor: Colors.green,
                      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
                      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
                    ),
                  )
                else
                  IconButton.outlined(
                    onPressed: _nextStep,
                    icon: const Icon(Icons.arrow_forward),
                    iconSize: 24,
                    style: IconButton.styleFrom(
                      padding: const EdgeInsets.all(12),
                      shape: const CircleBorder(),
                    ),
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
