import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:salt_on_kitchen/core/providers/token_service_provider.dart';

class AuthInterceptor extends Interceptor {
  final TokenService tokenService;
  final Ref ref;

  AuthInterceptor(this.tokenService, this.ref);

  @override
  Future<void> onRequest(RequestOptions options, RequestInterceptorHandler handler) async {
    // Список путей, где токен НЕ нужен
    final noAuthPaths = ['/auth/login', '/auth/login/json', '/auth/register', '/auth/refresh'];

    if (noAuthPaths.contains(options.path)) {
      print('No auth required for: ${options.uri}');
      return handler.next(options);
    }

    final token = await tokenService.getToken();
    if (token != null) {
      options.headers['Authorization'] = 'Bearer $token';
      print('Request with token: ${options.uri}');
    } else {
      print('No token for request: ${options.uri}');
    }
    return handler.next(options);
  }
}