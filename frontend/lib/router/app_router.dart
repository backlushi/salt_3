import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:salt_on_kitchen/presentation/screens/login_page.dart';
import 'package:salt_on_kitchen/presentation/screens/register_page.dart';
import 'package:salt_on_kitchen/presentation/screens/main_screen.dart';
import 'package:salt_on_kitchen/presentation/screens/profile_screen.dart';
import 'package:salt_on_kitchen/presentation/screens/recipe_detail_screen.dart';
import 'package:salt_on_kitchen/presentation/screens/add_product_screen.dart';
import 'package:salt_on_kitchen/presentation/screens/today_screen_improved.dart';
import 'package:salt_on_kitchen/presentation/screens/history_screen.dart';
import 'package:salt_on_kitchen/presentation/screens/favorites_screen.dart';
import 'package:salt_on_kitchen/presentation/screens/kitchen_screen_improved.dart';
import 'package:salt_on_kitchen/presentation/screens/inventory_screen.dart';
import 'package:salt_on_kitchen/presentation/screens/settings_screen.dart';
import 'package:salt_on_kitchen/presentation/screens/shopping_list_screen.dart';
import 'package:salt_on_kitchen/main.dart';
import 'package:salt_on_kitchen/core/providers/auth_state_notifier_provider.dart';
import 'package:salt_on_kitchen/core/providers/analytics_provider.dart';

final appRouterProvider = Provider<GoRouter>((ref) {
  final navigatorKey = ref.read(navigatorKeyProvider);
  final authStateNotifier = ref.read(authStateNotifierProvider);
  final analyticsService = ref.read(analyticsServiceProvider);

  // Get analytics observer (may be null if Firebase not initialized)
  final analyticsObserver = analyticsService.getAnalyticsObserver();

  return GoRouter(
    navigatorKey: navigatorKey,
    initialLocation: '/',
    debugLogDiagnostics: false,
    refreshListenable: authStateNotifier,
    observers: analyticsObserver != null ? [analyticsObserver] : [],
    routes: [
      GoRoute(
        path: '/login',
        name: 'login',
        builder: (context, state) => const LoginPage(),
      ),
      GoRoute(
        path: '/register',
        name: 'register',
        builder: (context, state) => const RegisterPage(),
      ),
      GoRoute(
        path: '/',
        name: 'main',
        builder: (context, state) => const MainScreen(),
      ),
      GoRoute(
        path: '/today',
        name: 'today',
        builder: (context, state) => const TodayScreenImproved(),
      ),
      GoRoute(
        path: '/kitchen',
        name: 'kitchen',
        builder: (context, state) => const KitchenScreenImproved(),
      ),
      GoRoute(
        path: '/inventory',
        name: 'inventory',
        builder: (context, state) => const InventoryScreen(),
      ),
      GoRoute(
        path: '/settings',
        name: 'settings',
        builder: (context, state) => const SettingsScreen(),
      ),
      GoRoute(
        path: '/profile',
        name: 'profile',
        builder: (context, state) => const ProfileScreen(),
      ),
      GoRoute(
        path: '/recipe/:id',
        name: 'recipe-detail',
        builder: (context, state) {
          final id = state.pathParameters['id']!;
          return RecipeDetailScreen(recipeId: id);
        },
      ),
      GoRoute(
        path: '/add-product',
        name: 'add-product',
        builder: (context, state) => const AddProductScreen(),
      ),
      GoRoute(
        path: '/history',
        name: 'history',
        builder: (context, state) => const HistoryScreen(),
      ),
      GoRoute(
        path: '/favorites',
        name: 'favorites',
        builder: (context, state) => const FavoritesScreen(),
      ),
      GoRoute(
        path: '/shopping-list',
        name: 'shopping-list',
        builder: (context, state) => const ShoppingListScreen(),
      ),
    ],
    redirect: (context, state) {
      final isLoginRoute = state.matchedLocation == '/login';
      final isRegisterRoute = state.matchedLocation == '/register';
      final isAuthenticated = authStateNotifier.isAuthenticated;

      // If on login or register page, don't redirect
      if (isLoginRoute || isRegisterRoute) {
        return null;
      }

      // If not authenticated, redirect to login
      if (!isAuthenticated) {
        return '/login';
      }

      return null;
    },
  );
});
