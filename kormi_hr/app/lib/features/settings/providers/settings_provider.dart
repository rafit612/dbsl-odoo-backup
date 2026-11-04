import 'dart:convert';
import 'package:material_ui/material_ui.dart';
import 'package:kormi_hr/core/services/odoo_session_manager.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:kormi_hr/core/services/odoo_metadata_service.dart';
import 'package:kormi_hr/core/services/offline_cache.dart';
import 'package:kormi_hr/core/services/rpc_memo.dart';

class SettingsProvider extends ChangeNotifier {
  bool _isLoading = false;
  String? _error;

  /// Loading states for Language & Region
  bool _isLoadingLanguages = false;
  bool _isLoadingCurrencies = false;
  bool _isLoadingTimezones = false;

  /// Current settings
  bool _isDarkMode = false;
  bool _enableNotifications = true;
  bool _reduceMotion = false;
  double _cacheSize = 0.0;

  /// Language & Region data
  List<Map<String, dynamic>> _availableLanguages = [];
  List<Map<String, dynamic>> _availableCurrencies = [];
  List<Map<String, dynamic>> _availableTimezones = [];

  DateTime? _languagesUpdatedAt;
  DateTime? _currenciesUpdatedAt;
  DateTime? _timezonesUpdatedAt;

  String _selectedLanguage = 'en_US';
  // Currency and timezone are Odoo's, shown read-only: the company's
  // currency and the timezone on the user's own Odoo account. Only the
  // language can be changed from the app.
  String _selectedCurrency = '';
  String _currencyName = '';
  String _selectedTimezone = '';
  bool _isLoadingOdooPrefs = false;
  DateTime? _odooPrefsUpdatedAt;

  /// Getters
  bool get isLoading => _isLoading;
  String? get error => _error;
  bool get isDarkMode => _isDarkMode;
  bool get enableNotifications => _enableNotifications;
  bool get reduceMotion => _reduceMotion;
  double get cacheSize => _cacheSize;

  /// Language & Region getters
  bool get isLoadingLanguages => _isLoadingLanguages;
  bool get isLoadingCurrencies => _isLoadingCurrencies;
  bool get isLoadingTimezones => _isLoadingTimezones;

  List<Map<String, dynamic>> get availableLanguages => _availableLanguages;
  List<Map<String, dynamic>> get availableCurrencies => _availableCurrencies;
  List<Map<String, dynamic>> get availableTimezones => _availableTimezones;

  DateTime? get languagesUpdatedAt => _languagesUpdatedAt;
  DateTime? get currenciesUpdatedAt => _currenciesUpdatedAt;
  DateTime? get timezonesUpdatedAt => _timezonesUpdatedAt;

  String get selectedLanguage => _selectedLanguage;
  String get selectedCurrency => _selectedCurrency;
  String get selectedTimezone => _selectedTimezone;
  bool get isLoadingOdooPrefs => _isLoadingOdooPrefs;
  DateTime? get odooPrefsUpdatedAt => _odooPrefsUpdatedAt;

  /// "BDT · Bangladeshi Taka", or '' before Odoo has answered.
  String get currencyLabel {
    if (_selectedCurrency.isEmpty) return '';
    return _currencyName.isEmpty || _currencyName == _selectedCurrency
        ? _selectedCurrency
        : '$_selectedCurrency · $_currencyName';
  }

  Future<void> initialize() async {
    await loadLocalSettings();

    /// Fetch Language & Region data in background
    fetchAllLanguageRegionData();
  }

  Future<void> loadLocalSettings() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      _enableNotifications = prefs.getBool('enable_notifications') ?? true;
      _reduceMotion = prefs.getBool('reduce_motion') ?? false;
      _isDarkMode = prefs.getBool('dark_mode') ?? false;

      /// Load Language & Region settings
      _selectedLanguage = prefs.getString('selected_language') ?? 'en_US';
      _selectedCurrency = prefs.getString('selected_currency') ?? '';
      _currencyName = prefs.getString('selected_currency_name') ?? '';
      _selectedTimezone = prefs.getString('selected_timezone') ?? '';
      final prefsTs = prefs.getInt('odoo_prefs_updated_at');
      if (prefsTs != null && prefsTs > 0) {
        _odooPrefsUpdatedAt = DateTime.fromMillisecondsSinceEpoch(prefsTs);
      }

      /// Load cached data
      final cachedLangs = prefs.getString('available_languages');
      final cachedCurrencies = prefs.getString('available_currencies');
      final cachedTimezones = prefs.getString('available_timezones');

      if (cachedLangs != null && cachedLangs.isNotEmpty) {
        try {
          _availableLanguages = List<Map<String, dynamic>>.from(
            jsonDecode(cachedLangs),
          );
        } catch (_) {}
      }
      if (cachedCurrencies != null && cachedCurrencies.isNotEmpty) {
        try {
          _availableCurrencies = List<Map<String, dynamic>>.from(
            jsonDecode(cachedCurrencies),
          );
        } catch (_) {}
      }
      if (cachedTimezones != null && cachedTimezones.isNotEmpty) {
        try {
          _availableTimezones = List<Map<String, dynamic>>.from(
            jsonDecode(cachedTimezones),
          );
        } catch (_) {}
      }

      /// Load timestamps
      final langsTs = prefs.getInt('langs_updated_at');
      final currsTs = prefs.getInt('currs_updated_at');
      final tzTs = prefs.getInt('tz_updated_at');

      if (langsTs != null && langsTs > 0) {
        _languagesUpdatedAt = DateTime.fromMillisecondsSinceEpoch(langsTs);
      }
      if (currsTs != null && currsTs > 0) {
        _currenciesUpdatedAt = DateTime.fromMillisecondsSinceEpoch(currsTs);
      }
      if (tzTs != null && tzTs > 0) {
        _timezonesUpdatedAt = DateTime.fromMillisecondsSinceEpoch(tzTs);
      }

      notifyListeners();
    } catch (e) {
      _error = 'Failed to load settings: $e';
      notifyListeners();
    }
  }

  Future<void> saveLocalSettings() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setBool('enable_notifications', _enableNotifications);
      await prefs.setBool('reduce_motion', _reduceMotion);
      await prefs.setBool('dark_mode', _isDarkMode);

      /// Save Language & Region settings
      await prefs.setString('selected_language', _selectedLanguage);
      await prefs.setString('selected_currency', _selectedCurrency);
      await prefs.setString('selected_timezone', _selectedTimezone);
      await prefs.setString('selected_currency_name', _currencyName);
      if (_odooPrefsUpdatedAt != null) {
        await prefs.setInt(
          'odoo_prefs_updated_at',
          _odooPrefsUpdatedAt!.millisecondsSinceEpoch,
        );
      }

      /// Save cached data
      await prefs.setString(
        'available_languages',
        jsonEncode(_availableLanguages),
      );
      await prefs.setString(
        'available_currencies',
        jsonEncode(_availableCurrencies),
      );
      await prefs.setString(
        'available_timezones',
        jsonEncode(_availableTimezones),
      );

      /// Save timestamps
      if (_languagesUpdatedAt != null) {
        await prefs.setInt(
          'langs_updated_at',
          _languagesUpdatedAt!.millisecondsSinceEpoch,
        );
      }
      if (_currenciesUpdatedAt != null) {
        await prefs.setInt(
          'currs_updated_at',
          _currenciesUpdatedAt!.millisecondsSinceEpoch,
        );
      }
      if (_timezonesUpdatedAt != null) {
        await prefs.setInt(
          'tz_updated_at',
          _timezonesUpdatedAt!.millisecondsSinceEpoch,
        );
      }
    } catch (e) {
      _error = 'Failed to save settings: $e';
    }
  }

  Future<void> updateDarkMode(bool value) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setBool('dark_mode', value);
      _isDarkMode = value;
      notifyListeners();
    } catch (e) {
      _error = 'Failed to update dark mode: $e';
      notifyListeners();
    }
  }

  Future<void> updateNotifications(bool value) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setBool('enable_notifications', value);
      _enableNotifications = value;
      notifyListeners();
    } catch (e) {
      _error = 'Failed to update notifications: $e';
      notifyListeners();
    }
  }

  Future<void> updateReduceMotion(bool value) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setBool('reduce_motion', value);
      _reduceMotion = value;
      notifyListeners();
    } catch (e) {
      _error = 'Failed to update reduce motion: $e';
      notifyListeners();
    }
  }

  /// Fetch all Language & Region data
  Future<void> fetchAllLanguageRegionData() async {
    await Future.wait([fetchAvailableLanguages(), fetchOdooPreferences()]);
  }

  /// The user's language and timezone and the company's currency, as Odoo
  /// has them. Leaves the last known values in place when offline.
  Future<void> fetchOdooPreferences() async {
    _isLoadingOdooPrefs = true;
    notifyListeners();
    try {
      final session = await OdooSessionManager.getCurrentSession();
      if (session == null) return;
      final users = await OdooSessionManager.callKwWithCompany({
        'model': 'res.users',
        'method': 'read',
        'args': [
          [session.userId],
          ['lang', 'tz'],
        ],
        'kwargs': {},
      });
      if (users is List && users.isNotEmpty) {
        final me = Map<String, dynamic>.from(users.first as Map);
        if (me['lang'] is String) _selectedLanguage = me['lang'];
        _selectedTimezone = me['tz'] is String ? me['tz'] : '';
      }
      try {
        final companies = await OdooSessionManager.callKwWithCompany({
          'model': 'res.company',
          'method': 'read',
          'args': [
            [session.companyId],
            ['currency_id'],
          ],
          'kwargs': {},
        });
        final currency = (companies is List && companies.isNotEmpty)
            ? (companies.first as Map)['currency_id']
            : null;
        if (currency is List && currency.length >= 2) {
          _selectedCurrency = '${currency[1]}';
          final rows = await OdooSessionManager.callKwWithCompany({
            'model': 'res.currency',
            'method': 'read',
            'args': [
              [currency[0]],
              ['full_name'],
            ],
            'kwargs': {},
          });
          _currencyName = (rows is List && rows.isNotEmpty)
              ? '${(rows.first as Map)['full_name'] ?? ''}'
              : '';
          if (_currencyName == 'false') _currencyName = '';
        }
      } catch (_) {
        // Some roles cannot read the company; keep what we had.
      }
      _odooPrefsUpdatedAt = DateTime.now();
      await saveLocalSettings();
    } catch (_) {
      // Offline or no session: keep the last known values.
    } finally {
      _isLoadingOdooPrefs = false;
      notifyListeners();
    }
  }

  /// Fetch available languages from Odoo
  Future<void> fetchAvailableLanguages({bool markManual = false}) async {
    _isLoadingLanguages = true;
    notifyListeners();

    try {
      final result = await OdooSessionManager.callKwWithCompany({
        'model': 'res.lang',
        'method': 'search_read',
        'args': [
          [
            ['active', '=', true],
          ],
          ['code', 'name', 'iso_code', 'direction'],
        ],
        'kwargs': {'order': 'name'},
      });

      if (result != null) {
        _availableLanguages = List<Map<String, dynamic>>.from(result);
        _languagesUpdatedAt = DateTime.now();
        await saveLocalSettings();
      }
    } catch (e) {
      /// Fallback to defaults
      if (_availableLanguages.isEmpty) {
        _availableLanguages = [
          {'code': 'en_US', 'name': 'English (US)'},
          {'code': 'es_ES', 'name': 'Spanish'},
          {'code': 'fr_FR', 'name': 'French'},
          {'code': 'de_DE', 'name': 'German'},
          {'code': 'ar_001', 'name': 'Arabic'},
        ];
      }
    } finally {
      _isLoadingLanguages = false;
      notifyListeners();
    }
  }

  /// Fetch currency icon from odoo
  String get selectedCurrencySymbol {
    final currency = _availableCurrencies.firstWhere(
      (c) => c['name'] == _selectedCurrency,
      orElse: () => {'symbol': _selectedCurrency},
    );
    return currency['symbol'] ?? _selectedCurrency;
  }

  /// Fetch available currencies from Odoo
  Future<void> fetchAvailableCurrencies({bool markManual = false}) async {
    _isLoadingCurrencies = true;
    notifyListeners();

    try {
      final result = await OdooSessionManager.callKwWithCompany({
        'model': 'res.currency',
        'method': 'search_read',
        'args': [
          [
            ['active', '=', true],
          ],
          ['name', 'full_name', 'symbol', 'position'],
        ],
        'kwargs': {'order': 'name'},
      });

      if (result != null) {
        _availableCurrencies = List<Map<String, dynamic>>.from(result);
        _currenciesUpdatedAt = DateTime.now();
        await saveLocalSettings();
      }
    } catch (e) {
      /// Fallback to defaults
      if (_availableCurrencies.isEmpty) {
        _availableCurrencies = [
          {'name': 'USD', 'full_name': 'US Dollar', 'symbol': '\$'},
          {'name': 'EUR', 'full_name': 'Euro', 'symbol': '€'},
          {'name': 'GBP', 'full_name': 'British Pound', 'symbol': '£'},
          {'name': 'INR', 'full_name': 'Indian Rupee', 'symbol': '₹'},
        ];
      }
    } finally {
      _isLoadingCurrencies = false;
      notifyListeners();
    }
  }

  /// Fetch available timezones from Odoo
  Future<void> fetchAvailableTimezones({bool markManual = false}) async {
    _isLoadingTimezones = true;
    notifyListeners();

    try {
      final result = await OdooSessionManager.callKwWithCompany({
        'model': 'res.users',
        'method': 'fields_get',
        'args': [
          ['tz'],
        ],
        'kwargs': {
          'attributes': ['selection', 'string'],
        },
      });

      final tzField = (result != null)
          ? result['tz'] as Map<String, dynamic>?
          : null;
      final selection = tzField != null
          ? tzField['selection'] as List<dynamic>?
          : null;

      if (selection != null && selection.isNotEmpty) {
        _availableTimezones = selection.map<Map<String, dynamic>>((item) {
          if (item is List && item.length >= 2) {
            return {'code': item[0].toString(), 'name': item[1].toString()};
          }
          return {'code': item.toString(), 'name': item.toString()};
        }).toList();
        _timezonesUpdatedAt = DateTime.now();
        await saveLocalSettings();
      }
    } catch (e) {
      /// Fallback to defaults
      if (_availableTimezones.isEmpty) {
        _availableTimezones = [
          {'code': 'UTC', 'name': 'UTC'},
          {'code': 'America/New_York', 'name': 'Eastern Time (US & Canada)'},
          {'code': 'Europe/London', 'name': 'London'},
          {'code': 'Asia/Kolkata', 'name': 'Mumbai, Kolkata, New Delhi'},
        ];
      }
    } finally {
      _isLoadingTimezones = false;
      notifyListeners();
    }
  }

  /// Update language in Odoo
  Future<void> updateLanguage(String value) async {
    await updateUserPreferences(language: value);
  }

  /// Update currency (local only)
  Future<void> updateCurrency(String value) async {
    _selectedCurrency = value;
    await saveLocalSettings();
    notifyListeners();
  }

  /// Update timezone in Odoo
  Future<void> updateTimezone(String value) async {
    await updateUserPreferences(timezone: value);
  }

  /// Update user preferences in Odoo
  Future<void> updateUserPreferences({
    String? language,
    String? timezone,
  }) async {
    _error = null;
    try {
      final session = await OdooSessionManager.getCurrentSession();

      if (session == null) {
        throw Exception('No active session');
      }

      final updateData = <String, dynamic>{};
      if (language != null) updateData['lang'] = language;
      if (timezone != null) updateData['tz'] = timezone;

      if (updateData.isNotEmpty) {
        await OdooSessionManager.callKwWithCompany({
          'model': 'res.users',
          'method': 'write',
          'args': [
            [session.userId],
            updateData,
          ],
          'kwargs': {},
        });

        if (language != null) _selectedLanguage = language;
        if (timezone != null) _selectedTimezone = timezone;

        await saveLocalSettings();
        notifyListeners();
      }
    } catch (e) {
      _error = 'Failed to update user preferences: $e';
      rethrow;
    }
  }

  /// Display name helpers
  String getLanguageDisplayName(String code) {
    final language = _availableLanguages.firstWhere(
      (lang) => lang['code'] == code,
      orElse: () => {'name': code},
    );
    return language['name'] ?? code;
  }

  String getCurrencyDisplayName(String code) {
    final currency = _availableCurrencies.firstWhere(
      (curr) => curr['name'] == code,
      orElse: () => {'full_name': code},
    );
    return currency['full_name'] ?? code;
  }

  String getTimezoneDisplayName(String code) {
    final timezone = _availableTimezones.firstWhere(
      (tz) => tz['code'] == code,
      orElse: () => {'name': code},
    );
    return timezone['name'] ?? code;
  }

  Future<void> calculateCacheSize() async {
    /// Real size of the offline data cache (was a 0.0 placeholder, which made
    /// "Clear Cache" always say there was nothing to clear).
    final bytes = await OfflineCache.sizeInBytes();
    _cacheSize = bytes / (1024 * 1024);
    notifyListeners();
  }

  /// Throw away cached copies only.
  ///
  /// It must NOT touch the session (that would sign the person out), the
  /// queue of offline check-ins waiting to reach Odoo, or their settings —
  /// the old version deleted every preference except six, which did all
  /// three.
  static const List<String> _cachePrefixes = [
    'translation_cache_',
    'module_validation_',
    'user_profile',
  ];
  static const List<String> _cacheKeys = [
    'available_languages',
    'available_currencies',
    'available_timezones',
    'langs_updated_at',
    'currs_updated_at',
    'tz_updated_at',
  ];

  Future<void> clearCache({Function? onClearProviderCaches}) async {
    try {
      _isLoading = true;
      notifyListeners();

      if (onClearProviderCaches != null) {
        await onClearProviderCaches();
      }

      // The 7-day copies of HR data on disk.
      await OfflineCache.clearAll();
      RpcMemo.invalidate();
      // "Does this model exist" answers from the previous server.
      OdooMetadataService.reset();

      final prefs = await SharedPreferences.getInstance();
      for (final key in prefs.getKeys().toList()) {
        final isCache =
            _cacheKeys.contains(key) || _cachePrefixes.any(key.startsWith);
        if (isCache) await prefs.remove(key);
      }

      _availableLanguages = [];
      _availableCurrencies = [];
      _availableTimezones = [];
      _cacheSize = 0.0;
      _isLoading = false;
      notifyListeners();
    } catch (e) {
      _error = 'Failed to clear cache: $e';
      _isLoading = false;
      notifyListeners();
    }
  }
}
