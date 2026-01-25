import 'package:flutter/material.dart';
import 'package:salt_on_kitchen/core/models/product_model.dart';
import 'package:salt_on_kitchen/core/utils/utils.dart';

Future<StorageZone?> showZoneSelector(BuildContext context) {
  return showDialog<StorageZone>(
    context: context,
    builder: (_) => AlertDialog(
      title: const Text('Выберите зону хранения'),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        children: StorageZone.values.map((zone) {
          return ListTile(
            title: Text(zoneLabel(zone)), // Исправлено
            onTap: () => Navigator.of(context).pop(zone),
            contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
          );
        }).toList(),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(null),
          child: const Text('Отмена'),
        ),
      ],
    ),
  );
}