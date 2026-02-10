import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_dotenv/flutter_dotenv.dart';
import 'package:salt_on_kitchen/core/services/auth_interceptor.dart';
import 'package:salt_on_kitchen/core/services/api_service.dart';
import 'package:salt_on_kitchen/core/providers/token_service_provider.dart';

final dioProvider = Provider<Dio>((ref) {
  // Production: 185.73.126.238, Dev emulator: 10.0.2.2:8000
  final baseUrl = dotenv.env['API_BASE_URL'] ?? 'http://185.73.126.238';
  final dio = Dio(BaseOptions(
    baseUrl: baseUrl,
    connectTimeout: const Duration(seconds: 30),
    receiveTimeout: const Duration(seconds: 30),
  ));
  final tokenService = ref.watch(tokenServiceProvider);
  dio.interceptors.add(AuthInterceptor(tokenService, ref));
  return dio;
});

final apiServiceProvider = Provider<ApiService>((ref) {
  final dio = ref.read(dioProvider);
  return ApiService(dio, ref);
});