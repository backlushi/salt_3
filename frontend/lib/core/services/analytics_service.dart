import 'package:firebase_analytics/firebase_analytics.dart';
import 'package:firebase_core/firebase_core.dart';
import 'package:flutter/foundation.dart';

/// Сервис для работы с Firebase Analytics
/// Синхронная инициализация - Firebase должен быть инициализирован ДО создания сервиса
class AnalyticsService {
  FirebaseAnalytics? _analytics;
  FirebaseAnalyticsObserver? _observer;

  AnalyticsService() {
    _initSync();
  }

  /// Синхронная инициализация (Firebase уже должен быть готов)
  void _initSync() {
    try {
      if (Firebase.apps.isNotEmpty) {
        _analytics = FirebaseAnalytics.instance;
        _observer = FirebaseAnalyticsObserver(analytics: _analytics!);
        debugPrint('[Analytics] Initialized successfully');
      } else {
        debugPrint('[Analytics] Firebase not ready - analytics disabled');
      }
    } catch (e) {
      debugPrint('[Analytics] Init error: $e');
    }
  }

  /// Получить наблюдатель для GoRouter
  FirebaseAnalyticsObserver? getAnalyticsObserver() => _observer;

  /// Проверка готовности
  bool get isReady => _analytics != null;

  // =============================================================================
  // БАЗОВЫЕ МЕТОДЫ
  // =============================================================================

  /// Логировать произвольное событие
  Future<void> logEvent(String name, [Map<String, Object>? parameters]) async {
    if (!isReady) {
      debugPrint('[Analytics] Not ready, skipping: $name');
      return;
    }
    try {
      await _analytics!.logEvent(name: name, parameters: parameters);
      debugPrint('[Analytics] Event: $name');
    } catch (e) {
      debugPrint('[Analytics] logEvent error: $e');
    }
  }

  /// Установить ID пользователя
  Future<void> setUserId(String? userId) async {
    if (!isReady) return;
    try {
      await _analytics!.setUserId(id: userId);
      debugPrint('[Analytics] User ID: $userId');
    } catch (e) {
      debugPrint('[Analytics] setUserId error: $e');
    }
  }

  /// Установить свойство пользователя
  Future<void> setUserProperty(String name, String? value) async {
    if (!isReady) return;
    try {
      await _analytics!.setUserProperty(name: name, value: value);
      debugPrint('[Analytics] Property: $name = $value');
    } catch (e) {
      debugPrint('[Analytics] setUserProperty error: $e');
    }
  }

  // =============================================================================
  // СОБЫТИЯ АУТЕНТИФИКАЦИИ
  // =============================================================================

  /// Регистрация пользователя
  Future<void> logRegistration([String method = 'email']) async {
    await logEvent('sign_up', {'method': method});
  }

  /// Вход пользователя (используем стандартный метод Firebase)
  Future<void> logLogin([String method = 'email']) async {
    if (!isReady) return;
    try {
      await _analytics!.logLogin(loginMethod: method);
      debugPrint('[Analytics] Login: $method');
    } catch (e) {
      debugPrint('[Analytics] logLogin error: $e');
    }
  }

  /// Выход пользователя
  Future<void> logLogout() async {
    await logEvent('logout');
    await setUserId(null);
  }

  // =============================================================================
  // СОБЫТИЯ РЕЦЕПТОВ
  // =============================================================================

  /// Просмотр рецепта
  Future<void> logRecipeOpened(String recipeId, String title) async {
    await logEvent('recipe_opened', {
      'recipe_id': recipeId,
      'recipe_title': title.length > 100 ? title.substring(0, 100) : title,
    });
  }

  /// Добавление в избранное
  Future<void> logFavoriteAdded(String recipeId, [String? title]) async {
    await logEvent('favorite_added', {
      'recipe_id': recipeId,
      if (title != null) 'recipe_title': title.length > 100 ? title.substring(0, 100) : title,
    });
  }

  /// Удаление из избранного
  Future<void> logFavoriteRemoved(String recipeId) async {
    await logEvent('favorite_removed', {'recipe_id': recipeId});
  }

  /// Заказ продуктов (нажали "Заказать")
  Future<void> logOrderPlaced(String recipeId, [int? itemsCount]) async {
    await logEvent('order_placed', {
      'recipe_id': recipeId,
      if (itemsCount != null) 'items_count': itemsCount,
    });
  }

  /// Начало готовки
  Future<void> logCookingStarted(String recipeId, [String? title]) async {
    await logEvent('cooking_started', {
      'recipe_id': recipeId,
      if (title != null) 'recipe_title': title.length > 100 ? title.substring(0, 100) : title,
    });
  }

  /// Завершение готовки
  Future<void> logCookingCompleted(String recipeId, {bool success = true}) async {
    await logEvent('cooking_completed', {
      'recipe_id': recipeId,
      'success': success,
    });
  }

  /// Отмена готовки
  Future<void> logCookingCancelled(String recipeId) async {
    await logEvent('cooking_cancelled', {'recipe_id': recipeId});
  }

  /// Поиск рецептов
  Future<void> logSearchRecipes(String query) async {
    if (!isReady) return;
    try {
      await _analytics!.logSearch(searchTerm: query);
      debugPrint('[Analytics] Search: $query');
    } catch (e) {
      debugPrint('[Analytics] logSearch error: $e');
    }
  }

  // =============================================================================
  // СОБЫТИЯ ИНВЕНТАРЯ
  // =============================================================================

  /// Добавление продукта
  Future<void> logProductAdded(String productName, String method) async {
    await logEvent('product_added', {
      'product_name': productName.length > 100 ? productName.substring(0, 100) : productName,
      'method': method,
    });
  }

  /// Сканирование чека
  Future<void> logReceiptScanned(int productsCount) async {
    await logEvent('receipt_scanned', {'products_count': productsCount});
  }

  /// Голосовой ввод
  Future<void> logVoiceInput(String productName) async {
    await logEvent('voice_input', {
      'product_name': productName.length > 100 ? productName.substring(0, 100) : productName,
    });
  }

  // =============================================================================
  // СОБЫТИЯ АНКЕТЫ
  // =============================================================================

  /// Завершение анкеты
  Future<void> logQuestionnaireCompleted({
    int? age,
    String? favoriteStore,
    String? deliveryMethod,
  }) async {
    await logEvent('questionnaire_completed', {
      if (age != null) 'age': age,
      if (favoriteStore != null) 'favorite_store': favoriteStore,
      if (deliveryMethod != null) 'delivery_method': deliveryMethod,
    });

    // Устанавливаем свойства пользователя
    if (favoriteStore != null) {
      await setUserProperty('favorite_store', favoriteStore);
    }
  }

  // =============================================================================
  // СОБЫТИЯ НАВИГАЦИИ
  // =============================================================================

  /// Просмотр экрана
  Future<void> logScreenView(String screenName, [String? screenClass]) async {
    if (!isReady) return;
    try {
      await _analytics!.logScreenView(
        screenName: screenName,
        screenClass: screenClass,
      );
    } catch (e) {
      debugPrint('[Analytics] logScreenView error: $e');
    }
  }

  // =============================================================================
  // LEGACY МЕТОДЫ (для совместимости)
  // =============================================================================

  Future<void> logSignUp(String method) async => logRegistration(method);
  Future<void> logViewRecipe(String recipeId, String recipeName) async =>
      logRecipeOpened(recipeId, recipeName);
  Future<void> logStartCooking(String recipeId, String recipeName) async =>
      logCookingStarted(recipeId, recipeName);
  Future<void> logCompleteCooking(String recipeId, String recipeName) async =>
      logCookingCompleted(recipeId);
  Future<void> logUndoCooking(String recipeId) async =>
      logCookingCancelled(recipeId);
  Future<void> logAddToFavorites(String recipeId, String recipeName) async =>
      logFavoriteAdded(recipeId, recipeName);
  Future<void> logRemoveFromFavorites(String recipeId) async =>
      logFavoriteRemoved(recipeId);
  Future<void> logAddProduct(String productName, String method) async =>
      logProductAdded(productName, method);
  Future<void> logScanReceipt(int productsCount) async =>
      logReceiptScanned(productsCount);
  Future<void> logCustomEvent(String eventName, Map<String, Object>? parameters) async =>
      logEvent(eventName, parameters);

  // Stub methods for compatibility
  Future<void> logUpdateProduct(String productId, String productName) async =>
      logEvent('product_updated', {'product_id': productId, 'product_name': productName});
  Future<void> logDeleteProduct(String productId, String productName) async =>
      logEvent('product_deleted', {'product_id': productId, 'product_name': productName});
  Future<void> logMergeDuplicateProduct(String productName) async =>
      logEvent('product_merged', {'product_name': productName});
  Future<void> logCreateSeparateProduct(String productName) async =>
      logEvent('product_created_separate', {'product_name': productName});
  Future<void> logStartQuestionnaire() async =>
      logEvent('questionnaire_started');
  Future<void> logSkipQuestionnaire(String step) async =>
      logEvent('questionnaire_skipped', {'step': step});
  Future<void> logToggleAppMode(String mode) async =>
      logEvent('app_mode_changed', {'mode': mode});
  Future<void> logChangeTheme(String theme) async =>
      logEvent('theme_changed', {'theme': theme});
  Future<void> logCompleteQuestionnaire({int? age, String? favoriteStore, String? deliveryMethod}) async =>
      logQuestionnaireCompleted(age: age, favoriteStore: favoriteStore, deliveryMethod: deliveryMethod);
}
