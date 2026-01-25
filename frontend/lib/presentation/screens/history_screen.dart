import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:salt_on_kitchen/core/providers/dio_provider.dart';

// FIXED: Created HistoryScreen to display recipe history
final historyProvider = StateNotifierProvider<HistoryNotifier, HistoryState>((ref) {
  return HistoryNotifier(ref);
});

class HistoryState {
  final List<Map<String, dynamic>> history;
  final bool isLoading;
  final String? error;

  HistoryState({
    this.history = const [],
    this.isLoading = false,
    this.error,
  });

  HistoryState copyWith({
    List<Map<String, dynamic>>? history,
    bool? isLoading,
    String? error,
  }) {
    return HistoryState(
      history: history ?? this.history,
      isLoading: isLoading ?? this.isLoading,
      error: error ?? this.error,
    );
  }
}

class HistoryNotifier extends StateNotifier<HistoryState> {
  final Ref ref;

  HistoryNotifier(this.ref) : super(HistoryState()) {
    fetchHistory();
  }

  Future<void> fetchHistory() async {
    state = state.copyWith(isLoading: true);
    try {
      final apiService = ref.read(apiServiceProvider);
      final history = await apiService.fetchRecipeHistory();
      state = state.copyWith(history: history, isLoading: false, error: null);
    } catch (e) {
      state = state.copyWith(isLoading: false, error: 'Failed to load history: $e');
    }
  }
}

class HistoryScreen extends ConsumerWidget {
  const HistoryScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final historyState = ref.watch(historyProvider);

    return Scaffold(
      appBar: AppBar(title: const Text('История рецептов')),
      body: historyState.isLoading
          ? const Center(child: CircularProgressIndicator())
          : historyState.error != null
              ? Center(
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      const Icon(Icons.error_outline, size: 64, color: Colors.red),
                      const SizedBox(height: 16),
                      Text('Ошибка: ${historyState.error}'),
                      const SizedBox(height: 16),
                      ElevatedButton.icon(
                        onPressed: () => ref.read(historyProvider.notifier).fetchHistory(),
                        icon: const Icon(Icons.refresh),
                        label: const Text('Повторить'),
                      ),
                    ],
                  ),
                )
              : historyState.history.isEmpty
                  ? const Center(
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Icon(Icons.history, size: 64, color: Colors.grey),
                          SizedBox(height: 16),
                          Text('История пуста'),
                        ],
                      ),
                    )
                  : RefreshIndicator(
                      onRefresh: () => ref.read(historyProvider.notifier).fetchHistory(),
                      child: ListView.builder(
                        itemCount: historyState.history.length,
                        itemBuilder: (context, index) {
                          final entry = historyState.history[index];
                          final recipeId = entry['recipe_id'] as String?;
                          final title = entry['title'] as String? ?? entry['recipe_name'] as String? ?? 'Без названия';
                          final date = entry['date'] as String? ?? entry['consumed_at'] as String?;
                          final dateFormatted = date?.split('T').first ?? 'Дата неизвестна';

                          return ListTile(
                            leading: const Icon(Icons.restaurant),
                            title: Text(title),
                            subtitle: Text('Приготовлено: $dateFormatted'),
                            trailing: const Icon(Icons.arrow_forward_ios, size: 16),
                            onTap: recipeId != null
                                ? () => context.push('/recipe/$recipeId')
                                : null,
                          );
                        },
                      ),
                    ),
    );
  }
}
