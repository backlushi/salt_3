import 'package:flutter/material.dart';
import 'package:mobile_scanner/mobile_scanner.dart';
import 'package:shadcn_ui/shadcn_ui.dart';

/// QR-код сканер для чеков
/// Формат QR на чеках РФ: t=YYYYMMDDTHHMM&s=СУММА&fn=ФН&i=ФД&fp=ФПД&n=1
/// Парсим данные и извлекаем информацию о покупке
class QrReceiptScanner extends StatefulWidget {
  final void Function(Map<String, String> receiptData) onReceiptScanned;

  const QrReceiptScanner({super.key, required this.onReceiptScanned});

  @override
  State<QrReceiptScanner> createState() => _QrReceiptScannerState();
}

class _QrReceiptScannerState extends State<QrReceiptScanner> {
  final MobileScannerController _controller = MobileScannerController(
    detectionSpeed: DetectionSpeed.normal,
    facing: CameraFacing.back,
  );
  bool _scanned = false;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  /// Парсинг QR-кода чека ФНС
  Map<String, String>? _parseReceiptQr(String rawValue) {
    // Формат: t=20240115T1423&s=1234.56&fn=1234567890&i=12345&fp=123456789&n=1
    final params = <String, String>{};
    try {
      // Может быть URL или просто параметры
      String query = rawValue;
      if (rawValue.contains('?')) {
        query = rawValue.split('?').last;
      }

      for (final part in query.split('&')) {
        final kv = part.split('=');
        if (kv.length == 2) {
          params[kv[0].trim()] = kv[1].trim();
        }
      }

      // Проверяем что есть ключевые поля чека
      if (params.containsKey('t') || params.containsKey('fn') || params.containsKey('s')) {
        return params;
      }
    } catch (_) {}
    return null;
  }

  void _onDetect(BarcodeCapture capture) {
    if (_scanned) return;

    for (final barcode in capture.barcodes) {
      final rawValue = barcode.rawValue;
      if (rawValue == null || rawValue.isEmpty) continue;

      final receiptData = _parseReceiptQr(rawValue);
      if (receiptData != null) {
        setState(() => _scanned = true);
        widget.onReceiptScanned(receiptData);
        Navigator.of(context).pop();
        return;
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final shadTheme = ShadTheme.of(context);

    return Container(
      height: MediaQuery.of(context).size.height * 0.7,
      decoration: const BoxDecoration(
        color: Colors.black,
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      child: Column(
        children: [
          // Header
          Container(
            padding: const EdgeInsets.fromLTRB(20, 16, 20, 12),
            decoration: BoxDecoration(
              color: shadTheme.colorScheme.background,
              borderRadius: const BorderRadius.vertical(top: Radius.circular(20)),
            ),
            child: Row(
              children: [
                Icon(Icons.qr_code_scanner, color: shadTheme.colorScheme.primary, size: 24),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('Сканировать QR чека', style: shadTheme.textTheme.h4),
                      Text('Наведите камеру на QR-код на чеке', style: shadTheme.textTheme.muted),
                    ],
                  ),
                ),
                IconButton(
                  onPressed: () => Navigator.of(context).pop(),
                  icon: const Icon(Icons.close),
                ),
              ],
            ),
          ),

          // Camera preview
          Expanded(
            child: Stack(
              children: [
                MobileScanner(
                  controller: _controller,
                  onDetect: _onDetect,
                ),
                // Overlay frame
                Center(
                  child: Container(
                    width: 250,
                    height: 250,
                    decoration: BoxDecoration(
                      border: Border.all(color: Colors.white.withValues(alpha: 0.7), width: 2),
                      borderRadius: BorderRadius.circular(16),
                    ),
                  ),
                ),
                // Instructions
                Positioned(
                  bottom: 40,
                  left: 0,
                  right: 0,
                  child: Center(
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 10),
                      decoration: BoxDecoration(
                        color: Colors.black54,
                        borderRadius: BorderRadius.circular(20),
                      ),
                      child: const Text(
                        'QR-код обычно внизу чека',
                        style: TextStyle(color: Colors.white, fontSize: 14),
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),

          // Toggle flash
          Container(
            padding: const EdgeInsets.all(16),
            color: Colors.black,
            child: Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                IconButton(
                  onPressed: () => _controller.toggleTorch(),
                  icon: const Icon(Icons.flash_on, color: Colors.white, size: 28),
                ),
                const SizedBox(width: 16),
                const Text('Фонарик', style: TextStyle(color: Colors.white70)),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
