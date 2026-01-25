import 'package:flutter/material.dart';
import 'package:salt_on_kitchen/core/models/product_model.dart';

/// Диалог подтверждения при обнаружении дубликата продукта
/// ТЗ: Не дублировать - перед add проверить exists, если да - confirm "Добавить к существующему?"
class DuplicateConfirmationDialog extends StatelessWidget {
  final Product existingProduct;
  final double newQuantity;

  const DuplicateConfirmationDialog({
    super.key,
    required this.existingProduct,
    required this.newQuantity,
  });

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Row(
        children: [
          const Icon(Icons.warning_amber, color: Colors.orange),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              'Продукт уже есть',
              style: Theme.of(context).textTheme.titleLarge,
            ),
          ),
        ],
      ),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'Продукт "${existingProduct.name}" уже есть в инвентаре.',
            style: const TextStyle(fontSize: 14),
          ),
          const SizedBox(height: 16),
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: Colors.grey.shade100,
              borderRadius: BorderRadius.circular(8),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text(
                      'Текущее количество:',
                      style: TextStyle(fontWeight: FontWeight.bold),
                    ),
                    Text(
                      '${existingProduct.quantity} ${existingProduct.unit}',
                      style: const TextStyle(fontSize: 16),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text(
                      'Добавить:',
                      style: TextStyle(fontWeight: FontWeight.bold),
                    ),
                    Text(
                      '+$newQuantity ${existingProduct.unit}',
                      style: const TextStyle(fontSize: 16, color: Colors.green),
                    ),
                  ],
                ),
                const Divider(height: 16),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text(
                      'Итого:',
                      style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16),
                    ),
                    Text(
                      '${existingProduct.quantity + newQuantity} ${existingProduct.unit}',
                      style: const TextStyle(
                        fontSize: 18,
                        fontWeight: FontWeight.bold,
                        color: Colors.blue,
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 16),
          const Text(
            'Добавить к существующему или создать отдельную запись?',
            style: TextStyle(fontSize: 12, color: Colors.grey),
          ),
        ],
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop('separate'),
          child: const Text('Создать отдельную'),
        ),
        FilledButton.icon(
          onPressed: () => Navigator.of(context).pop('merge'),
          icon: const Icon(Icons.add),
          label: const Text('Добавить к существующему'),
        ),
      ],
    );
  }

  /// Показать диалог и получить результат
  /// Возвращает 'merge' или 'separate' или null (отмена)
  static Future<String?> show({
    required BuildContext context,
    required Product existingProduct,
    required double newQuantity,
  }) {
    return showDialog<String>(
      context: context,
      builder: (context) => DuplicateConfirmationDialog(
        existingProduct: existingProduct,
        newQuantity: newQuantity,
      ),
    );
  }
}
