import 'dart:convert';

import 'package:collection/collection.dart';
import 'package:flutter/foundation.dart';
import 'package:google_mlkit_translation/google_mlkit_translation.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Handles app-wide UI translation using the MLKit on-device translator.
///
/// Ported from mobo_attendance's CommonWidgets/core/providers/language_provider.dart
/// — the whole capability was missing in the mobo_employee base this app is built
/// on. Adapted to use `SharedPreferences` directly instead of that app's
/// `SettingsStorageService` wrapper, since kormi_hr has no equivalent wrapper and
/// every other provider here already talks to SharedPreferences directly.
///
/// Features:
/// - On-device translation (no internet required after the model downloads once)
/// - In-memory + persisted cache, one cache per target language
/// - Bulk preload support so a screen's static labels translate together
///
/// Default language is English, and English never goes through the translator —
/// `translate`/`getCached` both short-circuit to the original text.
class LanguageProvider with ChangeNotifier {
  OnDeviceTranslator? _translator;
  final _modelManager = OnDeviceTranslatorModelManager();

  String _currentCode = 'en';
  bool _isInitializing = false;
  final Map<String, String> _cache = {};

  String get currentCode => _currentCode;
  bool get isInitializing => _isInitializing;

  /// Converts a language code (e.g. 'en', 'ar', 'hi') to MLKit's
  /// [TranslateLanguage] enum, falling back to English if unsupported.
  TranslateLanguage _codeToTranslateLanguageOrEnglish(String code) {
    final langCode = code.split('_').first;
    final lang = TranslateLanguage.values.firstWhereOrNull(
      (lang) => lang.bcpCode == langCode,
    );
    return lang ?? TranslateLanguage.english;
  }

  /// Translates and caches every string in [texts] that isn't cached yet.
  /// Useful right before showing a screen full of static labels.
  Future<void> preload(List<String> texts) async {
    if (_translator == null) return;
    bool changed = false;
    for (final text in texts) {
      if (!_cache.containsKey(text)) {
        final translated = await _translator!.translateText(text);
        _cache[text] = translated;
        changed = true;
      }
    }
    if (changed) await _saveLocalCache();
  }

  /// Returns the cached translation for [key], or [key] itself if there is
  /// none yet — never returns null, so callers can render it directly.
  String getCached(String key) {
    final v = _cache[key];
    if (v == null || v.trim().isEmpty) return key;
    return v;
  }

  /// Switches the active target language, downloading its on-device model
  /// first if needed, and loads that language's persisted cache.
  Future<bool> initializeTranslator(String targetCode) async {
    if (targetCode == _currentCode) return true;

    _isInitializing = true;
    notifyListeners();

    final targetLang = _codeToTranslateLanguageOrEnglish(targetCode);

    final isDownloaded = await _modelManager.isModelDownloaded(
      targetLang.bcpCode,
    );
    if (!isDownloaded) {
      await _modelManager.downloadModel(targetLang.bcpCode);
    }

    await _translator?.close();
    _translator = OnDeviceTranslator(
      sourceLanguage: TranslateLanguage.english,
      targetLanguage: targetLang,
    );

    _currentCode = targetLang == TranslateLanguage.english
        ? 'en'
        : targetLang.bcpCode;
    await _loadLocalCache();
    _isInitializing = false;
    notifyListeners();
    return true;
  }

  /// Translates [english], using the cache when possible. Returns the
  /// original text unchanged when the current language is English, the
  /// translator isn't ready, or translation fails for any reason.
  Future<String> translate(String english) async {
    if (_currentCode == 'en' || _translator == null) return english;
    if (_cache.containsKey(english)) return _cache[english]!;

    try {
      final result = await _translator!.translateText(english);
      _cache[english] = result;
      await _saveLocalCache();
      return result;
    } catch (_) {
      return english;
    }
  }

  /// Clears the current language's cache, in memory and on disk.
  Future<void> clearCache() async {
    _cache.clear();
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(_cacheKey(_currentCode));
  }

  @override
  void dispose() {
    _translator?.close();
    super.dispose();
  }

  static String _cacheKey(String code) => 'translation_cache_$code';

  Future<void> _loadLocalCache() async {
    final prefs = await SharedPreferences.getInstance();
    final raw = prefs.getString(_cacheKey(_currentCode));
    _cache.clear();
    if (raw != null) {
      final decoded = jsonDecode(raw) as Map<String, dynamic>;
      _cache.addAll(decoded.map((k, v) => MapEntry(k, v.toString())));
    }
  }

  Future<void> _saveLocalCache() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_cacheKey(_currentCode), jsonEncode(_cache));
  }
}
