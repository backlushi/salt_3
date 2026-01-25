import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:salt_on_kitchen/core/models/product_model.dart';
import 'package:salt_on_kitchen/core/providers/dio_provider.dart';
import 'package:salt_on_kitchen/core/utils/utils.dart'; // ADDED: Import getErrorMessage
import 'package:speech_to_text/speech_to_text.dart' as stt;

// FIXED: Mock unit conversion map (шт -> grams per product type)
const Map<String, Map<String, double>> unitConversionMap = {
  'шт': {
    'яблоко': 150.0,
    'яблоки': 150.0,
    'помидор': 100.0,
    'помидоры': 100.0,
    'огурец': 80.0,
    'огурцы': 80.0,
    'картофель': 120.0,
    'картошка': 120.0,
    'лук': 90.0,
    'морковь': 70.0,
    'банан': 130.0,
    'бананы': 130.0,
    'апельсин': 180.0,
    'апельсины': 180.0,
    'яйцо': 55.0,
    'яйца': 55.0,
    'default': 100.0, // Default for unknown products
  },
  'кг': {
    'default': 1000.0,
  },
  'г': {
    'default': 1.0,
  },
  'л': {
    'default': 1000.0, // Assuming 1L = 1000g (water density)
  },
  'мл': {
    'default': 1.0, // Assuming 1ml = 1g (water density)
  },
};

class AddProductScreen extends ConsumerStatefulWidget {
  final StorageZone? preselectedZone;

  const AddProductScreen({super.key, this.preselectedZone});

  @override
  ConsumerState<AddProductScreen> createState() => _AddProductScreenState();
}

class _AddProductScreenState extends ConsumerState<AddProductScreen> {
  final _nameController = TextEditingController();
  final _quantityController = TextEditingController(text: '1');
  String _selectedUnit = 'г';
  StorageZone _selectedZone = StorageZone.fridge;
  bool _isLoading = false;
  stt.SpeechToText? _speech;
  bool _isListening = false;

  final List<String> _units = ['г', 'кг', 'мл', 'л', 'шт'];

  // FIXED: Custom Levenshtein distance implementation
  int _levenshteinDistance(String a, String b) {
    if (a.isEmpty) return b.length;
    if (b.isEmpty) return a.length;

    List<List<int>> matrix = List.generate(
      a.length + 1,
      (i) => List.filled(b.length + 1, 0),
    );

    for (int i = 0; i <= a.length; i++) {
      matrix[i][0] = i;
    }
    for (int j = 0; j <= b.length; j++) {
      matrix[0][j] = j;
    }

    for (int i = 1; i <= a.length; i++) {
      for (int j = 1; j <= b.length; j++) {
        int cost = a[i - 1] == b[j - 1] ? 0 : 1;
        matrix[i][j] = [
          matrix[i - 1][j] + 1,      // deletion
          matrix[i][j - 1] + 1,      // insertion
          matrix[i - 1][j - 1] + cost // substitution
        ].reduce((min, val) => min < val ? min : val);
      }
    }

    return matrix[a.length][b.length];
  }

  // FIXED: Simple fuzzy ratio (0-100)
  int _calculateFuzzyRatio(String a, String b) {
    final distance = _levenshteinDistance(a.toLowerCase(), b.toLowerCase());
    final maxLen = a.length > b.length ? a.length : b.length;
    if (maxLen == 0) return 100;
    return ((1 - distance / maxLen) * 100).round();
  }

  @override
  void initState() {
    super.initState();
    if (widget.preselectedZone != null) {
      _selectedZone = widget.preselectedZone!;
    }
    _initSpeech();
  }

  // FIXED: Initialize Speech to Text
  void _initSpeech() async {
    _speech = stt.SpeechToText();
    await _speech!.initialize();
  }

  // FIXED: Get autocomplete suggestions with fuzzy matching
  List<String> getSuggestions(String query) {
    if (query.isEmpty) return [];

    // Get all product names from inventory (mock for now - in real app fetch from inventory provider)
    final allNames = [
      'молоко', 'яблоко', 'хлеб', 'масло', 'яйцо', 'картофель',
      'помидор', 'огурец', 'лук', 'морковь', 'банан', 'сыр',
      'мука', 'соль', 'сахар', 'рис', 'макароны', 'курица',
      'говядина', 'свинина', 'рыба', 'творог', 'йогурт', 'кефир'
    ];

    // FIXED: Filter by Levenshtein distance <=2 OR fuzzy ratio >=80
    final suggestions = allNames.where((name) {
      final distance = _levenshteinDistance(query.toLowerCase(), name.toLowerCase());
      final fuzzyRatio = _calculateFuzzyRatio(query, name);
      return distance <= 2 || fuzzyRatio >= 80;
    }).take(5).toList();

    return suggestions;
  }

  // FIXED: Convert quantity to grams based on unit and product name
  double _convertToGrams(double quantity, String unit, String productName) {
    if (unit == 'г') return quantity;
    if (unit == 'кг') return quantity * 1000;
    if (unit == 'л') return quantity * 1000;
    if (unit == 'мл') return quantity;

    if (unit == 'шт') {
      final productLower = productName.toLowerCase().trim();
      final conversions = unitConversionMap['шт']!;

      // Try exact match first
      if (conversions.containsKey(productLower)) {
        return quantity * conversions[productLower]!;
      }

      // Try partial match
      for (var key in conversions.keys) {
        if (productLower.contains(key) || key.contains(productLower)) {
          return quantity * conversions[key]!;
        }
      }

      // Fallback to default
      return quantity * conversions['default']!;
    }

    return quantity; // Default: return as-is
  }

  // FIXED: Voice input with regex parsing + Russian locale
  void _startListening() async {
    if (_speech == null || !_speech!.isAvailable) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Голосовой ввод недоступен')),
      );
      return;
    }

    setState(() => _isListening = true);
    // FIXED: Added localeId for Russian speech recognition
    await _speech!.listen(
      localeId: 'ru-RU', // Russian locale for voice input
      onResult: (result) {
        final text = result.recognizedWords.toLowerCase();
        // FIXED: Parse "добавь 2 кг картошка" or "2 штуки яблоко"
        final regex = RegExp(r'(\d+)\s*(кг|г|л|мл|штук[аи]?|шт)\s+(.+)');
        final match = regex.firstMatch(text);

        if (match != null) {
          final quantity = match.group(1);
          var unit = match.group(2);
          final name = match.group(3);

          // Normalize unit
          if (unit?.contains('штук') ?? false) unit = 'шт';

          setState(() {
            _quantityController.text = quantity ?? '1';
            _selectedUnit = unit ?? 'г';
            _nameController.text = name ?? '';
          });

          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text('Распознано: $quantity $unit $name')),
          );
        } else {
          ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(content: Text('Не удалось распознать. Скажите: "2 штуки яблоко"')),
          );
        }
      },
    );

    Future.delayed(const Duration(seconds: 5), () {
      if (_isListening) {
        _stopListening();
      }
    });
  }

  void _stopListening() async {
    await _speech?.stop();
    setState(() => _isListening = false);
  }

  Future<void> _addProduct() async {
    final name = _nameController.text.trim();
    final quantityText = _quantityController.text.trim();

    if (name.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Введите название продукта')),
      );
      return;
    }

    final quantity = double.tryParse(quantityText);
    if (quantity == null || quantity <= 0) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Введите корректное количество')),
      );
      return;
    }

    setState(() => _isLoading = true);

    try {
      // FIXED: Convert to grams
      final quantityInGrams = _convertToGrams(quantity, _selectedUnit, name);

      final product = Product(
        id: DateTime.now().millisecondsSinceEpoch.toString(),
        name: name,
        quantity: quantityInGrams,
        unit: 'г', // Always store in grams
        zone: _selectedZone,
      );

      final apiService = ref.read(apiServiceProvider);
      await apiService.addProduct(product);

      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('$name добавлен (${quantityInGrams.toStringAsFixed(0)} г)')),
        );
        Navigator.of(context).pop(true); // Return true to indicate success
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Ошибка: ${getErrorMessage(e)}')),
        );
      }
    } finally {
      if (mounted) {
        setState(() => _isLoading = false);
      }
    }
  }

  @override
  void dispose() {
    _nameController.dispose();
    _quantityController.dispose();
    _speech?.stop();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Добавить продукт')),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : SingleChildScrollView(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  TextField(
                    controller: _nameController,
                    decoration: const InputDecoration(
                      labelText: 'Название продукта',
                      border: OutlineInputBorder(),
                      hintText: 'Например: яблоко, молоко',
                    ),
                  ),
                  const SizedBox(height: 16),
                  Row(
                    children: [
                      Expanded(
                        flex: 2,
                        child: TextField(
                          controller: _quantityController,
                          keyboardType: TextInputType.number,
                          decoration: const InputDecoration(
                            labelText: 'Количество',
                            border: OutlineInputBorder(),
                          ),
                        ),
                      ),
                      const SizedBox(width: 16),
                      Expanded(
                        child: DropdownButtonFormField<String>(
                          value: _selectedUnit,
                          decoration: const InputDecoration(
                            labelText: 'Единица',
                            border: OutlineInputBorder(),
                          ),
                          items: _units.map((unit) {
                            return DropdownMenuItem(value: unit, child: Text(unit));
                          }).toList(),
                          onChanged: (value) {
                            if (value != null) {
                              setState(() => _selectedUnit = value);
                            }
                          },
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 16),
                  DropdownButtonFormField<StorageZone>(
                    value: _selectedZone,
                    decoration: const InputDecoration(
                      labelText: 'Зона хранения',
                      border: OutlineInputBorder(),
                    ),
                    items: StorageZone.values.map((zone) {
                      return DropdownMenuItem(
                        value: zone,
                        child: Text(Product.zoneLabel(zone)),
                      );
                    }).toList(),
                    onChanged: (value) {
                      if (value != null) {
                        setState(() => _selectedZone = value);
                      }
                    },
                  ),
                  const SizedBox(height: 24),
                  // FIXED: Voice input button
                  ElevatedButton.icon(
                    onPressed: _isListening ? _stopListening : _startListening,
                    icon: Icon(_isListening ? Icons.mic_off : Icons.mic),
                    label: Text(_isListening ? 'Остановить' : 'Голосовой ввод'),
                    style: ElevatedButton.styleFrom(
                      backgroundColor: _isListening ? Colors.red : Colors.blue,
                      foregroundColor: Colors.white,
                      padding: const EdgeInsets.all(16),
                    ),
                  ),
                  if (_isListening)
                    const Padding(
                      padding: EdgeInsets.all(8.0),
                      child: Text(
                        'Скажите: "2 штуки яблоко" или "500 грамм молоко"',
                        textAlign: TextAlign.center,
                        style: TextStyle(fontSize: 12, fontStyle: FontStyle.italic),
                      ),
                    ),
                  const SizedBox(height: 16),
                  ElevatedButton.icon(
                    onPressed: _addProduct,
                    icon: const Icon(Icons.add),
                    label: const Text('Добавить продукт'),
                    style: ElevatedButton.styleFrom(
                      backgroundColor: Colors.green,
                      foregroundColor: Colors.white,
                      padding: const EdgeInsets.all(16),
                    ),
                  ),
                  const SizedBox(height: 8),
                  TextButton(
                    onPressed: () => Navigator.of(context).pop(),
                    child: const Text('Отмена'),
                  ),
                ],
              ),
            ),
    );
  }
}
