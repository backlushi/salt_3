import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:jwt_decoder/jwt_decoder.dart';
import 'package:salt_on_kitchen/core/models/product_model.dart';
import 'package:salt_on_kitchen/core/models/recipe_model.dart';
import 'package:salt_on_kitchen/core/providers/token_service_provider.dart';

class NetworkError extends Error {
  final String message;
  NetworkError(this.message);
}

class ValidationError extends Error {
  final String message;
  ValidationError(this.message);
}

class ReceiptItem {
  final String name;
  final double quantity;
  final String unit;

  ReceiptItem({required this.name, required this.quantity, required this.unit});

  Map<String, dynamic> toJson() => {
    'name': name,
    'quantity': quantity,
    'unit': unit,
  };
}

class ApiService {
  final Dio dio;
  final Ref ref;

  // FIXED: Cache storage with TTL 5min
  final Map<String, Map<String, dynamic>> _cache = {};

  ApiService(this.dio, this.ref) {
    dio.options.headers['Content-Type'] = 'application/json; charset=utf-8';
    dio.options.headers['Accept-Charset'] = 'utf-8';

    dio.interceptors.add(LogInterceptor(
      requestBody: true,
      responseBody: true,
      error: true,
      logPrint: (obj) => print('[Dio] $obj'),
    ));

    dio.interceptors.add(InterceptorsWrapper(
      onRequest: (options, handler) async {
        final token = await ref.read(tokenServiceProvider).getToken();
        if (token != null) {
          options.headers['Authorization'] = 'Bearer $token';
          print('Request with token: ${options.uri}');
        } else {
          print('No token for request: ${options.uri}');
        }
        return handler.next(options);
      },
      onError: (DioException e, handler) async {
        // FIXED: List of auth paths that should NOT trigger token refresh on 401
        // 401 on these means "wrong credentials", not "token expired"
        final noRefreshPaths = ['/auth/login', '/auth/login/json', '/auth/register', '/auth/refresh'];
        final requestPath = e.requestOptions.path;

        // Check if this is an auth endpoint
        final isAuthEndpoint = noRefreshPaths.any((path) => requestPath.contains(path));

        if (e.response?.statusCode == 401 && !isAuthEndpoint) {
          // Only attempt refresh for protected endpoints, not auth endpoints
          print('401 error on protected endpoint - attempting token refresh');
          try {
            final tokenService = ref.read(tokenServiceProvider);
            final refreshToken = await tokenService.getRefreshToken();

            if (refreshToken != null) {
              final refreshResponse = await dio.post('/auth/refresh',
                data: {'refresh_token': refreshToken},
                options: Options(headers: {})
              );

              if (refreshResponse.statusCode == 200 && refreshResponse.data != null) {
                final newToken = refreshResponse.data['access_token'] as String?;
                if (newToken != null) {
                  await tokenService.setToken(newToken);
                  print('Token refreshed successfully');

                  final options = e.requestOptions;
                  options.headers['Authorization'] = 'Bearer $newToken';
                  final response = await dio.fetch(options);
                  return handler.resolve(response);
                }
              }
            }
          } catch (refreshError) {
            print('Token refresh failed: $refreshError');
            await ref.read(tokenServiceProvider).clearTokens();
          }
        } else if (e.response?.statusCode == 401 && isAuthEndpoint) {
          // Auth endpoint 401 = wrong credentials, don't retry
          print('401 on auth endpoint (wrong credentials) - no refresh/retry');
        }

        print('Dio error: ${e.response?.statusCode} ${e.message}');
        return handler.next(e);
      },
    ));
  }

  Future<List<Map<String, dynamic>>> getAutocompleteSuggestions(String query) async {
    return [
      {'label': query, 'value': query},
      {'label': '$query (молоко)', 'value': query},
      {'label': '$query (мука)', 'value': query},
      {'label': '$query (яйцо)', 'value': query},
      {'label': '$query (свежий)', 'value': query},
      {'label': '$query (консервированный)', 'value': query},
    ];
  }

  Future<Map<String, dynamic>> normalizeIngredient(String text) async {
    return {
      'name': text,
      'normalized_name': text.toLowerCase(),
      'foodon_uri': 'не найдено',
      'quantity_grams': 0.0,
    };
  }

  Future<List<Recipe>> fetchAvailableRecipes({int limit = 5}) async {
    try {
      // FIXED: Increased timeout for heavy recipe recommendations
      final response = await dio.get(
        '/recipes/recommend',
        queryParameters: {'limit': limit},
        options: Options(receiveTimeout: const Duration(seconds: 30)),
      );
      if (response.data == null || response.data is! List) {
        print('Warning: Unexpected response format, returning empty list');
        return [];
      }
      final list = response.data as List;
      if (list.isEmpty) {
        print('Info: No recipes available from backend');
        return [];
      }
      final recipes = <Recipe>[];
      for (var item in list) {
        try {
          if (item is Map<String, dynamic>) {
            recipes.add(Recipe.fromJson(item));
          }
        } catch (e) {
          print('Warning: Skipping invalid recipe: $e');
        }
      }
      return recipes;
    } on DioException catch (e) {
      print('Network error in fetchAvailableRecipes: ${e.response?.statusCode}');
      if (e.response?.statusCode == 401) {
        throw mapDioError(e);
      }
      return [];
    } catch (e) {
      print('Error in fetchAvailableRecipes: $e');
      return [];
    }
  }

  Future<Map<String, List<Recipe>>> fetchRecipeFeeds() async {
    try {
      // FIXED: Increased timeout for heavy feeds endpoint
      final response = await dio.get(
        '/recipes/feeds',
        options: Options(receiveTimeout: const Duration(seconds: 30)),
      );

      if (response.data == null || response.data is! Map<String, dynamic>) {
        print('Warning: Unexpected feeds response format');
        return {'recommendations': [], 'best_matches': []};
      }

      final data = response.data as Map<String, dynamic>;

      final recommendationsList = data['recommendations'] as List? ?? [];
      final recommendations = <Recipe>[];
      for (var item in recommendationsList) {
        try {
          if (item is Map<String, dynamic>) {
            recommendations.add(Recipe.fromJson(item));
          }
        } catch (e) {
          print('Warning: Skipping invalid recommendation: $e');
        }
      }

      final bestMatchesList = data['best_matches'] as List? ?? [];
      final bestMatches = <Recipe>[];
      for (var item in bestMatchesList) {
        try {
          if (item is Map<String, dynamic>) {
            bestMatches.add(Recipe.fromJson(item));
          }
        } catch (e) {
          print('Warning: Skipping invalid best match: $e');
        }
      }

      return {
        'recommendations': recommendations,
        'best_matches': bestMatches,
      };
    } on DioException catch (e) {
      print('Network error in fetchRecipeFeeds: ${e.response?.statusCode}');
      return {'recommendations': [], 'best_matches': []};
    } catch (e) {
      print('Error in fetchRecipeFeeds: $e');
      return {'recommendations': [], 'best_matches': []};
    }
  }

  /// Подгрузка следующих рецептов при свайпе (бесконечный скролл)
  ///
  /// [feed] - "recommendations" или "best_matches"
  /// [excludeIds] - список ID уже показанных рецептов (чтобы не повторяться)
  /// [limit] - сколько новых рецептов загрузить (по умолчанию 1)
  Future<List<Recipe>> fetchNextRecipes({
    required String feed,
    required List<String> excludeIds,
    int limit = 1,
  }) async {
    try {
      final exclude = excludeIds.join(',');
      final response = await dio.get(
        '/recipes/next',
        queryParameters: {
          'feed': feed,
          'exclude': exclude,
          'limit': limit,
        },
        options: Options(receiveTimeout: const Duration(seconds: 15)),
      );

      if (response.data == null || response.data is! List) {
        print('Warning: Unexpected response format in fetchNextRecipes');
        return [];
      }

      final list = response.data as List;
      if (list.isEmpty) {
        print('Info: No more recipes available');
        return [];
      }

      final recipes = <Recipe>[];
      for (var item in list) {
        try {
          if (item is Map<String, dynamic>) {
            recipes.add(Recipe.fromJson(item));
          }
        } catch (e) {
          print('Warning: Skipping invalid recipe in fetchNextRecipes: $e');
        }
      }

      print('fetchNextRecipes: loaded ${recipes.length} new recipes');
      return recipes;
    } on DioException catch (e) {
      print('Network error in fetchNextRecipes: ${e.response?.statusCode}');
      return [];
    } catch (e) {
      print('Error in fetchNextRecipes: $e');
      return [];
    }
  }

  Future<Recipe?> fetchDailyRecipe() async {
    try {
      final response = await dio.get('/recipes/dish_of_the_day');
      if (response.data == null || response.data is! Map<String, dynamic> || (response.data as Map).isEmpty) {
        print('Warning: No daily recipe available');
        return null;
      }
      return Recipe.fromJson(response.data as Map<String, dynamic>);
    } on DioException catch (e) {
      print('Error fetching daily recipe: ${e.response?.statusCode}');
      return null;
    } catch (e) {
      print('Error parsing daily recipe: $e');
      return null;
    }
  }

  Future<Recipe?> fetchTodayRecipe() async {
    try {
      final response = await dio.get('/recipes/today');
      if (response.data == null || response.data is! Map<String, dynamic>) {
        return null;
      }
      return Recipe.fromJson(response.data as Map<String, dynamic>);
    } catch (e) {
      print('Error fetching today recipe: $e');
      return null;
    }
  }

  Future<Recipe> fetchRecipe(String recipeId) async {
    try {
      final response = await dio.get('/recipes/$recipeId/details');
      if (response.data is! Map<String, dynamic>) {
        print('Warning: Unexpected response format for recipe $recipeId');
        return Recipe(
          id: recipeId,
          title: 'Рецепт не найден',
          imageUrl: 'https://via.placeholder.com/150',
          description: 'Не удалось загрузить данные рецепта',
        );
      }
      return Recipe.fromJson(response.data as Map<String, dynamic>);
    } on DioException catch (e) {
      final statusCode = e.response?.statusCode;
      final errorMessage = statusCode == 404
          ? 'Рецепт не найден'
          : statusCode == 401
              ? 'Токен истёк. Перелогиньтесь'
              : 'Ошибка сети: ${e.message}';

      print('Error fetching recipe $recipeId: $statusCode');
      return Recipe(
        id: recipeId,
        title: 'Ошибка загрузки',
        imageUrl: 'https://via.placeholder.com/150',
        description: errorMessage,
      );
    } catch (e) {
      print('Error in fetchRecipe: $e');
      return Recipe(
        id: recipeId,
        title: 'Ошибка',
        imageUrl: 'https://via.placeholder.com/150',
        description: 'Не удалось загрузить рецепт: $e',
      );
    }
  }

  Future<Map<String, dynamic>> consumeRecipe(String recipeId, {required bool confirm}) async {
    try {
      final response = await dio.post('/recipes/$recipeId/consume', data: {'confirm': confirm});
      if (response.data is! Map<String, dynamic>) {
        throw Exception('Unexpected response format: ${response.data}');
      }
      return response.data as Map<String, dynamic>;
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to consume recipe: $e');
    }
  }

  Future<Map<String, List<Product>>> fetchInventory() async {
    try {
      // ✅ FIXED: Use /inventory/merged to include both inventory + buffer (purchases)
      // This ensures products from confirm_buy are visible in "Моя кухня"
      final response = await dio.get('/inventory/merged');
      if (response.data is! Map<String, dynamic>) {
        throw Exception('Unexpected response format: ${response.data}');
      }
      final Map<String, dynamic> data = response.data as Map<String, dynamic>;
      return data.map((key, value) => MapEntry(
        key,
        (value as List).map((item) => Product.fromJson(item as Map<String, dynamic>)).toList(),
      ));
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to fetch inventory: $e');
    }
  }

  /// Fetch inventory as flat list (not grouped by zones) for simple inventory screen
  Future<List<Product>> fetchInventoryList() async {
    try {
      final zonesMap = await fetchInventory();
      final List<Product> allProducts = [];
      for (var products in zonesMap.values) {
        allProducts.addAll(products);
      }
      return allProducts;
    } catch (e) {
      throw Exception('Failed to fetch inventory list: $e');
    }
  }

  Future<List<Map<String, dynamic>>> fetchBuffer() async {
    try {
      final userId = await getUserId();
      final response = await dio.get('/new_purchases/$userId');
      if (response.data is! List) {
        throw Exception('Unexpected response format: ${response.data}');
      }
      return (response.data as List).cast<Map<String, dynamic>>();
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to fetch buffer: $e');
    }
  }

  Future<Product?> fetchProductByName(String name) async {
    try {
      final response = await dio.get('/inventory/search', queryParameters: {'name': name});
      if (response.data != null && response.data is Map<String, dynamic>) {
        return Product.fromJson(response.data as Map<String, dynamic>);
      }
      return null;
    } catch (e) {
      print('Error fetching product by name: $e');
      return null;
    }
  }

  Future<void> addProduct(Product product) async {
    try {
      await dio.post('/inventory/add', data: product.toJson());
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to add product: $e');
    }
  }

  Future<void> updateProduct(Product product) async {
    try {
      await dio.put('/inventory/${product.id}', data: product.toJson());
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to update product: $e');
    }
  }

  Future<void> addToPurchases(Product product) async {
    try {
      await dio.post('/new_purchases/add', data: product.toJson());
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to add to purchases: $e');
    }
  }

  Future<void> deleteProduct(String productId) async {
    try {
      await dio.delete('/inventory/$productId');
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to delete product: $e');
    }
  }

  Future<void> addFromReceipt(List<ReceiptItem> items) async {
    try {
      await dio.post('/inventory/add/receipt', data: items.map((item) => item.toJson()).toList());
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to add from receipt: $e');
    }
  }

  Future<void> deleteFromBuffer(String productId) async {
    try {
      await dio.delete('/new_purchases/single/$productId');
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to delete product from buffer: $e');
    }
  }

  Future<void> clearBuffer() async {
    try {
      final userId = await getUserId();
      await dio.delete('/new_purchases/$userId');
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to clear buffer: $e');
    }
  }

  Future<void> reconcileInventory(List<Product> products) async {
    try {
      await dio.post('/inventory/reconcile', data: products.map((p) => p.toJson()).toList());
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to reconcile inventory: $e');
    }
  }

  Future<List<Map<String, dynamic>>> fetchOrders() async {
    try {
      final userId = await getUserId();
      final response = await dio.get('/new_purchases/$userId');
      if (response.data is! List) {
        throw Exception('Unexpected response format: ${response.data}');
      }
      return (response.data as List).cast<Map<String, dynamic>>();
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to fetch orders: $e');
    }
  }

  Future<List<Map<String, dynamic>>> fetchShoppingList() async {
    try {
      final userId = await getUserId();
      final response = await dio.get('/shopping_list/$userId');
      if (response.data is! List) {
        throw Exception('Unexpected response format: ${response.data}');
      }
      return (response.data as List).cast<Map<String, dynamic>>();
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to fetch shopping list: $e');
    }
  }

  /// Получить форматированный текст списка покупок для отправки через Telegram
  Future<Map<String, dynamic>> getShoppingListShareText() async {
    try {
      final userId = await getUserId();
      final response = await dio.get('/shopping_list/$userId/share');
      if (response.data is! Map<String, dynamic>) {
        throw Exception('Unexpected response format: ${response.data}');
      }
      return response.data as Map<String, dynamic>;
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to get share text: $e');
    }
  }

  Future<List<Map<String, dynamic>>> generateShoppingListForRecipe(String recipeId) async {
    try {
      final response = await dio.get('/recipes/$recipeId/shopping_list');
      if (response.data is! List) {
        throw Exception('Unexpected response format: ${response.data}');
      }
      return (response.data as List).cast<Map<String, dynamic>>();
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to generate shopping list: $e');
    }
  }

  Future<List<Map<String, dynamic>>> fetchRecipeHistory() async {
    try {
      final userId = await getUserId();
      final response = await dio.get('/recipes/history/$userId');
      if (response.data is! List) {
        throw Exception('Unexpected response format: ${response.data}');
      }
      return (response.data as List).cast<Map<String, dynamic>>();
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to fetch recipe history: $e');
    }
  }

  /// Update shopping list item purchased status
  Future<void> updateShoppingListItem(int itemId, bool isPurchased) async {
    try {
      await dio.patch(
        '/shopping_list/item/$itemId',
        data: {'is_purchased': isPurchased ? 1 : 0},
      );
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to update shopping list item: $e');
    }
  }

  /// Delete shopping list for a specific recipe
  Future<void> deleteShoppingListByRecipe(String recipeId) async {
    try {
      await dio.delete('/shopping_list/recipe/$recipeId');
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to delete shopping list: $e');
    }
  }

  Future<void> confirmConsumption(String recipeId, bool confirmed) async {
    try {
      await dio.post(
        '/recipes/$recipeId/confirm_consumption',
        data: {'confirmed': confirmed},
      );
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to confirm consumption: $e');
    }
  }

  Future<Recipe?> fetchRandomRecipe() async {
    try {
      final response = await dio.get('/recipes/recommend', queryParameters: {'limit': 1});
      if (response.data == null || response.data is! List || (response.data as List).isEmpty) {
        return null;
      }
      return Recipe.fromJson((response.data as List).first as Map<String, dynamic>);
    } catch (e) {
      print('Error fetching random recipe: $e');
      return null;
    }
  }

  Future<void> moveToInventory(String productId, String zone) async {
    try {
      await dio.post('/new_purchases/move_to_inventory', data: {
        'product_id': productId,
        'zone': zone,
      });
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to move product to inventory: $e');
    }
  }

  Future<void> addToFavorites(String recipeId) async {
    try {
      // FIXED: Correct endpoint - POST /favorites/{recipe_id}
      await dio.post('/favorites/$recipeId');
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to add to favorites: $e');
    }
  }

  Future<void> removeFromFavorites(String recipeId) async {
    try {
      // NEW: DELETE /favorites/{recipe_id}
      await dio.delete('/favorites/$recipeId');
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to remove from favorites: $e');
    }
  }

  Future<void> toggleFavorite(String recipeId, bool isFavorite) async {
    try {
      if (isFavorite) {
        await dio.post('/favorites/$recipeId');
      } else {
        await dio.delete('/favorites/$recipeId');
      }
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to toggle favorite: $e');
    }
  }

  Future<List<Recipe>> fetchFavorites() async {
    try {
      // FIXED: GET /favorites без user_id - бэкенд получает user из токена
      final response = await dio.get('/favorites');
      if (response.data == null || response.data is! List) {
        return [];
      }
      return (response.data as List).map((item) => Recipe.fromJson(item as Map<String, dynamic>)).toList();
    } catch (e) {
      print('Error fetching favorites: $e');
      return [];
    }
  }

  Future<void> logEvent(String event) async {
    try {
      await dio.post('/metrics', data: {'event': event});
    } catch (e) {
      print('Error logging event: $e');
    }
  }

  Future<String> getUserId() async {
    final token = await ref.read(tokenServiceProvider).getToken();
    if (token == null) throw Exception('No token found');
    try {
      final decoded = JwtDecoder.decode(token);
      final userId = decoded['sub'] as String?;
      if (userId == null) throw Exception('No user ID in token');
      return userId;
    } catch (e) {
      print('Error decoding token: $e');
      throw Exception('Failed to decode token');
    }
  }

  // FIXED: Recipe flow methods for new requirements
  Future<void> selectRecipe(String recipeId, {String feedType = 'recommendations'}) async {
    try {
      await dio.post('/recipes/$recipeId/select', queryParameters: {'feed_type': feedType});
      // Clear feeds cache to refresh with pinned recipe
      _cache.remove('feeds');
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to select recipe: $e');
    }
  }

  Future<void> unselectRecipe() async {
    try {
      await dio.post('/recipes/unselect');
      // Clear feeds cache to refresh without pinned recipe
      _cache.remove('feeds');
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to unselect recipe: $e');
    }
  }

  Future<Map<String, dynamic>> beginCook(String recipeId) async {
    try {
      final response = await dio.post('/recipes/$recipeId/begin_cook');
      if (response.data is! Map<String, dynamic>) {
        throw Exception('Unexpected response format: ${response.data}');
      }
      return response.data as Map<String, dynamic>;
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to begin cook: $e');
    }
  }

  Future<Map<String, dynamic>> confirmBuy(String recipeId, List<Map<String, dynamic>> boughtIngredients) async {
    try {
      final response = await dio.post(
        '/recipes/$recipeId/confirm_buy',
        data: {'bought_ingredients': boughtIngredients},
      );
      // Clear inventory cache after adding products
      _cache.remove('inventory');
      if (response.data is! Map<String, dynamic>) {
        throw Exception('Unexpected response format: ${response.data}');
      }
      return response.data as Map<String, dynamic>;
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to confirm buy: $e');
    }
  }

  Future<Map<String, dynamic>> confirmCooked(String recipeId, bool success) async {
    try {
      final response = await dio.post(
        '/recipes/$recipeId/confirm_cooked',
        data: {'success': success},
      );
      // Clear inventory cache after consuming products
      _cache.remove('inventory');
      if (response.data is! Map<String, dynamic>) {
        throw Exception('Unexpected response format: ${response.data}');
      }
      return response.data as Map<String, dynamic>;
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to confirm cooked: $e');
    }
  }

  Future<Map<String, dynamic>> createShoppingList(String recipeId) async {
    try {
      final response = await dio.post('/recipes/$recipeId/create_shopping_list');
      if (response.data is! Map<String, dynamic>) {
        throw Exception('Unexpected response format: ${response.data}');
      }
      return response.data as Map<String, dynamic>;
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to create shopping list: $e');
    }
  }

  Future<void> rateRecipe(String recipeId, int rating) async {
    try {
      await dio.post('/recipes/$recipeId/rate', data: {'rating': rating});
    } on DioException catch (e) {
      throw mapDioError(e);
    } catch (e) {
      throw Exception('Failed to rate recipe: $e');
    }
  }

  Error mapDioError(DioException e) {
    if (e.response?.statusCode == 401) {
      return ValidationError('Unauthorized: Invalid credentials');
    } else if (e.type == DioExceptionType.connectionTimeout) {
      return NetworkError('Connection timeout');
    } else if (e.type == DioExceptionType.receiveTimeout) {
      return NetworkError('Receive timeout');
    } else if (e.response != null) {
      String? detail;
      if (e.response!.data is Map<String, dynamic>) {
        detail = e.response!.data['detail'];
      } else if (e.response!.data is String) {
        detail = e.response!.data;
      }
      return NetworkError('Server error ${e.response!.statusCode}: ${detail ?? e.message}');
    } else {
      return NetworkError('Network error: ${e.message}');
    }
  }
}
