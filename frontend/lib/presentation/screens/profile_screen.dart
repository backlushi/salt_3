import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:salt_on_kitchen/core/providers/auth_provider.dart';

class ProfileScreen extends ConsumerStatefulWidget {
  const ProfileScreen({super.key});

  @override
  ConsumerState<ProfileScreen> createState() => _ProfileScreenState();
}

class _ProfileScreenState extends ConsumerState<ProfileScreen> {
  bool _isLoading = false;

  Future<void> _handleLogout() async {
    final shouldLogout = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Выйти из аккаунта?'),
        content: const Text('Вы уверены, что хотите выйти?'),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('Отмена'),
          ),
          ElevatedButton(
            onPressed: () => Navigator.of(context).pop(true),
            style: ElevatedButton.styleFrom(backgroundColor: Colors.red),
            child: const Text('Выйти'),
          ),
        ],
      ),
    );

    if (shouldLogout == true && mounted) {
      setState(() => _isLoading = true);
      await ref.read(authProvider.notifier).logout();
      if (mounted) {
        context.go('/login');
      }
    }
  }

  Future<void> clearCache() async {
    final shouldClear = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Очистить кэш?'),
        content: const Text('Это удалит все временные данные приложения.'),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('Отмена'),
          ),
          ElevatedButton(
            onPressed: () => Navigator.of(context).pop(true),
            style: ElevatedButton.styleFrom(backgroundColor: Colors.orange),
            child: const Text('Очистить'),
          ),
        ],
      ),
    );

    if (shouldClear == true && mounted) {
      // TODO: Реализовать очистку кэша
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Кэш очищен')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Профиль'),
        elevation: 0,
        backgroundColor: Colors.transparent,
      ),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                // Аватар и имя пользователя
                Center(
                  child: Column(
                    children: [
                      CircleAvatar(
                        radius: 50,
                        backgroundColor: Colors.teal[100],
                        child: Icon(
                          Icons.person,
                          size: 60,
                          color: Colors.teal[700],
                        ),
                      ),
                      const SizedBox(height: 16),
                      const Text(
                        'Пользователь',
                        style: TextStyle(
                          fontSize: 24,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        'newuser@example.com',
                        style: TextStyle(
                          fontSize: 14,
                          color: Colors.grey[600],
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 32),

                // Раздел: Мой контент
                const Text(
                  'МОЙ КОНТЕНТ',
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.bold,
                    color: Colors.grey,
                  ),
                ),
                const SizedBox(height: 8),
                _buildMenuTile(
                  icon: Icons.favorite,
                  title: 'Избранные рецепты',
                  subtitle: 'Рецепты, сохраненные в избранное',
                  onTap: () => context.push('/favorites'),
                ),
                _buildMenuTile(
                  icon: Icons.history,
                  title: 'История приготовлений',
                  subtitle: 'Рецепты, которые вы уже готовили',
                  onTap: () => context.push('/history'),
                ),
                _buildMenuTile(
                  icon: Icons.inventory_2,
                  title: 'Мой инвентарь',
                  subtitle: 'Продукты на кухне',
                  onTap: () => context.push('/inventory'),
                ),
                _buildMenuTile(
                  icon: Icons.shopping_cart,
                  title: 'Список покупок',
                  subtitle: 'Продукты для покупки',
                  onTap: () => context.push('/shopping-list'),
                ),
                const SizedBox(height: 24),

                // Раздел: Настройки
                const Text(
                  'НАСТРОЙКИ',
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.bold,
                    color: Colors.grey,
                  ),
                ),
                const SizedBox(height: 8),
                _buildMenuTile(
                  icon: Icons.notifications,
                  title: 'Уведомления',
                  subtitle: 'Управление уведомлениями',
                  onTap: () {
                    ScaffoldMessenger.of(context).showSnackBar(
                      const SnackBar(content: Text('Функция в разработке')),
                    );
                  },
                ),
                _buildMenuTile(
                  icon: Icons.edit_note,
                  title: 'Анкета',
                  subtitle: 'Магазин, доставка, предпочтения',
                  onTap: () => context.push('/settings'),
                ),
                _buildMenuTile(
                  icon: Icons.tune,
                  title: 'Режим приложения',
                  subtitle: 'Пользовательский / Продвинутый',
                  onTap: () => context.push('/settings'),
                ),
                _buildMenuTile(
                  icon: Icons.language,
                  title: 'Язык',
                  subtitle: 'Русский',
                  onTap: () {
                    ScaffoldMessenger.of(context).showSnackBar(
                      const SnackBar(content: Text('Функция в разработке')),
                    );
                  },
                ),
                const SizedBox(height: 24),

                // Раздел: О приложении
                const Text(
                  'О ПРИЛОЖЕНИИ',
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.bold,
                    color: Colors.grey,
                  ),
                ),
                const SizedBox(height: 8),
                _buildMenuTile(
                  icon: Icons.info,
                  title: 'О приложении',
                  subtitle: 'Версия 1.0.0',
                  onTap: () {
                    showAboutDialog(
                      context: context,
                      applicationName: 'Соль на кухне',
                      applicationVersion: '1.0.0',
                      applicationIcon: const Icon(Icons.restaurant_menu, size: 48),
                      children: [
                        const Text('Ваш умный кухонный помощник'),
                      ],
                    );
                  },
                ),
                _buildMenuTile(
                  icon: Icons.help,
                  title: 'Помощь и FAQ',
                  subtitle: 'Часто задаваемые вопросы',
                  onTap: () {
                    ScaffoldMessenger.of(context).showSnackBar(
                      const SnackBar(content: Text('Функция в разработке')),
                    );
                  },
                ),
                _buildMenuTile(
                  icon: Icons.privacy_tip,
                  title: 'Политика конфиденциальности',
                  onTap: () {
                    ScaffoldMessenger.of(context).showSnackBar(
                      const SnackBar(content: Text('Функция в разработке')),
                    );
                  },
                ),
                const SizedBox(height: 32),

                // Кнопка выхода
                ElevatedButton.icon(
                  onPressed: _handleLogout,
                  icon: const Icon(Icons.logout),
                  label: const Text('Выйти из аккаунта'),
                  style: ElevatedButton.styleFrom(
                    backgroundColor: Colors.red,
                    foregroundColor: Colors.white,
                    padding: const EdgeInsets.symmetric(vertical: 14),
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(12),
                    ),
                  ),
                ),
                const SizedBox(height: 32),
              ],
            ),
    );
  }

  Widget _buildMenuTile({
    required IconData icon,
    required String title,
    String? subtitle,
    required VoidCallback onTap,
  }) {
    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: ListTile(
        leading: Icon(icon, color: Colors.teal),
        title: Text(title),
        subtitle: subtitle != null ? Text(subtitle) : null,
        trailing: const Icon(Icons.chevron_right, color: Colors.grey),
        onTap: onTap,
      ),
    );
  }
}
