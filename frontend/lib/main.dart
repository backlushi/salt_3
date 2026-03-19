import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_dotenv/flutter_dotenv.dart';
import 'package:timezone/data/latest.dart' as tz;
import 'package:firebase_core/firebase_core.dart';
import 'package:intl/date_symbol_data_local.dart';
import 'package:shadcn_ui/shadcn_ui.dart';
import 'router/app_router.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:salt_on_kitchen/core/providers/token_service_provider.dart';
import 'package:salt_on_kitchen/core/providers/auth_state_notifier_provider.dart';

final navigatorKeyProvider = Provider<GlobalKey<NavigatorState>>((ref) => GlobalKey<NavigatorState>());

// Firebase initialization status - shared across app
final firebaseInitializedProvider = StateProvider<bool>((ref) => false);

// FIXED: Global container created BEFORE runApp - survives app resume
late final ProviderContainer _container;
late final TokenService _tokenService;

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();

  // 1. Load .env FIRST (blocking) - need API_BASE_URL for all requests
  try {
    await dotenv.load(fileName: '.env');
    debugPrint('[Main] .env loaded: ${dotenv.env['API_BASE_URL']}');
  } catch (e) {
    debugPrint('[Main] .env not loaded: $e');
    dotenv.env['API_BASE_URL'] = 'http://185.73.126.238';
  }

  // 2. Initialize TokenService BEFORE creating container
  _tokenService = TokenService();
  await _tokenService.initialize();
  debugPrint('[Main] TokenService initialized, hasToken: ${_tokenService.hasToken}');

  // 3. Initialize Firebase (non-blocking for app start, but needed for analytics)
  bool firebaseReady = false;
  try {
    await Firebase.initializeApp();
    firebaseReady = true;
    debugPrint('[Main] Firebase initialized successfully');
  } catch (e) {
    debugPrint('[Main] Firebase init failed: $e');
  }

  // 4. Initialize timezone and date formatting
  tz.initializeTimeZones();
  try {
    await initializeDateFormatting('ru', null);
  } catch (e) {
    debugPrint('[Main] Date formatting init failed: $e');
  }

  // 5. Create ProviderContainer with overrides BEFORE runApp
  // This container survives app lifecycle and won't be recreated on resume
  _container = ProviderContainer(
    overrides: [
      firebaseInitializedProvider.overrideWith((ref) => firebaseReady),
      tokenServiceProvider.overrideWithValue(_tokenService),
    ],
  );

  // 6. Pre-warm AuthStateNotifier to ensure sync state
  final authNotifier = _container.read(authStateNotifierProvider);
  debugPrint('[Main] AuthNotifier ready, isAuthenticated: ${authNotifier.isAuthenticated}');

  runApp(
    // UncontrolledProviderScope uses pre-created container
    // This prevents provider recreation on app resume
    UncontrolledProviderScope(
      container: _container,
      child: const MyApp(),
    ),
  );
}

class MyApp extends ConsumerWidget {
  const MyApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final router = ref.watch(appRouterProvider);
    return ShadApp.custom(
      themeMode: ThemeMode.system,
      theme: ShadThemeData(
        brightness: Brightness.light,
        colorScheme: const ShadZincColorScheme.light(),
      ),
      darkTheme: ShadThemeData(
        brightness: Brightness.dark,
        colorScheme: const ShadZincColorScheme.dark(),
      ),
      appBuilder: (context) {
        return MaterialApp.router(
          title: 'Соль на кухне',
          locale: const Locale('ru', 'RU'),
          supportedLocales: const [
            Locale('ru', 'RU'),
            Locale('en', 'US'),
          ],
          localizationsDelegates: const [
            GlobalMaterialLocalizations.delegate,
            GlobalCupertinoLocalizations.delegate,
            GlobalWidgetsLocalizations.delegate,
          ],
          theme: ThemeData(
            colorScheme: ColorScheme.fromSeed(
              // Тёплый терракот — аппетитный, кухонный
              seedColor: const Color(0xFFE8642C),
              brightness: Brightness.light,
            ),
            useMaterial3: true,
          ),
          darkTheme: ThemeData(
            colorScheme: ColorScheme.fromSeed(
              seedColor: const Color(0xFFE8642C),
              brightness: Brightness.dark,
            ),
            useMaterial3: true,
          ),
          themeMode: ThemeMode.system,
          routerConfig: router,
          debugShowCheckedModeBanner: false,
          builder: (context, child) {
            return ShadAppBuilder(child: child!);
          },
        );
      },
    );
  }
}
