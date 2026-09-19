import 'package:flutter/material.dart';

/// kormiDotHRM uses the light theme only — the owner's decision (2026-09-11):
/// the redesign is built and checked in light, and a dark theme is not
/// offered. The API is kept so existing callers keep compiling; a stored
/// "darkMode" preference from older builds is ignored.
class ThemeProvider extends ChangeNotifier {
  bool get isDarkMode => false;
  ThemeMode get themeMode => ThemeMode.light;

  Future<void> toggleTheme() async {}

  Future<void> setDarkMode(bool isDark) async {}
}
