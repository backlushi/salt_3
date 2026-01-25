import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Provider для управления состоянием анкеты
/// Сохраняет ответы в SharedPreferences и отправляет на бэкенд

class QuestionnaireState {
  final int? age;
  final String? favoriteStore;
  final String? deliveryMethod;
  final bool isCompleted;

  QuestionnaireState({
    this.age,
    this.favoriteStore,
    this.deliveryMethod,
    this.isCompleted = false,
  });

  QuestionnaireState copyWith({
    int? age,
    String? favoriteStore,
    String? deliveryMethod,
    bool? isCompleted,
  }) {
    return QuestionnaireState(
      age: age ?? this.age,
      favoriteStore: favoriteStore ?? this.favoriteStore,
      deliveryMethod: deliveryMethod ?? this.deliveryMethod,
      isCompleted: isCompleted ?? this.isCompleted,
    );
  }

  Map<String, dynamic> toJson() => {
        'age': age,
        'favorite_store': favoriteStore,
        'delivery_method': deliveryMethod,
        'is_completed': isCompleted,
      };

  factory QuestionnaireState.fromJson(Map<String, dynamic> json) {
    return QuestionnaireState(
      age: json['age'] as int?,
      favoriteStore: json['favorite_store'] as String?,
      deliveryMethod: json['delivery_method'] as String?,
      isCompleted: json['is_completed'] as bool? ?? false,
    );
  }
}

final questionnaireProvider =
    StateNotifierProvider<QuestionnaireNotifier, QuestionnaireState>((ref) {
  return QuestionnaireNotifier();
});

class QuestionnaireNotifier extends StateNotifier<QuestionnaireState> {
  QuestionnaireNotifier() : super(QuestionnaireState()) {
    _loadFromPrefs();
  }

  static const String _prefsKey = 'questionnaire_data';

  /// Загрузить сохранённые данные анкеты
  Future<void> _loadFromPrefs() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final jsonString = prefs.getString(_prefsKey);
      if (jsonString != null) {
        // В реальном приложении здесь был бы JSON.decode
        // Для простоты используем простое хранилище
        final age = prefs.getInt('questionnaire_age');
        final store = prefs.getString('questionnaire_store');
        final delivery = prefs.getString('questionnaire_delivery');
        final completed = prefs.getBool('questionnaire_completed') ?? false;

        state = QuestionnaireState(
          age: age,
          favoriteStore: store,
          deliveryMethod: delivery,
          isCompleted: completed,
        );
      }
    } catch (e) {
      // Игнорируем ошибки загрузки
    }
  }

  /// Сохранить данные анкеты
  Future<void> saveQuestionnaire({
    int? age,
    String? favoriteStore,
    String? deliveryMethod,
  }) async {
    state = QuestionnaireState(
      age: age,
      favoriteStore: favoriteStore,
      deliveryMethod: deliveryMethod,
      isCompleted: true,
    );

    // Сохраняем в SharedPreferences
    try {
      final prefs = await SharedPreferences.getInstance();
      if (age != null) await prefs.setInt('questionnaire_age', age);
      if (favoriteStore != null) {
        await prefs.setString('questionnaire_store', favoriteStore);
      }
      if (deliveryMethod != null) {
        await prefs.setString('questionnaire_delivery', deliveryMethod);
      }
      await prefs.setBool('questionnaire_completed', true);
    } catch (e) {
      // Игнорируем ошибки сохранения
    }

    // TODO: Отправить на бэкенд
    // await apiService.updateUserProfile({
    //   'age': age,
    //   'favorite_store': favoriteStore,
    //   'delivery_method': deliveryMethod,
    // });
  }

  /// Проверить, нужно ли показать анкету
  /// FIXED: Проверяем SharedPreferences напрямую, т.к. state может не успеть загрузиться
  Future<bool> shouldShowQuestionnaire() async {
    final prefs = await SharedPreferences.getInstance();

    // ГЛАВНАЯ ПРОВЕРКА: анкета уже заполнена?
    final completed = prefs.getBool('questionnaire_completed') ?? false;
    if (completed) {
      // Обновляем state если он рассинхронизирован
      if (!state.isCompleted) {
        state = state.copyWith(isCompleted: true);
      }
      return false;
    }

    // Проверяем cooldown (7 дней после dismiss)
    final dismissedDateStr = prefs.getString('questionnaire_dismissed_date');
    if (dismissedDateStr != null) {
      try {
        final dismissedDate = DateTime.parse(dismissedDateStr);
        final daysSinceDismiss = DateTime.now().difference(dismissedDate).inDays;
        if (daysSinceDismiss < 7) {
          return false; // Ещё не прошло 7 дней
        }
      } catch (e) {
        // Неверный формат даты - продолжаем показ
      }
    }

    return true;
  }

  // FIXED: Save dismiss date when user clicks "Later"
  Future<void> dismissQuestionnaire() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(
      'questionnaire_dismissed_date',
      DateTime.now().toIso8601String(),
    );
  }

  /// Сбросить состояние анкеты (для тестирования)
  Future<void> reset() async {
    state = QuestionnaireState(isCompleted: false);
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove('questionnaire_age');
    await prefs.remove('questionnaire_store');
    await prefs.remove('questionnaire_delivery');
    await prefs.setBool('questionnaire_completed', false);
  }
}
