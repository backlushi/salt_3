import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:shadcn_ui/shadcn_ui.dart';
import 'package:salt_on_kitchen/core/providers/auth_provider.dart';

class RegisterPage extends ConsumerStatefulWidget {
  const RegisterPage({super.key});

  @override
  ConsumerState<RegisterPage> createState() => _RegisterPageState();
}

class _RegisterPageState extends ConsumerState<RegisterPage> {
  final _formKey = GlobalKey<FormState>();
  final _emailController = TextEditingController();
  final _passwordController = TextEditingController();
  final _confirmPasswordController = TextEditingController();
  bool _isLoading = false;
  bool _obscurePassword = true;
  bool _obscureConfirmPassword = true;

  @override
  void dispose() {
    _emailController.dispose();
    _passwordController.dispose();
    _confirmPasswordController.dispose();
    super.dispose();
  }

  String? _validateEmail(String? value) {
    if (value == null || value.isEmpty) return 'Введите email';
    if (!RegExp(r'^[\w-\.]+@([\w-]+\.)+[\w-]{2,4}$').hasMatch(value)) {
      return 'Введите корректный email';
    }
    return null;
  }

  String? _validatePassword(String? value) {
    if (value == null || value.isEmpty) return 'Введите пароль';
    if (value.length < 6) return 'Пароль должен быть не менее 6 символов';
    return null;
  }

  String? _validateConfirmPassword(String? value) {
    if (value == null || value.isEmpty) return 'Подтвердите пароль';
    if (value != _passwordController.text) return 'Пароли не совпадают';
    return null;
  }

  Future<void> _handleRegister() async {
    if (!_formKey.currentState!.validate()) return;

    final email = _emailController.text.trim();
    final password = _passwordController.text.trim();

    setState(() => _isLoading = true);

    await ref.read(authProvider.notifier).register(email, password);

    if (!mounted) return;

    final authState = ref.read(authProvider);

    if (authState.isAuthenticated) {
      context.go('/');
    } else if (authState.error != null) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(authState.error!), backgroundColor: Colors.red),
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
                  // Tagline
                  Padding(
                    padding: const EdgeInsets.only(bottom: 20),
                    child: Text(
                      'Мы решаем вопрос ужина за тебя —\nс тем, что уже есть дома',
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        fontSize: 15,
                        color: Colors.white.withValues(alpha: 0.9),
                        height: 1.4,
                      ),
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
                      // Back button
                      Align(
                        alignment: Alignment.centerLeft,
                        child: ShadButton.ghost(
                          onPressed: () => context.pop(),
                          child: const Icon(Icons.arrow_back, size: 20),
                        ),
                      ),
                      Icon(
                        Icons.person_add,
                        size: 48,
                        color: shadTheme.colorScheme.primary,
                      ),
                      const SizedBox(height: 8),
                      Text(
                        'Регистрация',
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
                      const SizedBox(height: 16),

                      // Confirm password
                      Text('Подтвердите пароль', style: shadTheme.textTheme.small),
                      const SizedBox(height: 6),
                      ShadInput(
                        controller: _confirmPasswordController,
                        placeholder: const Text('Повторите пароль'),
                        obscureText: _obscureConfirmPassword,
                        leading: Padding(
                          padding: const EdgeInsets.only(right: 8),
                          child: Icon(Icons.lock_outline, size: 18, color: shadTheme.colorScheme.mutedForeground),
                        ),
                        trailing: GestureDetector(
                          onTap: () => setState(() => _obscureConfirmPassword = !_obscureConfirmPassword),
                          child: Padding(
                            padding: const EdgeInsets.only(left: 8),
                            child: Icon(
                              _obscureConfirmPassword ? Icons.visibility_off_outlined : Icons.visibility_outlined,
                              size: 18,
                              color: shadTheme.colorScheme.mutedForeground,
                            ),
                          ),
                        ),
                      ),
                      const SizedBox(height: 24),

                      // Register button
                      ShadButton(
                        onPressed: _isLoading ? null : _handleRegister,
                        size: ShadButtonSize.lg,
                        child: _isLoading
                            ? const SizedBox(
                                height: 18,
                                width: 18,
                                child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                              )
                            : const Text('Зарегистрироваться'),
                      ),
                      const SizedBox(height: 16),

                      // Login link
                      Row(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Text('Уже есть аккаунт? ', style: shadTheme.textTheme.muted),
                          ShadButton.link(
                            onPressed: () => context.pop(),
                            child: const Text('Войти'),
                          ),
                        ],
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
