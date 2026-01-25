import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:salt_on_kitchen/core/models/product_model.dart';
import 'package:salt_on_kitchen/core/providers/dio_provider.dart';

/// Provider для управления инвентарем с проверкой дубликатов
/// ТЗ: Не дублировать продукты - если продукт уже есть, предлагать добавить к существующему
final inventoryProvider = StateNotifierProvider<InventoryNotifier, AsyncValue<Map<String, List<Product>>>>((ref) {
  final apiService = ref.read(apiServiceProvider);
  return InventoryNotifier(apiService);
});

class InventoryNotifier extends StateNotifier<AsyncValue<Map<String, List<Product>>>> {
  final dynamic apiService;

  InventoryNotifier(this.apiService) : super(const AsyncValue.loading()) {
    fetchInventory();
  }

  /// Загрузить инвентарь с сервера
  Future<void> fetchInventory() async {
    state = const AsyncValue.loading();
    try {
      final inventory = await apiService.fetchInventory();
      state = AsyncValue.data(inventory);
    } catch (e, stack) {
      state = AsyncValue.error(e, stack);
    }
  }

  /// Проверить, существует ли продукт с таким же названием
  /// Возвращает существующий продукт или null
  Future<Product?> checkForDuplicate(String productName) async {
    try {
      final existing = await apiService.fetchProductByName(productName);
      return existing;
    } catch (e) {
      // Продукт не найден
      return null;
    }
  }

  /// Добавить продукт с проверкой дубликатов
  /// Если существует - возвращает (existing product, true)
  /// Если не существует - добавляет и возвращает (new product, false)
  Future<(Product?, bool)> addProductWithDuplicateCheck(Product newProduct) async {
    // Проверяем наличие дубликата
    final existingProduct = await checkForDuplicate(newProduct.name);

    if (existingProduct != null) {
      // Возвращаем существующий продукт для подтверждения у пользователя
      return (existingProduct, true);
    }

    // Дубликата нет - добавляем новый продукт
    try {
      await apiService.addProduct(newProduct);
      await fetchInventory(); // Обновляем список
      return (newProduct, false);
    } catch (e) {
      rethrow;
    }
  }

  /// Добавить к существующему продукту (после подтверждения пользователя)
  Future<void> addToExisting(Product existingProduct, double additionalQuantity) async {
    try {
      final updated = existingProduct.copyWith(
        quantity: existingProduct.quantity + additionalQuantity,
      );
      await apiService.updateProduct(updated);
      await fetchInventory(); // Обновляем список
    } catch (e) {
      rethrow;
    }
  }

  /// Принудительно добавить новый продукт (если пользователь отклонил слияние)
  Future<void> forceAddProduct(Product product) async {
    try {
      await apiService.addProduct(product);
      await fetchInventory(); // Обновляем список
    } catch (e) {
      rethrow;
    }
  }

  /// Обновить продукт
  Future<void> updateProduct(Product product) async {
    try {
      await apiService.updateProduct(product);
      await fetchInventory(); // Обновляем список
    } catch (e) {
      rethrow;
    }
  }

  /// Удалить продукт
  Future<void> deleteProduct(String productId) async {
    try {
      await apiService.deleteProduct(productId);
      await fetchInventory(); // Обновляем список
    } catch (e) {
      rethrow;
    }
  }

  /// Получить все продукты как плоский список (для поиска)
  List<Product> getAllProducts() {
    return state.when(
      data: (inventory) {
        final allProducts = <Product>[];
        for (final products in inventory.values) {
          allProducts.addAll(products);
        }
        return allProducts;
      },
      loading: () => [],
      error: (_, __) => [],
    );
  }

  /// Поиск продуктов по названию
  List<Product> searchProducts(String query) {
    final allProducts = getAllProducts();
    if (query.isEmpty) return allProducts;

    final lowerQuery = query.toLowerCase();
    return allProducts.where((product) {
      return product.name.toLowerCase().contains(lowerQuery);
    }).toList();
  }
}
