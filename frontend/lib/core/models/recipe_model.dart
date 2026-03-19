enum StorageZone { fridge, upperCabinet, lowerCabinet, table }

class Recipe {
  final String id;
  final String title;
  final String imageUrl;
  final List<Map<String, dynamic>> availableIngredients;
  final List<Map<String, dynamic>> partialAvailableIngredients; // ADDED: partial ingredients
  final List<Map<String, dynamic>> missingIngredients;
  final String? description;
  final List<Map<String, dynamic>> instruction;
  final String? note;
  // IMPROVED: Added new fields from backend
  final String? difficulty;
  final String? cooktime;
  final List<String> tags;
  final bool? canCookPartial; // ADDED: can cook with partial ingredients
  final DateTime? consumedAt; // ADDED: last consumed timestamp for 24h "Done" badge

  // КБЖУ (на всё блюдо)
  final double? kbzhuCalories;
  final double? kbzhuProtein;
  final double? kbzhuFat;
  final double? kbzhuCarbs;
  final int? kbzhuServings;

  bool get canCook => missingIngredients.isEmpty;
  bool get hasKbzhu => kbzhuCalories != null;

  int get _servings => kbzhuServings ?? 4;
  double? get caloriesPerServing => kbzhuCalories != null ? kbzhuCalories! / _servings : null;
  double? get proteinPerServing  => kbzhuProtein  != null ? kbzhuProtein!  / _servings : null;
  double? get fatPerServing      => kbzhuFat      != null ? kbzhuFat!      / _servings : null;
  double? get carbsPerServing    => kbzhuCarbs    != null ? kbzhuCarbs!    / _servings : null;

  Recipe({
    required this.id,
    required this.title,
    required this.imageUrl,
    this.availableIngredients = const [],
    this.partialAvailableIngredients = const [], // ADDED
    this.missingIngredients = const [],
    this.description,
    this.instruction = const [],
    this.note,
    this.difficulty,
    this.cooktime,
    this.tags = const [],
    this.canCookPartial, // ADDED
    this.consumedAt, // ADDED
    this.kbzhuCalories,
    this.kbzhuProtein,
    this.kbzhuFat,
    this.kbzhuCarbs,
    this.kbzhuServings,
  });

  factory Recipe.fromJson(Map<String, dynamic> json) {
    // FIXED: Parse recipe from backend JSON format with robust defaults
    final id = json['id']?.toString() ?? DateTime.now().millisecondsSinceEpoch.toString();
    final title = json['title'] as String? ?? json['name'] as String? ?? 'Без названия';

    // FIXED: Extract image URL with multiple fallbacks (snake_case and camelCase)
    String imageUrl = 'https://via.placeholder.com/150';
    try {
      if (json['image_url'] != null && json['image_url'].toString().isNotEmpty) {
        // Backend returns image_url (snake_case)
        imageUrl = json['image_url'] as String;
      } else if (json['image'] != null) {
        imageUrl = json['image'] as String;
      } else if (json['imageUrl'] != null) {
        imageUrl = json['imageUrl'] as String;
      } else if (json['poster'] != null) {
        imageUrl = json['poster'] as String;
      } else if (json['steps'] != null && json['steps'] is List && (json['steps'] as List).isNotEmpty) {
        final firstStep = (json['steps'] as List).first;
        if (firstStep is Map && firstStep['image'] != null) {
          imageUrl = firstStep['image'] as String;
        }
      }
    } catch (e) {
      print('Warning: Could not extract imageUrl, using placeholder');
    }

    // FIXED: Map 'steps' to 'instruction' with safe parsing
    List<Map<String, dynamic>> instruction = [];
    try {
      instruction = (json['steps'] as List<dynamic>?)?.cast<Map<String, dynamic>>() ??
                   (json['instruction'] as List<dynamic>?)?.cast<Map<String, dynamic>>() ?? [];
    } catch (e) {
      print('Warning: Could not parse instruction steps: $e');
      instruction = [];
    }

    // FIXED: Safe parsing of ingredients with defaults
    List<Map<String, dynamic>> available = [];
    List<Map<String, dynamic>> partialAvailable = []; // ADDED
    List<Map<String, dynamic>> missing = [];
    try {
      available = (json['available'] as List<dynamic>?)?.cast<Map<String, dynamic>>() ?? [];
      partialAvailable = (json['partial_available'] as List<dynamic>?)?.cast<Map<String, dynamic>>() ?? []; // ADDED
      missing = (json['missing'] as List<dynamic>?)?.cast<Map<String, dynamic>>() ?? [];

      // FIXED: If no available/missing, check for generic "ingredients" field (from /details endpoint)
      if (available.isEmpty && missing.isEmpty && json['ingredients'] != null) {
        final ingredients = (json['ingredients'] as List<dynamic>?)?.cast<Map<String, dynamic>>() ?? [];
        // Treat all ingredients as available for details view
        available = ingredients;
      }
    } catch (e) {
      print('Warning: Could not parse ingredients: $e');
    }

    // IMPROVED: Parse new fields
    List<String> parsedTags = [];
    try {
      if (json['tags'] is List) {
        parsedTags = (json['tags'] as List<dynamic>).map((e) => e.toString()).toList();
      }
    } catch (e) {
      print('Warning: Could not parse tags: $e');
    }

    // ADDED: Parse consumedAt timestamp for 24h "Done" badge
    DateTime? parsedConsumedAt;
    if (json['consumedAt'] != null) {
      try {
        parsedConsumedAt = DateTime.parse(json['consumedAt'] as String);
      } catch (e) {
        print('Warning: Could not parse consumedAt: $e');
        parsedConsumedAt = null;
      }
    }

    return Recipe(
      id: id,
      title: title,
      imageUrl: imageUrl,
      availableIngredients: available,
      partialAvailableIngredients: partialAvailable, // ADDED
      missingIngredients: missing,
      description: json['description'] as String? ?? json['category'] as String? ?? 'Нет описания',
      instruction: instruction,
      note: json['note'] as String?,
      difficulty: json['difficulty'] as String?,
      cooktime: json['cooktime'] as String?,
      tags: parsedTags,
      canCookPartial: json['canCookPartial'] as bool?, // ADDED
      consumedAt: parsedConsumedAt, // ADDED
      kbzhuCalories: (json['kbzhu_calories'] as num?)?.toDouble(),
      kbzhuProtein:  (json['kbzhu_protein']  as num?)?.toDouble(),
      kbzhuFat:      (json['kbzhu_fat']      as num?)?.toDouble(),
      kbzhuCarbs:    (json['kbzhu_carbs']    as num?)?.toDouble(),
      kbzhuServings: (json['kbzhu_servings'] as num?)?.toInt(),
    );
  }

  Map<String, dynamic> toJson() => {
        'id': id,
        'name': title,
        'poster': imageUrl,
        'available': availableIngredients,
        'partial_available': partialAvailableIngredients, // ADDED
        'missing': missingIngredients,
        'description': description,
        'instruction': instruction,
        'note': note,
        'difficulty': difficulty,
        'cooktime': cooktime,
        'tags': tags,
        'canCookPartial': canCookPartial, // ADDED
        'consumedAt': consumedAt?.toIso8601String(), // ADDED
        'kbzhu_calories': kbzhuCalories,
        'kbzhu_protein':  kbzhuProtein,
        'kbzhu_fat':      kbzhuFat,
        'kbzhu_carbs':    kbzhuCarbs,
        'kbzhu_servings': kbzhuServings,
      };

  Recipe copyWith({
    String? id,
    String? title,
    String? imageUrl,
    List<Map<String, dynamic>>? availableIngredients,
    List<Map<String, dynamic>>? partialAvailableIngredients, // ADDED
    List<Map<String, dynamic>>? missingIngredients,
    String? description,
    List<Map<String, dynamic>>? instruction,
    String? note,
    String? difficulty,
    String? cooktime,
    List<String>? tags,
    bool? canCookPartial, // ADDED
    DateTime? consumedAt, // ADDED
  }) {
    return Recipe(
      id: id ?? this.id,
      title: title ?? this.title,
      imageUrl: imageUrl ?? this.imageUrl,
      availableIngredients: availableIngredients ?? this.availableIngredients,
      partialAvailableIngredients: partialAvailableIngredients ?? this.partialAvailableIngredients, // ADDED
      missingIngredients: missingIngredients ?? this.missingIngredients,
      description: description ?? this.description,
      instruction: instruction ?? this.instruction,
      note: note ?? this.note,
      difficulty: difficulty ?? this.difficulty,
      cooktime: cooktime ?? this.cooktime,
      tags: tags ?? this.tags,
      canCookPartial: canCookPartial ?? this.canCookPartial, // ADDED
      consumedAt: consumedAt ?? this.consumedAt, // ADDED
    );
  }
}