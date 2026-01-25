import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import 'package:google_mlkit_text_recognition/google_mlkit_text_recognition.dart';
import 'dart:io';

/// Виджет сканирования чека через камеру/галерею
/// Использует Google ML Kit для OCR
class OcrScannerWidget extends StatefulWidget {
  final Function(String extractedText) onTextExtracted;

  const OcrScannerWidget({super.key, required this.onTextExtracted});

  @override
  _OcrScannerWidgetState createState() => _OcrScannerWidgetState();
}

class _OcrScannerWidgetState extends State<OcrScannerWidget> {
  final ImagePicker _picker = ImagePicker();
  // LAZY INIT: TextRecognizer создается только при первом использовании
  TextRecognizer? _textRecognizer;

  String _extractedText = '';
  bool _isProcessing = false;
  String _statusMessage = 'Выберите источник';
  File? _selectedImage;

  /// Ленивая инициализация TextRecognizer
  TextRecognizer get textRecognizer {
    _textRecognizer ??= TextRecognizer();
    return _textRecognizer!;
  }

  Future<void> _pickImage(ImageSource source) async {
    try {
      final XFile? image = await _picker.pickImage(source: source);
      if (image == null) return;

      setState(() {
        _selectedImage = File(image.path);
        _isProcessing = true;
        _statusMessage = 'Распознаю текст...';
      });

      await _processImage(image.path);
    } catch (e) {
      setState(() {
        _statusMessage = 'Ошибка при выборе фото: $e';
        _isProcessing = false;
      });
    }
  }

  Future<void> _processImage(String imagePath) async {
    try {
      final inputImage = InputImage.fromFilePath(imagePath);
      // LAZY INIT: TextRecognizer создается при первом вызове
      final RecognizedText recognizedText = await textRecognizer.processImage(inputImage);

      final extractedText = recognizedText.text;

      setState(() {
        _extractedText = extractedText;
        _isProcessing = false;
        _statusMessage = extractedText.isEmpty
            ? 'Текст не найден на изображении'
            : 'Готово! Проверьте результат';
      });
    } catch (e) {
      setState(() {
        _statusMessage = 'Ошибка распознавания: $e';
        _isProcessing = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(24),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: const BorderRadius.vertical(top: Radius.circular(20)),
      ),
      child: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              'Сканирование чека',
              style: TextStyle(fontSize: 20, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 16),

            // Превью изображения
            if (_selectedImage != null) ...[
              ClipRRect(
                borderRadius: BorderRadius.circular(12),
                child: Image.file(
                  _selectedImage!,
                  height: 200,
                  fit: BoxFit.cover,
                ),
              ),
              const SizedBox(height: 16),
            ],

            // Кнопки выбора источника
            if (_selectedImage == null) ...[
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                children: [
                  _buildSourceButton(
                    icon: Icons.camera_alt,
                    label: 'Камера',
                    onTap: () => _pickImage(ImageSource.camera),
                  ),
                  _buildSourceButton(
                    icon: Icons.photo_library,
                    label: 'Галерея',
                    onTap: () => _pickImage(ImageSource.gallery),
                  ),
                ],
              ),
              const SizedBox(height: 16),
            ],

            // Статус/индикатор
            if (_isProcessing)
              const CircularProgressIndicator()
            else
              Text(
                _statusMessage,
                style: TextStyle(fontSize: 14, color: Colors.grey[600]),
                textAlign: TextAlign.center,
              ),

            const SizedBox(height: 16),

            // Распознанный текст
            if (_extractedText.isNotEmpty) ...[
              Container(
                padding: const EdgeInsets.all(12),
                constraints: BoxConstraints(maxHeight: 200),
                decoration: BoxDecoration(
                  color: Colors.grey[100],
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: Colors.grey[300]!),
                ),
                child: SingleChildScrollView(
                  child: Text(
                    _extractedText,
                    style: TextStyle(fontSize: 14),
                  ),
                ),
              ),
              const SizedBox(height: 16),
            ],

            // Кнопки действий
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceEvenly,
              children: [
                TextButton(
                  onPressed: () => Navigator.pop(context),
                  child: const Text('Отмена'),
                ),
                if (_selectedImage != null && !_isProcessing)
                  TextButton(
                    onPressed: () {
                      setState(() {
                        _selectedImage = null;
                        _extractedText = '';
                        _statusMessage = 'Выберите источник';
                      });
                    },
                    child: const Text('Повторить'),
                  ),
                if (_extractedText.isNotEmpty && !_isProcessing)
                  ElevatedButton(
                    onPressed: () {
                      widget.onTextExtracted(_extractedText);
                      Navigator.pop(context);
                    },
                    child: const Text('Использовать'),
                  ),
              ],
            ),

            const SizedBox(height: 8),

            // Подсказка
            Text(
              'Наведите камеру на чек или выберите из галереи',
              style: TextStyle(fontSize: 12, color: Colors.grey[500], fontStyle: FontStyle.italic),
              textAlign: TextAlign.center,
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildSourceButton({
    required IconData icon,
    required String label,
    required VoidCallback onTap,
  }) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(12),
      child: Container(
        width: 120,
        padding: const EdgeInsets.symmetric(vertical: 16),
        decoration: BoxDecoration(
          color: Colors.teal[50],
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: Colors.teal[200]!),
        ),
        child: Column(
          children: [
            Icon(icon, size: 40, color: Colors.teal[700]),
            const SizedBox(height: 8),
            Text(label, style: TextStyle(color: Colors.teal[800], fontWeight: FontWeight.w600)),
          ],
        ),
      ),
    );
  }

  @override
  void dispose() {
    // LAZY INIT: Закрываем только если был создан
    _textRecognizer?.close();
    super.dispose();
  }
}

/// Функция-хелпер для показа OCR сканера
Future<void> showOcrScanner(BuildContext context, Function(String) onResult) async {
  await showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    backgroundColor: Colors.transparent,
    builder: (_) => OcrScannerWidget(onTextExtracted: onResult),
  );
}
