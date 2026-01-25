import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_dotenv/flutter_dotenv.dart';
import 'package:timezone/data/latest.dart' as tz;
import 'package:firebase_core/firebase_core.dart';
import 'package:intl/date_symbol_data_local.dart';
import 'router/app_router.dart';
import 'package:flutter_localizations/flutter_localizations.dart';

final navigatorKeyProvider = Provider<GlobalKey<NavigatorState>>((ref) => GlobalKey<NavigatorState>());

// Firebase initialization status - shared across app
final firebaseInitializedProvider = StateProvider<bool>((ref) => false);

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();

  // Initialize Firebase BEFORE runApp - required for analytics to work
  bool firebaseReady = false;
  try {
    await Firebase.initializeApp();
    firebaseReady = true;
    debugPrint('[Main] Firebase initialized successfully');
  } catch (e) {
    debugPrint('[Main] Firebase init failed: $e');
  }

  // Initialize other services (non-blocking)
  _initializeServicesInBackground();

  runApp(
    ProviderScope(
      overrides: [
        // Set Firebase status
        firebaseInitializedProvider.overrideWith((ref) => firebaseReady),
      ],
      child: const MyApp(),
    ),
  );
}

// Non-critical initialization in background
Future<void> _initializeServicesInBackground() async {
  // Load .env
  try {
    await dotenv.load(fileName: '.env');
  } catch (e) {
    debugPrint('[Main] .env not loaded: $e');
    dotenv.env['API_BASE_URL'] = 'http://10.0.2.2:8000';
  }

  // Timezone init
  tz.initializeTimeZones();

  // Russian date formatting
  try {
    await initializeDateFormatting('ru', null);
  } catch (e) {
    debugPrint('[Main] Date formatting init failed: $e');
  }
}

class MyApp extends ConsumerWidget {
  const MyApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final router = ref.watch(appRouterProvider);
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
        primarySwatch: Colors.teal,
        useMaterial3: true,
      ),
      darkTheme: ThemeData(
        brightness: Brightness.dark,
        useMaterial3: true,
      ),
      themeMode: ThemeMode.system,
      routerConfig: router,
      debugShowCheckedModeBanner: false,
    );
  }
}
