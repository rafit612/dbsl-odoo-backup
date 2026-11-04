import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Which theme the app uses: follow the phone (the default), or always light,
/// or always dark. Chosen in Settings and kept on the phone.
///
/// Until 2026-09-24 the app was light only; the dark theme was already built
/// from the same design tokens (AppTheme.darkTheme) but never switched on.
class ThemeProvider extends ChangeNotifier {
  ThemeProvider() {
    _load();
  }

  static const _key = 'theme_mode';

  ThemeMode _mode = ThemeMode.system;

  ThemeMode get themeMode => _mode;

  /// True when the app is showing dark right now — for the few widgets that
  /// still pick colours by hand. Follows the phone when the mode is system.
  bool get isDarkMode {
    if (_mode == ThemeMode.dark) return true;
    if (_mode == ThemeMode.light) return false;
    return WidgetsBinding.instance.platformDispatcher.platformBrightness ==
        Brightness.dark;
  }

  Future<void> _load() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final saved = prefs.getString(_key);
      final mode = ThemeMode.values.where((m) => m.name == saved).firstOrNull;
      if (mode != null && mode != _mode) {
        _mode = mode;
        notifyListeners();
      }
    } catch (_) {
      // Unreadable preferences: stay on the phone's own setting.
    }
  }

  Future<void> setThemeMode(ThemeMode mode) async {
    if (mode == _mode) return;
    _mode = mode;
    notifyListeners();
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(_key, mode.name);
    } catch (_) {}
  }

  /// Older callers flip between light and dark.
  Future<void> toggleTheme() =>
      setThemeMode(isDarkMode ? ThemeMode.light : ThemeMode.dark);

  Future<void> setDarkMode(bool isDark) =>
      setThemeMode(isDark ? ThemeMode.dark : ThemeMode.light);
}
