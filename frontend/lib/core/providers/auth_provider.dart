import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:jwt_decoder/jwt_decoder.dart';
import 'package:salt_on_kitchen/core/services/api_service.dart';
import 'package:salt_on_kitchen/core/providers/dio_provider.dart';
import 'package:salt_on_kitchen/core/providers/token_service_provider.dart';
import 'package:salt_on_kitchen/core/providers/auth_state_notifier_provider.dart';
import 'package:salt_on_kitchen/core/providers/analytics_provider.dart';

class AuthState {
  final bool isAuthenticated;
  final String? error;

  AuthState({this.isAuthenticated = false, this.error});
}

class AuthNotifier extends StateNotifier<AuthState> {
  final ApiService apiService;
  final Ref ref;

  AuthNotifier(this.apiService, this.ref) : super(AuthState());

  Future<void> login(String email, String password) async {
    try {
      print('Attempting login with email: $email');

      // Используем новый JSON эндпоинт вместо FormData
      final response = await apiService.dio.post(
        '/auth/login/json',
        data: {
          'email': email,
          'password': password,
        },
      );

      print('Login response status: ${response.statusCode}');
      print('Login response data: ${response.data}');

      if (response.statusCode == 200) {
        final token = response.data['access_token'];
        final refreshToken = response.data['refresh_token']; // FIXED: Extract refresh_token
        print('Token received and saved: $token');
        print('Refresh token received: $refreshToken');

        final tokenService = ref.read(tokenServiceProvider);
        await tokenService.setToken(token);
        await tokenService.setUserEmail(email);

        // FIXED: Save refresh_token for auto-refresh
        if (refreshToken != null) {
          await tokenService.setRefreshToken(refreshToken);
        }

        // Notify router auth state changed
        ref.read(authStateNotifierProvider).login();

        // Analytics: log login event and set user ID
        final analytics = ref.read(analyticsServiceProvider);
        await analytics.logLogin('email');

        // Extract user_id from JWT token and set it
        try {
          final decodedToken = JwtDecoder.decode(token);
          final userId = decodedToken['sub'] ?? decodedToken['user_id'];
          if (userId != null) {
            await analytics.setUserId(userId.toString());
          }
        } catch (e) {
          print('Failed to decode JWT for analytics: $e');
        }

        state = AuthState(isAuthenticated: true);
      } else {
        state = AuthState(error: 'Ошибка входа: ${response.statusCode}');
      }
    } on DioException catch (e) {
      print('Login error: ${e.response?.statusCode} - ${e.response?.data}');
      state = AuthState(error: apiService.mapDioError(e).toString());
    } catch (e) {
      print('Unexpected error: $e');
      state = AuthState(error: 'Неизвестная ошибка: $e');
    }
  }

  Future<void> register(String email, String password) async {
    try {
      print('Attempting registration with email: $email');

      // POST to /auth/register
      final response = await apiService.dio.post(
        '/auth/register',
        data: {
          'email': email,
          'password': password,
        },
      );

      print('Register response status: ${response.statusCode}');
      print('Register response data: ${response.data}');

      if (response.statusCode == 200 || response.statusCode == 201) {
        // Registration successful - now login automatically
        // Some backends return tokens directly, others require separate login
        final token = response.data['access_token'];
        final refreshToken = response.data['refresh_token'];

        if (token != null) {
          // Backend returned tokens directly
          final tokenService = ref.read(tokenServiceProvider);
          await tokenService.setToken(token);
          await tokenService.setUserEmail(email);
          if (refreshToken != null) {
            await tokenService.setRefreshToken(refreshToken);
          }

          // Notify router auth state changed
          ref.read(authStateNotifierProvider).login();

          // Analytics: log registration event
          final analytics = ref.read(analyticsServiceProvider);
          await analytics.logSignUp('email');

          // Extract user_id from JWT token
          try {
            final decodedToken = JwtDecoder.decode(token);
            final userId = decodedToken['sub'] ?? decodedToken['user_id'];
            if (userId != null) {
              await analytics.setUserId(userId.toString());
            }
          } catch (e) {
            print('Failed to decode JWT for analytics: $e');
          }

          state = AuthState(isAuthenticated: true);
        } else {
          // Backend requires separate login after registration
          // Auto-login with same credentials
          await login(email, password);
        }
      } else {
        state = AuthState(error: 'Ошибка регистрации: ${response.statusCode}');
      }
    } on DioException catch (e) {
      print('Registration error: ${e.response?.statusCode} - ${e.response?.data}');

      // Extract error message from response
      String errorMessage = 'Ошибка регистрации';
      if (e.response?.data != null) {
        final data = e.response!.data;
        if (data is Map && data['detail'] != null) {
          errorMessage = data['detail'].toString();
        }
      }

      state = AuthState(error: errorMessage);
    } catch (e) {
      print('Unexpected registration error: $e');
      state = AuthState(error: 'Неизвестная ошибка: $e');
    }
  }

  Future<void> logout() async {
    // Analytics: log logout event
    final analytics = ref.read(analyticsServiceProvider);
    await analytics.logLogout();

    // FIXED: Clear both access and refresh tokens
    await ref.read(tokenServiceProvider).clearTokens();

    // Notify router auth state changed
    await ref.read(authStateNotifierProvider).logout();

    state = AuthState();
  }
}

final authProvider = StateNotifierProvider<AuthNotifier, AuthState>((ref) {
  final apiService = ref.read(apiServiceProvider);
  return AuthNotifier(apiService, ref);
});

/// Provider that checks if user has a valid token in storage
final authCheckProvider = FutureProvider<bool>((ref) async {
  final tokenService = ref.read(tokenServiceProvider);
  final token = await tokenService.getToken();
  return token != null;
});