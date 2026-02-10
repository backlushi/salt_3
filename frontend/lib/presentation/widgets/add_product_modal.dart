import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:uuid/uuid.dart';
import 'package:dio/dio.dart';
import 'package:shadcn_ui/shadcn_ui.dart';
import 'package:salt_on_kitchen/core/models/product_model.dart';
import 'package:salt_on_kitchen/core/providers/dio_provider.dart';
import 'package:salt_on_kitchen/presentation/widgets/voice_input_widget.dart';
import 'package:salt_on_kitchen/presentation/widgets/ocr_scanner_widget.dart';
import 'package:salt_on_kitchen/core/utils/text_parser.dart';

/// НОВЫЙ ВИДЖЕТ: Модальное окно добавления продукта
/// Функции:
/// - Autocomplete dropdown при вводе названия
/// - Fuzzy correction "Вы имели в виду?"
/// - Кнопки: Камера (OCR), Голос (STT), Ручной ввод
/// - Зоны опциональны (скрыты по умолчанию)
class AddProductModal extends ConsumerStatefulWidget {
  const AddProductModal({super.key});

  @override
  ConsumerState<AddProductModal> createState() => _AddProductModalState();
}

class _AddProductModalState extends ConsumerState<AddProductModal> {
  final _formKey = GlobalKey<FormState>();
  final TextEditingController _nameController = TextEditingController();
  final TextEditingController _quantityController = TextEditingController();
  final _uuid = const Uuid(); // FIXED: const Uuid()

  List<Map<String, dynamic>> _suggestions = [];
  bool _showSuggestions = false;
  bool _isLoadingSuggestions = false;
  bool _showZoneSection = false; // Зоны скрыты по умолчанию

  String _unit = 'г';
  StorageZone _zone = StorageZone.fridge; // FIXED: Use enum instead of String
  DateTime? _expirationDate;
  String? _correctedName;

  final List<String> _units = ['г', 'кг', 'мл', 'л', 'шт'];

  @override
  void dispose() {
    _nameController.dispose();
    _quantityController.dispose();
    super.dispose();
  }

  /// Autocomplete suggestions при вводе
  Future<void> _onNameChanged(String value) async {
    if (value.length < 2) {
      setState(() {
        _suggestions = [];
        _showSuggestions = false;
      });
      return;
    }

    setState(() {
      _isLoadingSuggestions = true;
      _showSuggestions = true;
    });

    try {
      final apiService = ref.read(apiServiceProvider);
  final rawSuggestions = await apiService.getAutocompleteSuggestions(value);

      if (!mounted) return; // FIXED: Check mounted after await

      setState(() {
        _suggestions = rawSuggestions;
        _isLoadingSuggestions = false;
      });
    } catch (e) {
      debugPrint('Error fetching autocomplete suggestions: $e'); // FIXED: debugPrint instead of print
      if (!mounted) return;
      setState(() {
        _suggestions = [];
        _isLoadingSuggestions = false;
        _showSuggestions = false;
      });
    }
  }

  /// Fuzzy normalization при потере фокуса
  Future<void> _onNameBlur() async {
    final text = _nameController.text.trim();
    if (text.isEmpty) return;

    try {
      final apiService = ref.read(apiServiceProvider);
      final normalized = await apiService.normalizeIngredient(text);

      if (!mounted) return; // FIXED: Check mounted after await

      // Сохраняем corrected name
      setState(() {
        _correctedName = normalized['corrected'] as String?;
      });

      // Показываем suggestion если confidence != high
      if (normalized['suggestion'] != null && normalized['confidence'] != 'high') {
        if (!mounted) return;

        final shouldCorrect = await showDialog<bool>(
          context: context,
          builder: (context) => AlertDialog(
            title: const Text('Возможна опечатка'),
            content: Text('Вы имели в виду "${normalized['suggestion']}"?'),
            actions: [
              TextButton(
                onPressed: () => Navigator.of(context).pop(false),
                child: const Text('Нет'),
              ),
              ElevatedButton(
                onPressed: () => Navigator.of(context).pop(true),
                style: ElevatedButton.styleFrom(backgroundColor: Colors.teal),
                child: const Text('Да'),
              ),
            ],
          ),
        );

        if (!mounted) return; // FIXED: Check mounted after dialog

        if (shouldCorrect == true) {
          setState(() {
            _nameController.text = normalized['suggestion'] as String;
            _correctedName = normalized['suggestion'] as String;
          });
        }
      }
    } catch (e) {
      debugPrint('Error normalizing ingredient: $e'); // FIXED: debugPrint
    }
  }

  /// Голосовой ввод
  Future<void> _showVoiceInput() async {
    await showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => VoiceInputWidget(
        onTextRecognized: (text) {
          final product = TextParser.parseProductFromText(text);
          if (TextParser.isValidProduct(product)) {
            setState(() {
              _nameController.text = product!.name;
              _quantityController.text = product.quantity.toStringAsFixed(0);
              _unit = product.unit;
              if (product.zone != StorageZone.table) {
                _zone = product.zone;
                _showZoneSection = true;
              }
            });
          }
        },
      ),
    );
  }

  /// OCR сканирование
  Future<void> _showOcrScanner() async {
    await showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => OcrScannerWidget(
        onTextExtracted: (text) {
          final products = TextParser.parseReceiptText(text);
          if (products.isNotEmpty) {
            final firstProduct = products.first;
            setState(() {
              _nameController.text = firstProduct.name;
              _quantityController.text = firstProduct.quantity.toStringAsFixed(0);
              _unit = firstProduct.unit;
            });

            if (products.length > 1 && mounted) {
              ScaffoldMessenger.of(context).showSnackBar(
                SnackBar(
                  content: Text('Найдено ${products.length} продуктов. Показан первый.'),
                  action: SnackBarAction(
                    label: 'ОК',
                    onPressed: () {},
                  ),
                ),
              );
            }
          }
        },
      ),
    );
  }

  /// Парсинг зоны из текста в enum
  StorageZone parseZone(String zone) {
    switch (zone.toLowerCase()) {
      case 'холодильник':
      case 'fridge':
        return StorageZone.fridge;
      case 'верхний шкаф':
      case 'upper_cabinet':
        return StorageZone.upperCabinet;
      case 'нижний шкаф':
      case 'lower_cabinet':
        return StorageZone.lowerCabinet;
      case 'стол':
      case 'table':
        return StorageZone.table;
      default:
        return StorageZone.table;
    }
  }

  /// Добавить продукт в инвентарь
  Future<void> _addProduct() async {
    if (!_formKey.currentState!.validate()) return;

    final name = _correctedName ?? _nameController.text.trim();
    final quantity = double.tryParse(_quantityController.text.trim()) ?? 0;

    if (quantity <= 0) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Количество должно быть больше 0')),
      );
      return;
    }

    // FIXED: Create Product with correct parameters matching product_model.dart
    final product = Product(
      id: _uuid.v4(), // FIXED: Use _uuid.v4()
      name: name,
      quantity: quantity, // FIXED: Use quantity (double)
      unit: _unit,
      zone: _zone, // FIXED: Use StorageZone enum
      expirationDate: _expirationDate,
      isSpice: false,
      isUsedInRecipes: false,
    );

    // FIXED: Enhanced error handling with Dio error types
    try {
      final apiService = ref.read(apiServiceProvider);
      await apiService.addProduct(product);

      if (!mounted) return;
      Navigator.of(context).pop();
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Продукт "$name" добавлен')),
      );
    } on DioException catch (e) {
      if (!mounted) return;
      String errorMessage = 'Ошибка сети';
      if (e.response?.statusCode == 401) {
        errorMessage = 'Требуется авторизация';
      } else if (e.response?.statusCode == 400) {
        errorMessage = 'Неверные данные продукта';
      } else if (e.type == DioExceptionType.connectionTimeout) {
        errorMessage = 'Превышено время ожидания';
      } else if (e.type == DioExceptionType.connectionError) {
        errorMessage = 'Ошибка подключения к серверу';
      }
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(errorMessage), backgroundColor: Colors.red),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Ошибка: ${e.toString()}'), backgroundColor: Colors.red),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final shadTheme = ShadTheme.of(context);

    return Container(
      padding: EdgeInsets.only(
        left: 20,
        right: 20,
        top: 8,
        bottom: MediaQuery.of(context).viewInsets.bottom + 20,
      ),
      decoration: BoxDecoration(
        color: shadTheme.colorScheme.background,
        borderRadius: const BorderRadius.vertical(top: Radius.circular(20)),
      ),
      child: SingleChildScrollView(
        child: Form(
          key: _formKey,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // Drag handle
              Center(
                child: Container(
                  width: 40,
                  height: 4,
                  margin: const EdgeInsets.only(bottom: 16),
                  decoration: BoxDecoration(
                    color: shadTheme.colorScheme.muted,
                    borderRadius: BorderRadius.circular(2),
                  ),
                ),
              ),

              // Header
              Row(
                children: [
                  Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: shadTheme.colorScheme.primary.withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Icon(Icons.add_shopping_cart, color: shadTheme.colorScheme.primary, size: 22),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('Добавить продукт', style: shadTheme.textTheme.h4),
                        Text('Вручную, голосом или камерой', style: shadTheme.textTheme.muted),
                      ],
                    ),
                  ),
                  ShadButton.ghost(
                    onPressed: () => Navigator.of(context).pop(),
                    child: Icon(Icons.close, size: 20, color: shadTheme.colorScheme.mutedForeground),
                  ),
                ],
              ),
              const SizedBox(height: 16),

              // Input method buttons
              Row(
                children: [
                  Expanded(
                    child: ShadButton.outline(
                      onPressed: () => _showOcrScanner(),
                      leading: const Padding(
                        padding: EdgeInsets.only(right: 6),
                        child: Icon(Icons.camera_alt, size: 18),
                      ),
                      child: const Text('Камера'),
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: ShadButton.outline(
                      onPressed: () => _showVoiceInput(),
                      leading: const Padding(
                        padding: EdgeInsets.only(right: 6),
                        child: Icon(Icons.mic, size: 18),
                      ),
                      child: const Text('Голос'),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 16),

              Divider(color: shadTheme.colorScheme.border),
              const SizedBox(height: 12),

              // Product name with autocomplete
              Text('Название', style: shadTheme.textTheme.small.copyWith(fontWeight: FontWeight.w500)),
              const SizedBox(height: 6),
              TextFormField(
                controller: _nameController,
                decoration: InputDecoration(
                  hintText: 'Начните вводить...',
                  hintStyle: TextStyle(color: shadTheme.colorScheme.mutedForeground),
                  prefixIcon: Icon(Icons.shopping_basket, size: 20, color: shadTheme.colorScheme.mutedForeground),
                  border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
                  enabledBorder: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(10),
                    borderSide: BorderSide(color: shadTheme.colorScheme.border),
                  ),
                  focusedBorder: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(10),
                    borderSide: BorderSide(color: shadTheme.colorScheme.primary, width: 2),
                  ),
                  contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
                  suffixIcon: _isLoadingSuggestions
                      ? Padding(
                          padding: const EdgeInsets.all(12.0),
                          child: SizedBox(
                            width: 18,
                            height: 18,
                            child: CircularProgressIndicator(strokeWidth: 2, color: shadTheme.colorScheme.primary),
                          ),
                        )
                      : null,
                ),
                style: TextStyle(fontSize: 15, color: shadTheme.colorScheme.foreground),
                onChanged: _onNameChanged,
                onTap: () => setState(() => _showSuggestions = true),
                onEditingComplete: () {
                  setState(() => _showSuggestions = false);
                  _onNameBlur();
                },
                validator: (value) =>
                    value == null || value.trim().isEmpty ? 'Введите название' : null,
              ),
              const SizedBox(height: 6),

              // Autocomplete dropdown
              if (_showSuggestions && _suggestions.isNotEmpty)
                Container(
                  constraints: const BoxConstraints(maxHeight: 180),
                  decoration: BoxDecoration(
                    color: shadTheme.colorScheme.background,
                    border: Border.all(color: shadTheme.colorScheme.border),
                    borderRadius: BorderRadius.circular(10),
                    boxShadow: [
                      BoxShadow(
                        color: Colors.black.withValues(alpha: 0.08),
                        blurRadius: 8,
                        offset: const Offset(0, 4),
                      ),
                    ],
                  ),
                  child: ListView.builder(
                    shrinkWrap: true,
                    padding: EdgeInsets.zero,
                    itemCount: _suggestions.length,
                    itemBuilder: (context, index) {
                      final suggestion = _suggestions[index];
                      return ListTile(
                        dense: true,
                        title: Text(
                          suggestion['name'] as String? ?? '',
                          style: TextStyle(fontSize: 14, fontWeight: FontWeight.w500, color: shadTheme.colorScheme.foreground),
                        ),
                        subtitle: Text(
                          '${suggestion['label'] ?? ''} (${suggestion['similarity']}%)',
                          style: TextStyle(fontSize: 11, color: shadTheme.colorScheme.mutedForeground),
                        ),
                        leading: Icon(Icons.lightbulb_outline, color: Colors.amber, size: 20),
                        onTap: () {
                          setState(() {
                            _nameController.text = suggestion['name'] as String? ?? '';
                            _correctedName = suggestion['name'] as String?;
                            _showSuggestions = false;
                          });
                        },
                      );
                    },
                  ),
                ),
              const SizedBox(height: 14),

              // Quantity and unit
              Text('Количество', style: shadTheme.textTheme.small.copyWith(fontWeight: FontWeight.w500)),
              const SizedBox(height: 6),
              Row(
                children: [
                  Expanded(
                    flex: 2,
                    child: TextFormField(
                      controller: _quantityController,
                      decoration: InputDecoration(
                        hintText: '0',
                        hintStyle: TextStyle(color: shadTheme.colorScheme.mutedForeground),
                        prefixIcon: Icon(Icons.scale, size: 20, color: shadTheme.colorScheme.mutedForeground),
                        border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
                        enabledBorder: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(10),
                          borderSide: BorderSide(color: shadTheme.colorScheme.border),
                        ),
                        focusedBorder: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(10),
                          borderSide: BorderSide(color: shadTheme.colorScheme.primary, width: 2),
                        ),
                        contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
                      ),
                      style: TextStyle(fontSize: 16, fontWeight: FontWeight.w500, color: shadTheme.colorScheme.foreground),
                      keyboardType: TextInputType.number,
                      validator: (value) {
                        if (value == null || value.trim().isEmpty) {
                          return 'Введите количество';
                        }
                        if (double.tryParse(value) == null || double.parse(value) <= 0) {
                          return 'Должно быть > 0';
                        }
                        return null;
                      },
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: DropdownButtonFormField<String>(
                      value: _unit,
                      decoration: InputDecoration(
                        border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
                        enabledBorder: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(10),
                          borderSide: BorderSide(color: shadTheme.colorScheme.border),
                        ),
                        contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 14),
                      ),
                      style: TextStyle(fontSize: 15, fontWeight: FontWeight.w500, color: shadTheme.colorScheme.foreground),
                      items: _units
                          .map((u) => DropdownMenuItem(value: u, child: Text(u)))
                          .toList(),
                      onChanged: (value) => setState(() => _unit = value!),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 14),

              // Expiration date
              Container(
                decoration: BoxDecoration(
                  border: Border.all(color: shadTheme.colorScheme.border),
                  borderRadius: BorderRadius.circular(10),
                ),
                child: ListTile(
                  dense: true,
                  leading: Icon(Icons.event, size: 20, color: shadTheme.colorScheme.mutedForeground),
                  title: Text(
                    _expirationDate == null
                        ? 'Срок годности (опционально)'
                        : 'Годен до: ${_expirationDate!.toLocal().toString().split(' ')[0]}',
                    style: TextStyle(
                      fontSize: 14,
                      color: _expirationDate == null ? shadTheme.colorScheme.mutedForeground : shadTheme.colorScheme.foreground,
                    ),
                  ),
                  trailing: _expirationDate != null
                      ? IconButton(
                          icon: Icon(Icons.clear, size: 18, color: shadTheme.colorScheme.mutedForeground),
                          onPressed: () => setState(() => _expirationDate = null),
                        )
                      : Icon(Icons.chevron_right, size: 18, color: shadTheme.colorScheme.mutedForeground),
                  onTap: () async {
                    final date = await showDatePicker(
                      context: context,
                      initialDate: DateTime.now().add(const Duration(days: 7)),
                      firstDate: DateTime.now(),
                      lastDate: DateTime.now().add(const Duration(days: 365)),
                    );
                    if (date != null && mounted) {
                      setState(() => _expirationDate = date);
                    }
                  },
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                ),
              ),
              const SizedBox(height: 14),

              // Zone section (collapsible)
              Container(
                decoration: BoxDecoration(
                  border: Border.all(color: shadTheme.colorScheme.border),
                  borderRadius: BorderRadius.circular(10),
                ),
                child: ExpansionTile(
                  leading: Icon(Icons.location_on, size: 20, color: shadTheme.colorScheme.mutedForeground),
                  title: Text('Зона хранения', style: TextStyle(fontSize: 14, color: shadTheme.colorScheme.foreground)),
                  subtitle: Text(Product.zoneLabel(_zone), style: TextStyle(fontSize: 12, color: shadTheme.colorScheme.mutedForeground)),
                  initiallyExpanded: _showZoneSection,
                  onExpansionChanged: (expanded) => setState(() => _showZoneSection = expanded),
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                  collapsedShape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                  children: [
                    Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 8.0),
                      child: Column(
                        children: [
                          RadioListTile<StorageZone>(
                            dense: true,
                            title: const Text('Холодильник', style: TextStyle(fontSize: 14)),
                            value: StorageZone.fridge,
                            groupValue: _zone,
                            activeColor: shadTheme.colorScheme.primary,
                            onChanged: (value) => setState(() => _zone = value!),
                          ),
                          RadioListTile<StorageZone>(
                            dense: true,
                            title: const Text('Верхний шкаф', style: TextStyle(fontSize: 14)),
                            value: StorageZone.upperCabinet,
                            groupValue: _zone,
                            activeColor: shadTheme.colorScheme.primary,
                            onChanged: (value) => setState(() => _zone = value!),
                          ),
                          RadioListTile<StorageZone>(
                            dense: true,
                            title: const Text('Нижний шкаф', style: TextStyle(fontSize: 14)),
                            value: StorageZone.lowerCabinet,
                            groupValue: _zone,
                            activeColor: shadTheme.colorScheme.primary,
                            onChanged: (value) => setState(() => _zone = value!),
                          ),
                          RadioListTile<StorageZone>(
                            dense: true,
                            title: const Text('Стол', style: TextStyle(fontSize: 14)),
                            value: StorageZone.table,
                            groupValue: _zone,
                            activeColor: shadTheme.colorScheme.primary,
                            onChanged: (value) => setState(() => _zone = value!),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 8),
                  ],
                ),
              ),
              const SizedBox(height: 20),

              // Add button
              ShadButton(
                onPressed: _addProduct,
                size: ShadButtonSize.lg,
                leading: const Padding(
                  padding: EdgeInsets.only(right: 8),
                  child: Icon(Icons.add, size: 20),
                ),
                child: const Text('Добавить продукт'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Utility function to show the modal
void showAddProductModal(BuildContext context) {
  showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    backgroundColor: Colors.transparent,
    builder: (context) => const AddProductModal(),
  );
}
