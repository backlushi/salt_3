import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:salt_on_kitchen/presentation/screens/recipes_screen.dart';
import 'package:salt_on_kitchen/presentation/screens/today_screen_improved.dart';
import 'package:salt_on_kitchen/presentation/screens/profile_screen.dart';
import 'package:salt_on_kitchen/core/providers/questionnaire_provider.dart';
import 'package:salt_on_kitchen/core/providers/analytics_provider.dart';
import 'package:salt_on_kitchen/presentation/widgets/questionnaire_dialogs.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Provider для режима приложения (простой/продвинутый)
/// В простом режиме: только "Сегодня" и "Профиль"
/// В продвинутом: добавляется "Кухня" (инвентарь)
final appModeProvider = StateNotifierProvider<AppModeNotifier, AppMode>((ref) {
  return AppModeNotifier();
});

enum AppMode { simple, advanced }

class AppModeNotifier extends StateNotifier<AppMode> {
  AppModeNotifier() : super(AppMode.simple) {
    _loadMode();
  }

  Future<void> _loadMode() async {
    final prefs = await SharedPreferences.getInstance();
    final mode = prefs.getString('app_mode') ?? 'simple';
    state = mode == 'advanced' ? AppMode.advanced : AppMode.simple;
  }

  Future<void> setMode(AppMode mode) async {
    state = mode;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('app_mode', mode == AppMode.advanced ? 'advanced' : 'simple');
  }

  Future<void> toggleMode() async {
    await setMode(state == AppMode.simple ? AppMode.advanced : AppMode.simple);
  }
}

/// Главный экран приложения с Bottom Navigation Bar
/// ТЗ: В простом режиме - 2 вкладки (Сегодня, Профиль)
/// В продвинутом - 3 вкладки (Сегодня, Кухня, Профиль)
class MainScreen extends ConsumerStatefulWidget {
  const MainScreen({super.key});

  @override
  ConsumerState<MainScreen> createState() => _MainScreenState();
}

class _MainScreenState extends ConsumerState<MainScreen> {
  int _currentIndex = 0;
  bool _questionnaireShown = false;

  @override
  void initState() {
    super.initState();
    // Показать анкету после первого рендера, если она ещё не была показана
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _checkAndShowQuestionnaire();
    });
  }

  /// Проверить и показать анкету, если пользователь её ещё не заполнял
  // FIXED: Made shouldShowQuestionnaire async and added dismiss handling
  Future<void> _checkAndShowQuestionnaire() async {
    if (_questionnaireShown) return;

    final questionnaireNotifier = ref.read(questionnaireProvider.notifier);
    // FIXED: await the async shouldShowQuestionnaire
    if (await questionnaireNotifier.shouldShowQuestionnaire()) {
      _questionnaireShown = true;

      // Firebase Analytics: начало анкеты
      final analytics = ref.read(analyticsServiceProvider);
      await analytics.logStartQuestionnaire();

      // Показать последовательность диалогов анкеты
      if (!mounted) return;
      final result = await showQuestionnaireSequence(context);

      if (result != null && mounted) {
        // Сохранить результаты анкеты
        await questionnaireNotifier.saveQuestionnaire(
          age: result.age,
          favoriteStore: result.favoriteStore,
          deliveryMethod: result.deliveryMethod,
        );

        // Firebase Analytics: завершение анкеты
        await analytics.logCompleteQuestionnaire(
          age: result.age,
          favoriteStore: result.favoriteStore,
          deliveryMethod: result.deliveryMethod,
        );

        // Показать уведомление об успешном сохранении
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(
              content: Text('Спасибо! Теперь мы сможем лучше подбирать рецепты для вас'),
              duration: Duration(seconds: 3),
            ),
          );
        }
      } else if (mounted) {
        // FIXED: User dismissed questionnaire - save dismiss date
        await questionnaireNotifier.dismissQuestionnaire();
      }
    }
  }

  @override
  Widget build(BuildContext context) {

    // 3 вкладки: Рецепты, Сегодня, Профиль
    final screens = const [
      RecipesScreen(),
      TodayScreenImproved(),
      ProfileScreen(),
    ];

    final destinations = const [
      NavigationDestination(
        icon: Icon(Icons.restaurant_menu_outlined),
        selectedIcon: Icon(Icons.restaurant_menu),
        label: 'Рецепты',
      ),
      NavigationDestination(
        icon: Icon(Icons.today_outlined),
        selectedIcon: Icon(Icons.today),
        label: 'Сегодня',
      ),
      NavigationDestination(
        icon: Icon(Icons.person_outline),
        selectedIcon: Icon(Icons.person),
        label: 'Профиль',
      ),
    ];

    // Сброс индекса если вышел за границы
    if (_currentIndex >= screens.length) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        setState(() => _currentIndex = 0);
      });
    }

    return Scaffold(
      body: IndexedStack(
        index: _currentIndex,
        children: screens,
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _currentIndex,
        onDestinationSelected: (int index) {
          setState(() {
            _currentIndex = index;
          });
        },
        destinations: destinations,
      ),
    );
  }
}
