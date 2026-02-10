import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:salt_on_kitchen/core/models/product_model.dart';
import 'package:salt_on_kitchen/core/providers/dio_provider.dart';
import 'package:salt_on_kitchen/core/utils/utils.dart';

class ProductCard extends ConsumerWidget {
  final Product product;
  final VoidCallback onUpdated;

  const ProductCard({super.key, required this.product, required this.onUpdated});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final isExpired = product.expirationDate != null && product.expirationDate!.isBefore(DateTime.now());

    return ListTile(
      title: Text(
        '${product.name} — ${product.displayQuantityString}',
        style: TextStyle(color: isExpired ? Colors.red : null),
      ),
      subtitle: Text('Зона: ${zoneLabel(product.zone)}${product.expirationDate != null ? ', Истекает: ${product.expirationDate!.toIso8601String().split('T')[0]}' : ''}'),
      trailing: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          // ADDED: Button to move product between zones
          IconButton(
            icon: const Icon(Icons.swap_horiz),
            tooltip: 'Переместить в другую зону',
            onPressed: () => _showZonePickerDialog(context, ref),
          ),
          IconButton(
            icon: const Icon(Icons.delete),
            tooltip: 'Удалить',
            onPressed: () async {
              final messenger = ScaffoldMessenger.of(context);
              try {
                final apiService = ref.read(apiServiceProvider);
                await apiService.deleteProduct(product.id);
                onUpdated();
              } catch (e) {
                messenger.showSnackBar(SnackBar(content: Text('Ошибка удаления: ${getErrorMessage(e)}')));
              }
            },
          ),
        ],
      ),
    );
  }

  // ADDED: Zone picker dialog
  void _showZonePickerDialog(BuildContext context, WidgetRef ref) {
    showDialog(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Выберите зону'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: StorageZone.values.map((zone) {
            return ListTile(
              leading: Icon(_getZoneIcon(zone)),
              title: Text(zoneLabel(zone)),
              selected: zone == product.zone,
              onTap: () async {
                final navigator = Navigator.of(context);
                final messenger = ScaffoldMessenger.of(context);
                navigator.pop();
                try {
                  final apiService = ref.read(apiServiceProvider);
                  final updatedProduct = Product(
                    id: product.id,
                    name: product.name,
                    quantity: product.quantity,
                    unit: product.unit,
                    zone: zone,
                    expirationDate: product.expirationDate,
                  );
                  await apiService.updateProduct(updatedProduct);
                  onUpdated();
                  messenger.showSnackBar(
                    SnackBar(content: Text('${product.name} перемещён в ${zoneLabel(zone)}')),
                  );
                } catch (e) {
                  messenger.showSnackBar(
                    SnackBar(content: Text('Ошибка перемещения: ${getErrorMessage(e)}')),
                  );
                }
              },
            );
          }).toList(),
        ),
      ),
    );
  }

  // ADDED: Get icon for zone
  IconData _getZoneIcon(StorageZone zone) {
    switch (zone) {
      case StorageZone.fridge:
        return Icons.kitchen;
      case StorageZone.upperCabinet:
        return Icons.food_bank;
      case StorageZone.lowerCabinet:
        return Icons.inventory_2;
      case StorageZone.table:
        return Icons.table_restaurant;
      case StorageZone.unassigned:
        return Icons.help_outline;
    }
  }
}