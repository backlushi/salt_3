import 'package:flutter/material.dart';

/// Диалоги динамической анкеты после регистрации
/// ТЗ: Последовательные попапы с возможностью пропустить
/// Вопросы: возраст, любимый магазин, способ доставки

/// Результат анкеты
class QuestionnaireResult {
  final int? age;
  final String? favoriteStore;
  final String? deliveryMethod;

  QuestionnaireResult({
    this.age,
    this.favoriteStore,
    this.deliveryMethod,
  });

  Map<String, dynamic> toJson() => {
        'age': age,
        'favorite_store': favoriteStore,
        'delivery_method': deliveryMethod,
      };
}

/// Запустить последовательность анкеты
/// Возвращает QuestionnaireResult или null если пользователь закрыл диалоги
Future<QuestionnaireResult?> showQuestionnaireSequence(BuildContext context) async {
  int? age;
  String? favoriteStore;
  String? deliveryMethod;

  // Шаг 1: Возраст
  age = await _showAgeDialog(context);
  if (!context.mounted) return null;

  // Шаг 2: Любимый магазин
  favoriteStore = await _showFavoriteStoreDialog(context);
  if (!context.mounted) return null;

  // Шаг 3: Способ доставки
  deliveryMethod = await _showDeliveryMethodDialog(context);
  if (!context.mounted) return null;

  return QuestionnaireResult(
    age: age,
    favoriteStore: favoriteStore,
    deliveryMethod: deliveryMethod,
  );
}

/// Диалог 1: Возраст
Future<int?> _showAgeDialog(BuildContext context) async {
  final TextEditingController controller = TextEditingController();

  return showDialog<int?>(
    context: context,
    barrierDismissible: false,
    builder: (context) => AlertDialog(
      title: Row(
        children: [
          Icon(Icons.cake, color: Theme.of(context).primaryColor),
          const SizedBox(width: 8),
          const Text('Ваш возраст'),
        ],
      ),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'Это поможет нам подбирать рецепты специально для вас',
            style: TextStyle(fontSize: 14, color: Colors.grey),
          ),
          const SizedBox(height: 16),
          TextField(
            controller: controller,
            keyboardType: TextInputType.number,
            decoration: const InputDecoration(
              labelText: 'Возраст',
              hintText: 'Например: 25',
              border: OutlineInputBorder(),
              suffixIcon: Icon(Icons.person),
            ),
            autofocus: true,
          ),
        ],
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(null),
          child: const Text('Пропустить'),
        ),
        FilledButton(
          onPressed: () {
            final age = int.tryParse(controller.text);
            if (age != null && age > 0 && age < 120) {
              Navigator.of(context).pop(age);
            } else {
              ScaffoldMessenger.of(context).showSnackBar(
                const SnackBar(content: Text('Введите корректный возраст')),
              );
            }
          },
          child: const Text('Далее'),
        ),
      ],
    ),
  );
}

/// Диалог 2: Любимый магазин
Future<String?> _showFavoriteStoreDialog(BuildContext context) async {
  final List<Map<String, dynamic>> stores = [
    {'name': 'Пятёрочка', 'icon': Icons.store},
    {'name': 'Магнит', 'icon': Icons.shopping_cart},
    {'name': 'Перекрёсток', 'icon': Icons.shopping_bag},
    {'name': 'Лента', 'icon': Icons.local_grocery_store},
    {'name': 'ВкусВилл', 'icon': Icons.eco},
    {'name': 'Другой', 'icon': Icons.more_horiz},
  ];

  return showDialog<String?>(
    context: context,
    barrierDismissible: false,
    builder: (context) => AlertDialog(
      title: Row(
        children: [
          Icon(Icons.storefront, color: Theme.of(context).primaryColor),
          const SizedBox(width: 8),
          const Expanded(child: Text('Любимый магазин')),
        ],
      ),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'Где вы обычно покупаете продукты?',
            style: TextStyle(fontSize: 14, color: Colors.grey),
          ),
          const SizedBox(height: 16),
          ...stores.map((store) => Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: SizedBox(
                  width: double.infinity,
                  child: OutlinedButton.icon(
                    onPressed: () => Navigator.of(context).pop(store['name'] as String),
                    icon: Icon(store['icon'] as IconData),
                    label: Text(store['name'] as String),
                    style: OutlinedButton.styleFrom(
                      alignment: Alignment.centerLeft,
                      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
                    ),
                  ),
                ),
              )),
        ],
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(null),
          child: const Text('Пропустить'),
        ),
      ],
    ),
  );
}

/// Диалог 3: Способ доставки
Future<String?> _showDeliveryMethodDialog(BuildContext context) async {
  final List<Map<String, dynamic>> methods = [
    {
      'name': 'Доставка курьером',
      'icon': Icons.delivery_dining,
      'description': 'Привезём продукты к вашей двери'
    },
    {
      'name': 'Самовывоз',
      'icon': Icons.shopping_basket,
      'description': 'Заберу продукты сам'
    },
    {
      'name': 'Хожу в магазин',
      'icon': Icons.directions_walk,
      'description': 'Покупаю всё лично в магазине'
    },
  ];

  return showDialog<String?>(
    context: context,
    barrierDismissible: false,
    builder: (context) => AlertDialog(
      title: Row(
        children: [
          Icon(Icons.local_shipping, color: Theme.of(context).primaryColor),
          const SizedBox(width: 8),
          const Expanded(child: Text('Способ доставки')),
        ],
      ),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'Как вы обычно получаете продукты?',
            style: TextStyle(fontSize: 14, color: Colors.grey),
          ),
          const SizedBox(height: 16),
          ...methods.map((method) => Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: InkWell(
                  onTap: () => Navigator.of(context).pop(method['name'] as String),
                  borderRadius: BorderRadius.circular(12),
                  child: Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(16),
                    decoration: BoxDecoration(
                      border: Border.all(color: Colors.grey.shade300),
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Row(
                      children: [
                        Icon(
                          method['icon'] as IconData,
                          size: 32,
                          color: Theme.of(context).primaryColor,
                        ),
                        const SizedBox(width: 16),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                method['name'] as String,
                                style: const TextStyle(
                                  fontSize: 16,
                                  fontWeight: FontWeight.bold,
                                ),
                              ),
                              const SizedBox(height: 4),
                              Text(
                                method['description'] as String,
                                style: TextStyle(
                                  fontSize: 12,
                                  color: Colors.grey[600],
                                ),
                              ),
                            ],
                          ),
                        ),
                        const Icon(Icons.chevron_right),
                      ],
                    ),
                  ),
                ),
              )),
        ],
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(null),
          child: const Text('Пропустить'),
        ),
      ],
    ),
  );
}

/// Виджет для отображения прогресса анкеты (опционально)
class QuestionnaireProgressIndicator extends StatelessWidget {
  final int currentStep;
  final int totalSteps;

  const QuestionnaireProgressIndicator({
    super.key,
    required this.currentStep,
    required this.totalSteps,
  });

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 8),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.center,
        children: List.generate(
          totalSteps,
          (index) => Container(
            margin: const EdgeInsets.symmetric(horizontal: 4),
            width: 8,
            height: 8,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              color: index < currentStep
                  ? Theme.of(context).primaryColor
                  : Colors.grey.shade300,
            ),
          ),
        ),
      ),
    );
  }
}
