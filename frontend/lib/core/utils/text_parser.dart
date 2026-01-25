import 'package:salt_on_kitchen/core/models/product_model.dart';

/// Парсер для распознанного текста (голос/OCR) в продукты
/// Пример входа: "Добавь 500 грамм молока в холодильник"
/// Выход: Product(name: "молоко", quantity: 500, zone: "холодильник")
class TextParser {
  // FIXED: Custom corrections dictionary for common typos
  static const Map<String, String> corrections = {
    "молко": "молоко",
    "яйцоо": "яйцо",
    "мукка": "мука",
    "солл": "соль",
    "капута": "капуста",
    "карртофель": "картофель",
    "помидоры": "помидор",
    "огурци": "огурец",
    "маслло": "масло",
    "хлееб": "хлеб",
  };

  /// Парсит текст и возвращает Product или null если не удалось распознать
  static Product? parseProductFromText(String text) {
    if (text.isEmpty) return null;

    String lowerText = text.toLowerCase().trim();

    // FIXED: Apply corrections before parsing
    for (var entry in corrections.entries) {
      if (lowerText.contains(entry.key)) {
        lowerText = lowerText.replaceAll(entry.key, entry.value);
      }
    }

    // Регулярные выражения для извлечения данных
    final quantityPattern = RegExp(r'(\d+(?:\.\d+)?)\s*(?:г|грамм|граммов|кг|килограмм|мл|л|литр|литра|литров|штук|шт)?');
    final zonePattern = RegExp(r'(?:в|на)\s+(холодильник|шкаф|морозилка|кладовка|стол)', caseSensitive: false);

    // Извлечение количества
    double quantity = 0;
    String unit = 'г';

    final quantityMatch = quantityPattern.firstMatch(lowerText);
    if (quantityMatch != null) {
      quantity = double.tryParse(quantityMatch.group(1)!) ?? 0;
      final unitStr = quantityMatch.group(2)?.toLowerCase() ?? 'г';

      // Конвертация в граммы
      if (unitStr.contains('кг') || unitStr.contains('килограмм')) {
        quantity *= 1000;
      } else if (unitStr.contains('л') || unitStr.contains('литр')) {
        quantity *= 1000; // 1л = 1000мл = 1000г (для жидкостей)
      }
    }

    // Извлечение зоны
    String zoneStr = 'table';
    final zoneMatch = zonePattern.firstMatch(lowerText);
    if (zoneMatch != null) {
      zoneStr = zoneMatch.group(1)!.toLowerCase();
    }

    // Конвертация зоны в StorageZone enum
    StorageZone zone = Product.zoneFromString(zoneStr) ?? StorageZone.table;

    // Извлечение названия продукта (эвристика: все слова между "добавь"/"внеси" и количеством/зоной)
    String name = '';

    // Убираем триггерные слова
    String cleanedText = lowerText
        .replaceAll(RegExp(r'добав[ьи]?|внес[ьи]?|положи|клади'), '')
        .trim();

    // Убираем количество и зону
    if (quantityMatch != null) {
      cleanedText = cleanedText.replaceAll(quantityMatch.group(0)!, '').trim();
    }
    if (zoneMatch != null) {
      cleanedText = cleanedText.replaceAll(zoneMatch.group(0)!, '').trim();
    }

    // Убираем предлоги и артикли
    name = cleanedText
        .replaceAll(RegExp(r'\s+(в|на|из|к|у|о|по|с|за|для|от)\s+'), ' ')
        .trim();

    if (name.isEmpty) return null;

    // Создание Product
    return Product(
      id: DateTime.now().millisecondsSinceEpoch.toString(),
      name: _capitalize(name),
      quantity: quantity > 0 ? quantity : 100, // Дефолт 100г если не распознали
      unit: unit,
      zone: zone,
      expirationDate: null, // Заполняется позже
    );
  }

  /// Парсинг чека (OCR) - извлекает список продуктов
  /// Пример входа: "Молоко 3.2% 500мл x2 280р\nХлеб белый 1шт 60р\n..."
  // FIXED: Improved regex and corrections application
  static List<Product> parseReceiptText(String text) {
    if (text.isEmpty) return [];

    final products = <Product>[];
    final lines = text.split('\n');

    // FIXED: Improved regex with more units and case-insensitive
    final receiptPattern = RegExp(
      r'(\d+\.?\d*)\s*(г|кг|мл|л|шт\.?|пач\.?|пачк\.?|бан\.?|банк\.?|уп\.?|упак\.?|пак\.?|пакет|бут\.?|бутыл\.?|кор\.?|короб\.?|ящ\.?|ящик|банка|банки|пачка|пачки|упаковка|упаковки|пакет[аов]?|бутылк[аиов]+|коробк[аиов]+|ящик[аов]?)?\s*(.*?)(?:\s*x(\d+))?\s*(\d+\.?\d*)\s*(?:р|руб|рубл)',
      caseSensitive: false,
    );

    for (var line in lines) {
      String lowerLine = line.toLowerCase().trim();
      if (lowerLine.isEmpty || lowerLine.length < 3) continue;

      // Пропускаем строки с суммами/итогами
      if (lowerLine.contains('итого') ||
          lowerLine.contains('сумма') ||
          lowerLine.contains('скидка') ||
          lowerLine.contains('оплата')) {
        continue;
      }

      final match = receiptPattern.firstMatch(lowerLine);
      if (match != null) {
        final quantity = double.tryParse(match.group(1) ?? '1') ?? 1.0;
        final unit = match.group(2)?.trim() ?? 'шт';
        String name = match.group(3)?.trim() ?? '';
        final multiplier = int.tryParse(match.group(4) ?? '1') ?? 1;

        // FIXED: Apply corrections to name
        for (var entry in corrections.entries) {
          if (name.contains(entry.key)) {
            name = name.replaceAll(entry.key, entry.value);
          }
        }

        if (name.isNotEmpty) {
          products.add(Product(
            id: '${DateTime.now().millisecondsSinceEpoch}_${products.length}',
            name: _capitalize(name),
            quantity: _convertToGrams(quantity * multiplier, unit),
            unit: unit,
            zone: StorageZone.table,
            expirationDate: null,
          ));
        }
      } else {
        // Fallback: просто берём название из строки (упрощённо)
        final words = lowerLine.split(RegExp(r'\s+'));
        if (words.isNotEmpty && words[0].length > 2) {
          String name = words[0];

          // FIXED: Apply corrections to fallback name
          for (var entry in corrections.entries) {
            if (name.contains(entry.key)) {
              name = name.replaceAll(entry.key, entry.value);
            }
          }

          products.add(Product(
            id: '${DateTime.now().millisecondsSinceEpoch}_${products.length}',
            name: _capitalize(name),
            quantity: 100,
            unit: 'г',
            zone: StorageZone.table,
            expirationDate: null,
          ));
        }
      }
    }

    // TODO: Test accuracy on 10 real receipt images - if <80% → integrate Google Vision API
    return products;
  }

  // FIXED: Helper to convert units to grams
  static double _convertToGrams(double qty, String unit) {
    final lowerUnit = unit.toLowerCase();
    if (lowerUnit.contains('кг')) return qty * 1000;
    if (lowerUnit.contains('л')) return qty * 1000;
    if (lowerUnit.contains('мл')) return qty;
    return qty; // Default: assume grams or pieces
  }

  /// Капитализация первой буквы
  static String _capitalize(String text) {
    if (text.isEmpty) return text;
    return text[0].toUpperCase() + text.substring(1);
  }

  /// Валидация распознанного продукта (проверка на минимальную адекватность)
  static bool isValidProduct(Product? product) {
    if (product == null) return false;
    if (product.name.length < 2) return false; // Слишком короткое название
    if (product.quantity <= 0) return false; // Отрицательное или нулевое количество
    return true;
  }

  /// Форматирование для показа пользователю (confirmation UI)
  static String formatProductForConfirmation(Product product) {
    final quantityStr = product.quantity.toStringAsFixed(0);
    final zoneStr = product.zone != 'unassigned' ? ' в ${product.zone}' : '';
    return '${product.name} — $quantityStr${product.unit}$zoneStr';
  }
}

/// Примеры использования:
///
/// // Voice input:
/// final text = "Добавь 500 грамм молока в холодильник";
/// final product = TextParser.parseProductFromText(text);
/// if (TextParser.isValidProduct(product)) {
///   print(TextParser.formatProductForConfirmation(product!));
/// }
///
/// // OCR receipt:
/// final receiptText = "Молоко 3.2% 500мл x2 280р\nХлеб белый 1шт 60р";
/// final products = TextParser.parseReceiptText(receiptText);
/// for (var p in products) {
///   print(TextParser.formatProductForConfirmation(p));
/// }
