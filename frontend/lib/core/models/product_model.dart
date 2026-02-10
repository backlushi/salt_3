enum StorageZone { fridge, upperCabinet, lowerCabinet, table, unassigned }

class Product {
  final String id;
  final String name;
  final double quantity; // quantity_grams (для matching)
  final double? originalQuantity; // Оригинальное количество до конвертации
  final double? conversionFactor; // Грамм на единицу (для динамического display)
  final String unit;
  final StorageZone zone;
  final DateTime? expirationDate;
  final DateTime? createdAt; // Дата добавления продукта
  final bool isSpice;
  final bool isUsedInRecipes;
  final double probability; // Вероятность наличия (0-1)

  Product({
    required this.id,
    required this.name,
    required this.quantity,
    this.originalQuantity,
    this.conversionFactor,
    required this.unit,
    required this.zone,
    this.expirationDate,
    this.createdAt,
    this.isSpice = false,
    this.isUsedInRecipes = false,
    this.probability = 1.0,
  });

  /// Динамическое количество для отображения: quantity_grams / conversion_factor
  /// Всегда актуально даже после списания ингредиентов
  double get displayQuantity {
    if (conversionFactor != null && conversionFactor! > 0) {
      return quantity / conversionFactor!;
    }
    return originalQuantity ?? quantity;
  }

  /// Форматированная строка количества (e.g. "1 л", "500 г", "10 шт")
  String get displayQuantityString {
    final qty = displayQuantity;
    // Убираем .0 для целых чисел
    final qtyStr = qty == qty.roundToDouble() ? qty.toInt().toString() : qty.toStringAsFixed(1);
    return '$qtyStr $unit';
  }

  factory Product.fromJson(Map<String, dynamic> json) {
    if (json['id'] == null || json['name'] == null || json['quantity_grams'] == null) {
      throw FormatException('Missing required fields: id, name, or quantity_grams');
    }
    final zoneString = json['zone'] as String?;
    // zoneFromString теперь всегда возвращает зону (fallback на unassigned)
    final zone = zoneFromString(zoneString) ?? StorageZone.unassigned;
    DateTime? parsedDate;
    if (json['expiration_date'] != null) {
      try {
        parsedDate = DateTime.parse(json['expiration_date'] as String);
      } catch (e) {
        parsedDate = null;
      }
    }

    DateTime? parsedCreatedAt;
    if (json['created_at'] != null || json['last_updated'] != null) {
      try {
        final dateStr = json['created_at'] ?? json['last_updated'];
        parsedCreatedAt = DateTime.parse(dateStr as String);
      } catch (e) {
        parsedCreatedAt = null;
      }
    }

    return Product(
      id: json['id'] as String,
      name: json['name'] as String,
      quantity: (json['quantity_grams'] as num).toDouble(),
      originalQuantity: json['original_quantity'] != null ? (json['original_quantity'] as num).toDouble() : null,
      conversionFactor: json['conversion_factor'] != null ? (json['conversion_factor'] as num).toDouble() : null,
      unit: json['unit'] as String? ?? 'г',
      zone: zone,
      expirationDate: parsedDate,
      createdAt: parsedCreatedAt,
      isSpice: json['is_spice'] ?? false,
      isUsedInRecipes: json['is_used_in_recipes'] ?? false,
      probability: (json['probability'] as num?)?.toDouble() ?? 1.0,
    );
  }

  Map<String, dynamic> toJson() => {
        'id': id,
        'name': name,
        'quantity': quantity,
        'unit': unit,
        'zone': zoneLabel(zone),
        'expiration_date': expirationDate?.toIso8601String(),
        'created_at': createdAt?.toIso8601String(),
        'is_spice': isSpice,
        'probability': probability,
      };

  Map<String, dynamic> toBufferJson() => {
        'name': name,
        'quantity': quantity,
        'unit': unit,
        'zone': 'unknown',
        'is_spice': isSpice,
      };

  Product copyWith({
    String? id,
    String? name,
    double? quantity,
    double? originalQuantity,
    double? conversionFactor,
    String? unit,
    StorageZone? zone,
    DateTime? expirationDate,
    DateTime? createdAt,
    bool? isSpice,
    bool? isUsedInRecipes,
    double? probability,
  }) {
    return Product(
      id: id ?? this.id,
      name: name ?? this.name,
      quantity: quantity ?? this.quantity,
      originalQuantity: originalQuantity ?? this.originalQuantity,
      conversionFactor: conversionFactor ?? this.conversionFactor,
      unit: unit ?? this.unit,
      zone: zone ?? this.zone,
      expirationDate: expirationDate ?? this.expirationDate,
      createdAt: createdAt ?? this.createdAt,
      isSpice: isSpice ?? this.isSpice,
      isUsedInRecipes: isUsedInRecipes ?? this.isUsedInRecipes,
      probability: probability ?? this.probability,
    );
  }

  static StorageZone? zoneFromString(String? zone) {
    switch (zone?.toLowerCase()) {
      case 'холодильник':
      case 'fridge':
        return StorageZone.fridge;
      case 'верхний шкаф':
      case 'upper_cabinet':
      case 'uppercabinet':
        return StorageZone.upperCabinet;
      case 'нижний шкаф':
      case 'lower_cabinet':
      case 'lowercabinet':
        return StorageZone.lowerCabinet;
      case 'стол':
      case 'table':
        return StorageZone.table;
      case 'unassigned':
      case 'unknown':
      case '':
      case null:
        return StorageZone.unassigned;
      default:
        // Fallback на unassigned для любой неизвестной зоны
        return StorageZone.unassigned;
    }
  }

  static String zoneLabel(StorageZone zone) {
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
}
