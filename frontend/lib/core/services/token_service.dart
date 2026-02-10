import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

class TokenService {
  // FIXED: In-memory cache to prevent logout on app resume
  String? _cachedToken;
  String? _cachedRefreshToken;
  String? _cachedUserEmail;
  bool _initialized = false;

  /// Initialize tokens from SharedPreferences (call at app start)
  Future<void> initialize() async {
    if (_initialized) return;
    final prefs = await SharedPreferences.getInstance();
    _cachedToken = prefs.getString('access_token');
    _cachedRefreshToken = prefs.getString('refresh_token');
    _cachedUserEmail = prefs.getString('user_email');
    _initialized = true;
    print('[TokenService] Initialized, hasToken: ${_cachedToken != null}');
  }

  /// Synchronous check if user has token (for router redirect)
  bool get hasToken => _cachedToken != null;

  Future<String?> getToken() async {
    if (!_initialized) await initialize();
    return _cachedToken;
  }

  Future<void> setToken(String token) async {
    _cachedToken = token; // Update cache immediately
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('access_token', token);
  }

  Future<String?> getRefreshToken() async {
    if (!_initialized) await initialize();
    return _cachedRefreshToken;
  }

  Future<void> setRefreshToken(String token) async {
    _cachedRefreshToken = token; // Update cache immediately
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('refresh_token', token);
  }

  Future<void> clearToken() async {
    _cachedToken = null;
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove('access_token');
  }

  Future<String?> getUserEmail() async {
    if (!_initialized) await initialize();
    return _cachedUserEmail;
  }

  Future<void> setUserEmail(String email) async {
    _cachedUserEmail = email;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('user_email', email);
  }

  Future<void> clearTokens() async {
    _cachedToken = null;
    _cachedRefreshToken = null;
    _cachedUserEmail = null;
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove('access_token');
    await prefs.remove('refresh_token');
    await prefs.remove('user_email');
    print('[TokenService] Tokens cleared');
  }
}

final tokenServiceProvider = Provider<TokenService>((ref) => TokenService());