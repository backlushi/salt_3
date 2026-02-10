import 'package:flutter/foundation.dart';
import 'package:salt_on_kitchen/core/providers/token_service_provider.dart';

/// ChangeNotifier for GoRouter to listen to auth state changes
///
/// IMPORTANT: TokenService must be initialized BEFORE creating this notifier.
/// This is done in main.dart before runApp().
class AuthStateNotifier extends ChangeNotifier {
  final TokenService _tokenService;

  // Synchronous check - TokenService is already initialized in main()
  bool get isAuthenticated => _tokenService.hasToken;

  AuthStateNotifier(this._tokenService) {
    // No async init here - TokenService is pre-initialized in main.dart
    debugPrint('[AuthStateNotifier] Created, isAuthenticated: $isAuthenticated');
  }

  /// Called after successful login to update router
  void login() {
    debugPrint('[AuthStateNotifier] login() called');
    notifyListeners();
  }

  /// Called to logout user - clears tokens and redirects to login
  Future<void> logout() async {
    debugPrint('[AuthStateNotifier] logout() called');
    await _tokenService.clearTokens();
    notifyListeners();
  }

  /// Refresh auth state (e.g., after token refresh)
  void refresh() {
    debugPrint('[AuthStateNotifier] refresh() called, isAuthenticated: $isAuthenticated');
    notifyListeners();
  }
}
