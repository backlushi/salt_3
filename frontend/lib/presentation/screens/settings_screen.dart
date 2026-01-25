import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:salt_on_kitchen/presentation/screens/main_screen.dart';
import 'package:salt_on_kitchen/core/providers/questionnaire_provider.dart';
import 'package:salt_on_kitchen/presentation/widgets/questionnaire_dialogs.dart';

class SettingsScreen extends ConsumerWidget {
  const SettingsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final appMode = ref.watch(appModeProvider);
    final isAdvanced = appMode == AppMode.advanced;

    return Scaffold(
      appBar: AppBar(
        title: const Text('Настройки'),
        elevation: 0,
        backgroundColor: Colors.transparent,
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          const Text(
            'РЕЖИМ ПРИЛОЖЕНИЯ',
            style: TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.bold,
              color: Colors.grey,
            ),
          ),
          const SizedBox(height: 8),
          Card(
            child: SwitchListTile(
              secondary: Icon(
                isAdvanced ? Icons.settings : Icons.lightbulb_outline,
                color: Colors.teal,
              ),
              title: Text(isAdvanced ? 'Продвинутый режим' : 'Простой режим'),
              subtitle: Text(
                isAdvanced
                    ? 'Доступ к инвентарю и дополнительным функциям'
                    : 'Только основные функции - Сегодня и Профиль',
                style: const TextStyle(fontSize: 12),
              ),
              value: isAdvanced,
              onChanged: (value) {
                ref.read(appModeProvider.notifier).toggleMode();
                ScaffoldMessenger.of(context).showSnackBar(
                  SnackBar(
                    content: Text(
                      value
                          ? 'Включён продвинутый режим'
                          : 'Включён простой режим',
                    ),
                    duration: const Duration(seconds: 2),
                  ),
                );
              },
            ),
          ),
          const SizedBox(height: 24),
          const Text(
            'ОБЩИЕ',
            style: TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.bold,
              color: Colors.grey,
            ),
          ),
          const SizedBox(height: 8),
          _buildSwitchTile(
            icon: Icons.notifications,
            title: 'Уведомления',
            subtitle: 'Получать напоминания о рецептах',
            value: true,
            onChanged: (value) {
              // TODO: Реализовать переключение уведомлений
            },
          ),
          _buildSwitchTile(
            icon: Icons.dark_mode,
            title: 'Темная тема',
            subtitle: 'Использовать темную цветовую схему',
            value: false,
            onChanged: (value) {
              // TODO: Реализовать переключение темы
            },
          ),
          const SizedBox(height: 24),
          const Text(
            'ИНВЕНТАРЬ',
            style: TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.bold,
              color: Colors.grey,
            ),
          ),
          const SizedBox(height: 8),
          _buildSwitchTile(
            icon: Icons.inventory,
            title: 'Автообновление инвентаря',
            subtitle: 'Автоматически списывать использованные продукты',
            value: true,
            onChanged: (value) {
              // TODO: Реализовать автообновление инвентаря
            },
          ),
          _buildSwitchTile(
            icon: Icons.warning,
            title: 'Уведомления о сроке годности',
            subtitle: 'Предупреждать о истекающих продуктах',
            value: true,
            onChanged: (value) {
              // TODO: Реализовать уведомления о сроке годности
            },
          ),
          const SizedBox(height: 24),
          const Text(
            'РЕЦЕПТЫ',
            style: TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.bold,
              color: Colors.grey,
            ),
          ),
          const SizedBox(height: 8),
          _buildSwitchTile(
            icon: Icons.restaurant,
            title: 'Показывать только доступные рецепты',
            subtitle: 'Скрыть рецепты с недостающими ингредиентами',
            value: false,
            onChanged: (value) {
              // TODO: Реализовать фильтрацию рецептов
            },
          ),
          const SizedBox(height: 24),
          const Text(
            'ДАННЫЕ',
            style: TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.bold,
              color: Colors.grey,
            ),
          ),
          const SizedBox(height: 8),
          Card(
            child: ListTile(
              leading: const Icon(Icons.delete_sweep, color: Colors.orange),
              title: const Text('Очистить кэш'),
              subtitle: const Text('Удалить временные данные'),
              onTap: () {
                // TODO: Реализовать очистку кэша
                ScaffoldMessenger.of(context).showSnackBar(
                  const SnackBar(content: Text('Функция в разработке')),
                );
              },
            ),
          ),
          Card(
            child: ListTile(
              leading: const Icon(Icons.sync, color: Colors.blue),
              title: const Text('Синхронизация'),
              subtitle: const Text('Синхронизировать данные с сервером'),
              onTap: () {
                // TODO: Реализовать синхронизацию
                ScaffoldMessenger.of(context).showSnackBar(
                  const SnackBar(content: Text('Функция в разработке')),
                );
              },
            ),
          ),
          Card(
            child: ListTile(
              leading: const Icon(Icons.backup, color: Colors.green),
              title: const Text('Резервное копирование'),
              subtitle: const Text('Создать резервную копию данных'),
              onTap: () {
                // TODO: Реализовать резервное копирование
                ScaffoldMessenger.of(context).showSnackBar(
                  const SnackBar(content: Text('Функция в разработке')),
                );
              },
            ),
          ),
          const SizedBox(height: 24),
          const Text(
            'ПРОФИЛЬ',
            style: TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.bold,
              color: Colors.grey,
            ),
          ),
          const SizedBox(height: 8),
          Card(
            child: ListTile(
              leading: const Icon(Icons.edit_note, color: Colors.purple),
              title: const Text('Заполнить анкету'),
              subtitle: const Text('Обновить информацию о предпочтениях'),
              onTap: () async {
                // Показать анкету
                final result = await showQuestionnaireSequence(context);

                if (result != null && context.mounted) {
                  // Сохранить результаты
                  await ref.read(questionnaireProvider.notifier).saveQuestionnaire(
                    age: result.age,
                    favoriteStore: result.favoriteStore,
                    deliveryMethod: result.deliveryMethod,
                  );

                  if (context.mounted) {
                    ScaffoldMessenger.of(context).showSnackBar(
                      const SnackBar(
                        content: Text('Данные успешно обновлены'),
                        duration: Duration(seconds: 2),
                      ),
                    );
                  }
                }
              },
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildSwitchTile({
    required IconData icon,
    required String title,
    required String subtitle,
    required bool value,
    required ValueChanged<bool> onChanged,
  }) {
    return Card(
      child: SwitchListTile(
        secondary: Icon(icon, color: Colors.teal),
        title: Text(title),
        subtitle: Text(subtitle, style: const TextStyle(fontSize: 12)),
        value: value,
        onChanged: onChanged,
      ),
    );
  }
}
