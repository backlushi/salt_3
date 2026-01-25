import 'package:flutter/foundation.dart';
import 'package:salt_on_kitchen/core/providers/token_service_provider.dart';

/// ChangeNotifier for GoRouter to listen to auth state changes
class AuthStateNotifier extends ChangeNotifier {
  final TokenService _tokenService;
  bool _isAuthenticated = false;

  AuthStateNotifier(this._tokenService) {
    _checkAuthStatus();
  }

  bool get isAuthenticated => _isAuthenticated;

  Future<void> _checkAuthStatus() async {
    final token = await _tokenService.getToken();
    _isAuthenticated = token != null;
    notifyListeners();
  }

  Future<void> login() async {
    _isAuthenticated = true;
    notifyListeners();
  }

  Future<void> logout() async {
    await _tokenService.clearTokens();
    _isAuthenticated = false;
    notifyListeners();
  }

  /// Call this to manually refresh auth status
  Future<void> refresh() async {
    await _checkAuthStatus();
  }
}
