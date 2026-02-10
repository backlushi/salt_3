import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:shadcn_ui/shadcn_ui.dart';
import 'package:salt_on_kitchen/core/providers/auth_provider.dart';
import 'package:salt_on_kitchen/core/providers/token_service_provider.dart';

class ProfileScreen extends ConsumerStatefulWidget {
  const ProfileScreen({super.key});

  @override
  ConsumerState<ProfileScreen> createState() => _ProfileScreenState();
}

class _ProfileScreenState extends ConsumerState<ProfileScreen> {
  bool _isLoading = false;
  String _userEmail = '';

  @override
  void initState() {
    super.initState();
    _loadUserEmail();
  }

  Future<void> _loadUserEmail() async {
    final email = await ref.read(tokenServiceProvider).getUserEmail();
    if (mounted && email != null) {
      setState(() => _userEmail = email);
    }
  }

  Future<void> _handleLogout() async {
    final shadTheme = ShadTheme.of(context);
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
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Кэш очищен')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final shadTheme = ShadTheme.of(context);

    return Scaffold(
      backgroundColor: shadTheme.colorScheme.background,
      appBar: AppBar(
        title: Text('Профиль', style: shadTheme.textTheme.h4),
        elevation: 0,
        backgroundColor: Colors.transparent,
      ),
      body: _isLoading
          ? Center(child: CircularProgressIndicator(color: shadTheme.colorScheme.primary))
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                // Аватар и имя пользователя
                Center(
                  child: Column(
                    children: [
                      ShadAvatar(
                        'https://ui-avatars.com/api/?name=User&background=0D9488&color=fff&size=100',
                        size: const Size(80, 80),
                        placeholder: Icon(Icons.person, size: 40, color: shadTheme.colorScheme.primaryForeground),
                      ),
                      const SizedBox(height: 16),
                      Text('Пользователь', style: shadTheme.textTheme.h3),
                      const SizedBox(height: 4),
                      Text(
                        _userEmail.isNotEmpty ? _userEmail : 'Загрузка...',
                        style: shadTheme.textTheme.muted,
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 28),

                // Раздел: Мой контент
                Text('МОЙ КОНТЕНТ', style: shadTheme.textTheme.muted.copyWith(fontSize: 12, fontWeight: FontWeight.w600)),
                const SizedBox(height: 8),
                ShadTooltip(
                  builder: (context) => const Text('Рецепты, сохраненные в избранное'),
                  child: _buildMenuCard(shadTheme, Icons.favorite, 'Избранные рецепты', 'Ваши любимые рецепты', () => context.push('/favorites')),
                ),
                ShadTooltip(
                  builder: (context) => const Text('Рецепты, которые вы уже готовили'),
                  child: _buildMenuCard(shadTheme, Icons.history, 'История приготовлений', 'Что вы уже готовили', () => context.push('/history')),
                ),
                ShadTooltip(
                  builder: (context) => const Text('Все продукты, которые есть на вашей кухне'),
                  child: _buildMenuCard(shadTheme, Icons.inventory_2, 'Мой инвентарь', 'Продукты на кухне', () => context.push('/inventory')),
                ),
                ShadTooltip(
                  builder: (context) => const Text('Создайте список и поделитесь через мессенджер'),
                  child: _buildMenuCard(shadTheme, Icons.shopping_cart, 'Список покупок', 'Продукты для покупки', () => context.push('/shopping-list')),
                ),
                const SizedBox(height: 20),

                // Раздел: Настройки
                Text('НАСТРОЙКИ', style: shadTheme.textTheme.muted.copyWith(fontSize: 12, fontWeight: FontWeight.w600)),
                const SizedBox(height: 8),
                _buildMenuCard(shadTheme, Icons.notifications, 'Уведомления', 'Управление уведомлениями', () {
                  ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Функция в разработке')));
                }),
                _buildMenuCard(shadTheme, Icons.edit_note, 'Анкета', 'Магазин, доставка, предпочтения', () => context.push('/settings')),
                _buildMenuCard(shadTheme, Icons.tune, 'Режим приложения', 'Пользовательский / Продвинутый', () => context.push('/settings')),
                const SizedBox(height: 20),

                // Раздел: О приложении
                Text('О ПРИЛОЖЕНИИ', style: shadTheme.textTheme.muted.copyWith(fontSize: 12, fontWeight: FontWeight.w600)),
                const SizedBox(height: 8),
                _buildMenuCard(shadTheme, Icons.info, 'О приложении', 'Версия 1.0.0', () {
                  showAboutDialog(
                    context: context,
                    applicationName: 'Соль на кухне',
                    applicationVersion: '1.0.0',
                    applicationIcon: const Icon(Icons.restaurant_menu, size: 48),
                    children: [const Text('Ваш умный кухонный помощник')],
                  );
                }),
                _buildMenuCard(shadTheme, Icons.help, 'Помощь и FAQ', 'Часто задаваемые вопросы', () {
                  ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Функция в разработке')));
                }),
                const SizedBox(height: 24),

                // Кнопка выхода
                ShadButton.destructive(
                  onPressed: _handleLogout,
                  size: ShadButtonSize.lg,
                  leading: const Padding(
                    padding: EdgeInsets.only(right: 8),
                    child: Icon(Icons.logout, size: 18),
                  ),
                  child: const Text('Выйти из аккаунта'),
                ),
                const SizedBox(height: 32),
              ],
            ),
    );
  }

  Widget _buildMenuCard(ShadThemeData shadTheme, IconData icon, String title, String subtitle, VoidCallback onTap) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: ShadCard(
        padding: EdgeInsets.zero,
        child: ListTile(
          leading: Icon(icon, color: shadTheme.colorScheme.primary),
          title: Text(title, style: shadTheme.textTheme.small.copyWith(fontWeight: FontWeight.w500)),
          subtitle: Text(subtitle, style: shadTheme.textTheme.muted.copyWith(fontSize: 12)),
          trailing: Icon(Icons.chevron_right, color: shadTheme.colorScheme.mutedForeground, size: 20),
          onTap: onTap,
        ),
      ),
    );
  }
}
