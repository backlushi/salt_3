import 'package:flutter/material.dart';
import 'package:speech_to_text/speech_to_text.dart' as stt;
import 'package:permission_handler/permission_handler.dart';

/// Виджет голосового ввода для добавления продуктов
/// Использование: показать как BottomSheet, вернуть распознанный текст
class VoiceInputWidget extends StatefulWidget {
  final Function(String text) onTextRecognized;

  const VoiceInputWidget({super.key, required this.onTextRecognized});

  @override
  _VoiceInputWidgetState createState() => _VoiceInputWidgetState();
}

class _VoiceInputWidgetState extends State<VoiceInputWidget> {
  // LAZY INIT: SpeechToText создается при первом использовании
  stt.SpeechToText? _speech;
  bool _isInitialized = false;
  bool _isListening = false;
  String _recognizedText = '';
  String _statusMessage = 'Нажмите на микрофон для записи';

  /// Ленивая инициализация SpeechToText - только при первом нажатии
  Future<bool> _ensureInitialized() async {
    if (_isInitialized) return true;

    _speech ??= stt.SpeechToText();

    // Запрос разрешения на микрофон
    final status = await Permission.microphone.request();
    if (!status.isGranted) {
      setState(() => _statusMessage = 'Разрешение на микрофон отклонено');
      return false;
    }

    final available = await _speech!.initialize(
      onStatus: (status) {
        if (mounted) {
          setState(() {
            if (status == 'done') {
              _isListening = false;
              _statusMessage = 'Распознавание завершено';
            }
          });
        }
      },
      onError: (error) {
        if (mounted) {
          setState(() {
            _statusMessage = 'Ошибка: ${error.errorMsg}';
            _isListening = false;
          });
        }
      },
    );

    if (!available) {
      setState(() => _statusMessage = 'Речь недоступна на этом устройстве');
      return false;
    }

    _isInitialized = true;
    return true;
  }

  Future<void> _toggleListening() async {
    // LAZY INIT: Инициализируем при первом нажатии
    if (!_isInitialized) {
      setState(() => _statusMessage = 'Инициализация...');
      final success = await _ensureInitialized();
      if (!success) return;
    }

    if (_isListening) {
      await _speech?.stop();
      setState(() => _isListening = false);
    } else {
      setState(() {
        _recognizedText = '';
        _isListening = true;
        _statusMessage = 'Слушаю...';
      });

      await _speech?.listen(
        onResult: (result) {
          if (mounted) {
            setState(() {
              _recognizedText = result.recognizedWords;
              if (result.finalResult) {
                _statusMessage = 'Готово! Нажмите "Подтвердить"';
              }
            });
          }
        },
        localeId: 'ru-RU',
        cancelOnError: true,
        partialResults: true,
      );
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
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(
            'Голосовой ввод',
            style: TextStyle(fontSize: 20, fontWeight: FontWeight.bold),
          ),
          const SizedBox(height: 16),

          // Микрофон кнопка
          GestureDetector(
            onTap: _toggleListening,
            child: Container(
              width: 80,
              height: 80,
              decoration: BoxDecoration(
                color: _isListening ? Colors.red : Colors.teal,
                shape: BoxShape.circle,
                boxShadow: _isListening
                    ? [
                        BoxShadow(
                          color: Colors.red.withValues(alpha: 0.4),
                          blurRadius: 20,
                          spreadRadius: 5,
                        ),
                      ]
                    : [],
              ),
              child: Icon(
                _isListening ? Icons.mic : Icons.mic_none,
                color: Colors.white,
                size: 40,
              ),
            ),
          ),

          const SizedBox(height: 16),

          // Статус
          Text(
            _statusMessage,
            style: TextStyle(fontSize: 14, color: Colors.grey[600]),
            textAlign: TextAlign.center,
          ),

          const SizedBox(height: 16),

          // Распознанный текст
          if (_recognizedText.isNotEmpty) ...[
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: Colors.grey[100],
                borderRadius: BorderRadius.circular(8),
              ),
              child: Text(
                _recognizedText,
                style: TextStyle(fontSize: 16),
                textAlign: TextAlign.center,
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
              if (_recognizedText.isNotEmpty && !_isListening)
                ElevatedButton(
                  onPressed: () {
                    widget.onTextRecognized(_recognizedText);
                    Navigator.pop(context);
                  },
                  child: const Text('Подтвердить'),
                ),
            ],
          ),

          const SizedBox(height: 8),

          // Подсказка по формату
          Text(
            'Пример: "Добавь 500 грамм молока в холодильник"',
            style: TextStyle(fontSize: 12, color: Colors.grey[500], fontStyle: FontStyle.italic),
            textAlign: TextAlign.center,
          ),
        ],
      ),
    );
  }

  @override
  void dispose() {
    // LAZY INIT: Останавливаем только если был создан
    _speech?.stop();
    super.dispose();
  }
}

/// Функция-хелпер для показа голосового ввода
Future<void> showVoiceInput(BuildContext context, Function(String) onResult) async {
  await showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    backgroundColor: Colors.transparent,
    builder: (_) => VoiceInputWidget(onTextRecognized: onResult),
  );
}
