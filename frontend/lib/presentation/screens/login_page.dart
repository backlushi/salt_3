import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:shadcn_ui/shadcn_ui.dart';
import 'package:salt_on_kitchen/core/providers/auth_provider.dart';

class LoginPage extends ConsumerStatefulWidget {
  const LoginPage({super.key});

  @override
  ConsumerState<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends ConsumerState<LoginPage> {
  final _formKey = GlobalKey<FormState>();
  final _emailController = TextEditingController();
  final _passwordController = TextEditingController();
  bool _isLoading = false;
  bool _obscurePassword = true;

  @override
  void dispose() {
    _emailController.dispose();
    _passwordController.dispose();
    super.dispose();
  }

  Future<void> _handleLogin() async {
    if (!_formKey.currentState!.validate()) {
      return;
    }

    final email = _emailController.text.trim();
    final password = _passwordController.text.trim();

    if (!RegExp(r'^[\w-\.]+@([\w-]+\.)+[\w-]{2,4}$').hasMatch(email)) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Неверный формат email')),
      );
      return;
    }

    setState(() => _isLoading = true);

    await ref.read(authProvider.notifier).login(email, password);

    if (!mounted) return;

    final authState = ref.read(authProvider);

    if (authState.isAuthenticated) {
      context.go('/');
    } else if (authState.error != null) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(authState.error!),
          backgroundColor: Colors.red,
        ),
      );
    }

    setState(() => _isLoading = false);
  }

  @override
  Widget build(BuildContext context) {
    final shadTheme = ShadTheme.of(context);

    return Scaffold(
      body: Container(
        decoration: BoxDecoration(
          gradient: LinearGradient(
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
            colors: [
              shadTheme.colorScheme.primary.withOpacity(0.8),
              shadTheme.colorScheme.primary,
            ],
          ),
        ),
        child: SafeArea(
          child: Center(
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(24.0),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  // Tagline above card
                  Padding(
                    padding: const EdgeInsets.only(bottom: 20),
                    child: Column(
                      children: [
                        Text(
                          'Соль на кухне',
                          textAlign: TextAlign.center,
                          style: shadTheme.textTheme.h2.copyWith(
                            color: Colors.white,
                            fontWeight: FontWeight.bold,
                          ),
                        ),
                        const SizedBox(height: 8),
                        Text(
                          'Мы решаем вопрос ужина за тебя —\nс тем, что уже есть дома',
                          textAlign: TextAlign.center,
                          style: TextStyle(
                            fontSize: 16,
                            color: Colors.white.withValues(alpha: 0.9),
                            height: 1.4,
                          ),
                        ),
                      ],
                    ),
                  ),
                  ShadCard(
                padding: const EdgeInsets.all(28),
                child: Form(
                  key: _formKey,
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      // Logo
                      Icon(
                        Icons.restaurant_menu,
                        size: 48,
                        color: shadTheme.colorScheme.primary,
                      ),
                      const SizedBox(height: 8),
                      Text(
                        'Вход в аккаунт',
                        textAlign: TextAlign.center,
                        style: shadTheme.textTheme.h4.copyWith(
                          color: shadTheme.colorScheme.primary,
                        ),
                      ),
                      const SizedBox(height: 24),

                      // Email
                      Text('Email', style: shadTheme.textTheme.small),
                      const SizedBox(height: 6),
                      ShadInput(
                        controller: _emailController,
                        placeholder: const Text('you@example.com'),
                        keyboardType: TextInputType.emailAddress,
                        leading: Padding(
                          padding: const EdgeInsets.only(right: 8),
                          child: Icon(Icons.email_outlined, size: 18, color: shadTheme.colorScheme.mutedForeground),
                        ),
                      ),
                      const SizedBox(height: 16),

                      // Password
                      Text('Пароль', style: shadTheme.textTheme.small),
                      const SizedBox(height: 6),
                      ShadInput(
                        controller: _passwordController,
                        placeholder: const Text('Минимум 6 символов'),
                        obscureText: _obscurePassword,
                        leading: Padding(
                          padding: const EdgeInsets.only(right: 8),
                          child: Icon(Icons.lock_outline, size: 18, color: shadTheme.colorScheme.mutedForeground),
                        ),
                        trailing: GestureDetector(
                          onTap: () => setState(() => _obscurePassword = !_obscurePassword),
                          child: Padding(
                            padding: const EdgeInsets.only(left: 8),
                            child: Icon(
                              _obscurePassword ? Icons.visibility_off_outlined : Icons.visibility_outlined,
                              size: 18,
                              color: shadTheme.colorScheme.mutedForeground,
                            ),
                          ),
                        ),
                      ),
                      const SizedBox(height: 24),

                      // Login button
                      ShadButton(
                        onPressed: _isLoading ? null : _handleLogin,
                        size: ShadButtonSize.lg,
                        child: _isLoading
                            ? const SizedBox(
                                height: 18,
                                width: 18,
                                child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                              )
                            : const Text('Войти'),
                      ),
                      const SizedBox(height: 16),

                      // Register link
                      Row(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Text(
                            'Нет аккаунта? ',
                            style: shadTheme.textTheme.muted,
                          ),
                          ShadButton.link(
                            onPressed: () => context.push('/register'),
                            child: const Text('Зарегистрироваться'),
                          ),
                        ],
                      ),

                      const SizedBox(height: 16),
                      Divider(color: shadTheme.colorScheme.border),
                      const SizedBox(height: 12),

                      // Test credentials
                      ShadBadge.outline(
                        child: const Text('Тестовый аккаунт'),
                      ),
                      const SizedBox(height: 8),
                      Text(
                        'Email: newuser@example.com\nПароль: password123',
                        textAlign: TextAlign.center,
                        style: shadTheme.textTheme.muted.copyWith(fontSize: 12),
                      ),
                    ],
                  ),
                ),
              ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
