import 'package:dio/dio.dart';
import 'package:salt_on_kitchen/core/models/product_model.dart';
import 'package:salt_on_kitchen/core/services/api_service.dart';

String zoneLabel(StorageZone zone) {
  switch (zone) {
    case StorageZone.fridge:
      return 'Холодильник';
    case StorageZone.upperCabinet:
      return 'Верхний шкаф';
    case StorageZone.lowerCabinet:
      return 'Нижний шкаф';
    case StorageZone.table:
      return 'Стол';
    case StorageZone.unassigned:
      return 'Не назначено';
  }
}

// ADDED: Helper function to extract readable error messages
String getErrorMessage(dynamic e) {
  if (e is NetworkError) {
    return e.message;
  } else if (e is ValidationError) {
    return e.message;
  } else if (e is DioException) {
    final detail = e.response?.data?['detail'];
    return detail ?? e.message ?? 'Ошибка сети';
  } else if (e is Exception) {
    return e.toString().replaceAll('Exception: ', '');
  } else {
    return e.toString();
  }
}