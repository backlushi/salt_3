import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:salt_on_kitchen/core/services/auth_state_notifier.dart';
import 'package:salt_on_kitchen/core/providers/token_service_provider.dart' as provider;

final authStateNotifierProvider = Provider<AuthStateNotifier>((ref) {
  final tokenService = ref.read(provider.tokenServiceProvider);
  return AuthStateNotifier(tokenService);
});
