import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:salt_on_kitchen/core/services/analytics_service.dart';

/// Provider для Analytics Service
/// Используется для отслеживания событий в приложении
final analyticsServiceProvider = Provider<AnalyticsService>((ref) {
  return AnalyticsService();
});
