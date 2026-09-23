import '../notifications/kormi_notification_service.dart';
import 'package:flutter_inappwebview/flutter_inappwebview.dart';
import 'offline_cache.dart';
import 'rpc_memo.dart';
import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math';
import 'package:flutter/foundation.dart';
import 'package:kormi_hr/features/two_factor_authentication/twoFactorAuthenticationPage.dart';
import 'package:odoo_rpc/odoo_rpc.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:http/http.dart' as http;
import '../api/kormi_callkw_bridge.dart';
import '../api/kormi_plane.dart';
import '../models/appsession.dart';
import 'secure_storage_service.dart';
import 'connectivity_service.dart';

class OdooSessionManager {
  //// Session state
  static OdooClient? _client;
  static AppSessionData? _cachedSession;
  static bool _isRefreshing = false;
  static DateTime? _lastAuthTime;

  /// Retry configuration
  static const int _maxRetries = 3;
  static const Duration _baseDelay = Duration(milliseconds: 500);
  static const Duration _sessionCacheValidDuration = Duration(minutes: 5);

  /// Callbacks for session events
  static Function(AppSessionData)? _onSessionUpdated;
  static Function()? _onSessionCleared;

  /// Set callbacks for session lifecycle events
  static void setSessionCallbacks({
    Function(AppSessionData)? onSessionUpdated,
    Function()? onSessionCleared,
  }) {
    _onSessionUpdated = onSessionUpdated;
    _onSessionCleared = onSessionCleared;
  }

  /// Check if an error is retryable
  static bool _isRetryableError(Object e) {
    if (e is SocketException) return true;
    if (e is TimeoutException) return true;
    if (e is http.ClientException) return true;

    final errorStr = e.toString().toLowerCase();
    return errorStr.contains('connection reset') ||
        errorStr.contains('timed out') ||
        errorStr.contains('connection refused');
  }

  /// Restore a previously saved session and force a company context
  static Future<bool> restoreSession({required int companyId}) async {
    if (companyId <= 0) return false;

    final saved = await getCurrentSession();
    if (saved == null) return false;

    try {
      await ConnectivityService.instance.ensureInternetOrThrow();
      await ConnectivityService.instance.ensureServerReachable(saved.serverUrl);

      /// Create client using stored session ID (no invalid casts)
      final OdooClient client = OdooClient(
        saved.serverUrl,
        sessionId: saved.odooSession,
      );

      /// Ensure allowed companies include the requested one
      List<int> allowed = [...saved.allowedCompanyIds];

      /// If the allowed list is empty, we might need to fetch defaults.
      /// But if it's populated, we trust the user's selection and just ensure the active company is added.
      if (allowed.isEmpty && saved.userId != 0) {
        try {
          final userCompanies = await _fetchUserCompanies(client, saved.userId);
          final loadedAllowed =
              (userCompanies['company_ids'] as List<int>? ?? []);
          if (loadedAllowed.isNotEmpty) allowed = loadedAllowed;
        } catch (e) {}
      }

      /// Ensure the target company is in the allowed list
      if (!allowed.contains(companyId)) {
        allowed.add(companyId);
      }

      final refreshed = saved.copyWith(
        expiresAt: DateTime.now().add(const Duration(hours: 24)),
        selectedCompanyId: companyId,
        allowedCompanyIds: <int>{...allowed}.toList(),
        isStockUser: saved.isStockUser,
      );

      _client = client;
      _cachedSession = refreshed;
      _lastAuthTime = DateTime.now();
      await refreshed.saveToPrefs();
      ConnectivityService.instance.setCurrentServerUrl(refreshed.serverUrl);
      _onSessionUpdated?.call(refreshed);
      return true;
    } on NoInternetException catch (_) {
      return false;
    } on ServerUnreachableException catch (_) {
      return false;
    } catch (e) {
      return false;
    }
  }

  /// Check if an error is authentication-related
  static bool _isAuthError(Object e) {
    final errorStr = e.toString().toLowerCase();
    return errorStr.contains('401') ||
        errorStr.contains('unauthorized') ||
        errorStr.contains('access denied') ||
        errorStr.contains('invalid session') ||
        errorStr.contains('session expired') ||
        errorStr.contains('authentication') ||
        errorStr.contains('forbidden') ||
        errorStr.contains('403');
  }

  /// Get current session from cache or storage
  static Future<AppSessionData?> getCurrentSession() async {
    if (_cachedSession != null) return _cachedSession;

    /// Try to restore from preferences
    try {
      final saved = await AppSessionData.fromPrefs();
      if (saved == null) return null;

      if (saved.odooSession.id.isNotEmpty) {
        final session = AppSessionData(
          odooSession: saved.odooSession,
          password: saved.password,
          serverUrl: saved.serverUrl,
          database: saved.database,
        );
        return session;
      }

      /// Re-authenticate to get fresh session
      final client = OdooClient(saved.serverUrl);
      final odooSession = await client.authenticate(
        saved.database,
        saved.userLogin,
        saved.password,
      );

      final sessionData = AppSessionData(
        odooSession: odooSession,
        password: saved.password,
        serverUrl: saved.serverUrl,
        database: saved.database,
        expiresAt: DateTime.now().add(const Duration(hours: 24)),
        selectedCompanyId: saved.selectedCompanyId,
        allowedCompanyIds: saved.allowedCompanyIds,
        isStockUser: saved.isStockUser,
      );

      _client = client;
      _cachedSession = sessionData;
      _lastAuthTime = DateTime.now();
      ConnectivityService.instance.setCurrentServerUrl(saved.serverUrl);

      return sessionData;
    } catch (e) {
      return null;
    }
  }

  /// Check if current session is valid (not expired)
  static Future<bool> isSessionValid() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getBool('isLoggedIn') ?? false;
  }

  /// Login and save session

  static Future<LoginStatus> loginAndSaveSession({
    required String serverUrl,
    required String database,
    required String userLogin,
    required String password,
    bool autoLoadCompanies = true,
    bool otp = false,
    OdooClient? odooClient,
    String? sessionId,
  }) async {
    /// Validate inputs
    if (serverUrl.isEmpty || database.isEmpty || userLogin.isEmpty) {
      throw Exception('Invalid login parameters');
    }

    /// Normalize server URL
    String normalizedUrl = serverUrl.trim();
    if (!normalizedUrl.startsWith('http://') &&
        !normalizedUrl.startsWith('https://')) {
      normalizedUrl = 'https://$normalizedUrl';
    }

    /// Connectivity checks
    try {
      await ConnectivityService.instance.ensureInternetOrThrow();
      await ConnectivityService.instance.ensureServerReachable(normalizedUrl);
    } catch (e) {
      rethrow;
    }

    OdooClient client;
    if (!otp) {
      client = OdooClient(normalizedUrl);
    } else {
      client = odooClient!;
    }

    /// Retry authentication on transient failures
    for (int attempt = 1; attempt <= _maxRetries; attempt++) {
      try {
        OdooSession odooSession;
        if (!otp) {
          odooSession = await client.authenticate(
            database,
            userLogin,
            password,
          );
        } else {
          odooSession = client.sessionId!;
        }

        int? selectedCompanyId;
        List<int> allowedCompanyIds = [];

        if (autoLoadCompanies) {
          try {
            final userInfo = await _fetchUserCompanies(
              client,
              odooSession.userId,
            );

            /// Only override if company 1 is actually allowed, otherwise keep 1 as default.
            final fetchedAllowed =
                (userInfo['company_ids'] as List?)?.cast<int>() ?? [];

            if (fetchedAllowed.contains(3)) {
              selectedCompanyId = userInfo['company_id'];
              allowedCompanyIds = fetchedAllowed;
            } else {
              selectedCompanyId = userInfo['company_id'] ?? 1;
              allowedCompanyIds = fetchedAllowed.isNotEmpty
                  ? fetchedAllowed
                  : [userInfo['company_id']];
            }
          } catch (e) {}
        }

        /// Check for stock user group
        bool isStockUser = false;

        final sessionData = AppSessionData(
          odooSession: odooSession,
          password: password,
          serverUrl: normalizedUrl,
          database: database,
          expiresAt: DateTime.now().add(const Duration(hours: 24)),
          selectedCompanyId: selectedCompanyId,

          /// will be 1 in your forced case
          allowedCompanyIds: allowedCompanyIds,

          /// will contain 1
          isStockUser: isStockUser,
        );

        await sessionData.saveToPrefs();

        final prefs = await SharedPreferences.getInstance();
        await prefs.setString('lastServerUrl', normalizedUrl);
        await prefs.setString('lastDatabase', database);

        _client = client;
        _cachedSession = sessionData;
        _lastAuthTime = DateTime.now();

        ConnectivityService.instance.setCurrentServerUrl(normalizedUrl);
        _onSessionUpdated?.call(sessionData);

        return LoginStatus.success;
      } catch (e) {
        /// Handle HTML response error
        if (e is FormatException && e.toString().contains('<html>')) {
          throw Exception(
            'Server returned HTML instead of JSON. Please check server URL and ensure Odoo is running.',
          );
        }

        final msg = e.toString().toLowerCase();
        if (msg.contains('type \'null\'') &&
            msg.contains('map<string') &&
            !msg.contains('html') &&
            !msg.contains('502') &&
            !msg.contains('timeout')) {
          return LoginStatus.twoFactorEnabled;
        }

        /// Don't retry credential errors
        if (e.toString().toLowerCase().contains('access denied') ||
            e.toString().toLowerCase().contains('wrong login/password') ||
            e.toString().toLowerCase().contains('invalid database')) {
          return LoginStatus.failed;
        }

        /// Retry on connection errors
        if (attempt < _maxRetries && _isRetryableError(e)) {
          final delay = _baseDelay * attempt;
          await Future.delayed(delay);
          continue;
        }

        /// Non-retryable error or exhausted retries
        if (e is NoInternetException || e is ServerUnreachableException) {
          rethrow;
        }
        return LoginStatus.failed;
      }
    }

    return LoginStatus.failed;
  }

  /// Fetch user's company information from Odoo
  static Future<Map<String, dynamic>> _fetchUserCompanies(
    OdooClient client,
    int userId,
  ) async {
    try {
      final result = await client.callKw({
        'model': 'res.users',
        'method': 'read',
        'args': [
          [userId],
          ['company_id', 'company_ids'],
        ],
        'kwargs': {},
      });

      if (result is List && result.isNotEmpty) {
        final userData = result[0];

        /// Extract company_id (can be int or [id, name])
        int? companyId;
        if (userData['company_id'] is int) {
          companyId = userData['company_id'];
        } else if (userData['company_id'] is List &&
            userData['company_id'].isNotEmpty) {
          companyId = userData['company_id'][0];
        }

        /// Extract company_ids
        List<int> companyIds = [];
        if (userData['company_ids'] is List) {
          companyIds = (userData['company_ids'] as List)
              .map((e) => e is int ? e : null)
              .whereType<int>()
              .toList();
        }

        return {'company_id': companyId, 'company_ids': companyIds};
      }

      return {};
    } catch (e) {
      return {};
    }
  }

  /// Authenticate without saving (for account switching)
  static Future<AppSessionData?> authenticate({
    required String serverUrl,
    required String database,
    required String username,
    required String password,
  }) async {
    if (serverUrl.isEmpty || database.isEmpty || username.isEmpty) {
      throw Exception('Invalid authentication parameters');
    }

    if (password.isEmpty) {
      throw Exception('Empty password - account needs re-authentication');
    }

    /// Normalize server URL
    String normalizedUrl = serverUrl.trim();
    if (!normalizedUrl.startsWith('http://') &&
        !normalizedUrl.startsWith('https://')) {
      normalizedUrl = 'https://$normalizedUrl';
    }

    await ConnectivityService.instance.ensureInternetOrThrow();
    await ConnectivityService.instance.ensureServerReachable(normalizedUrl);

    final client = OdooClient(normalizedUrl);

    for (int attempt = 1; attempt <= _maxRetries; attempt++) {
      try {
        final odooSession = await client.authenticate(
          database,
          username,
          password,
        );

        final sessionData = AppSessionData(
          odooSession: odooSession,
          password: password,
          serverUrl: normalizedUrl,
          database: database,
          expiresAt: DateTime.now().add(const Duration(hours: 24)),
        );

        _cachedSession = sessionData;
        ConnectivityService.instance.setCurrentServerUrl(normalizedUrl);

        final prefs = await SharedPreferences.getInstance();
        await prefs.setString('lastServerUrl', normalizedUrl);
        await prefs.setString('lastDatabase', database);

        return sessionData;
      } catch (e) {
        if (e is FormatException && e.toString().contains('<html>')) {
          throw Exception(
            'Server returned HTML instead of JSON. Please check server URL.',
          );
        }

        if (e.toString().toLowerCase().contains('access denied') ||
            e.toString().toLowerCase().contains('wrong login/password')) {
          throw e;
        }

        if (attempt < _maxRetries && _isRetryableError(e)) {
          final delay = _baseDelay * attempt;
          await Future.delayed(delay);
          continue;
        }

        throw e;
      }
    }

    throw Exception('Authentication failed after $_maxRetries attempts');
  }

  /// Update current session (for account switching)
  static Future<void> updateSession(AppSessionData newSession) async {
    _cachedSession = newSession;
    await newSession.saveToPrefs();

    /// Clear client to force re-authentication
    _client = null;
    _lastAuthTime = null;

    ConnectivityService.instance.setCurrentServerUrl(newSession.serverUrl);
    _onSessionUpdated?.call(newSession);
  }

  /// Refresh expired session by re-authenticating
  static Future<bool> refreshSession() async {
    /// Prevent concurrent refresh attempts
    if (_isRefreshing) {
      await Future.delayed(const Duration(milliseconds: 500));
      return await isSessionValid();
    }

    _isRefreshing = true;
    try {
      final session = await getCurrentSession();

      if (session == null) {
        throw StateError('No Odoo session available. Please login.');
      }

      try {
        await ConnectivityService.instance.ensureInternetOrThrow();
        await ConnectivityService.instance.ensureServerReachable(
          session.serverUrl,
        );

        final client = OdooClient(session.serverUrl);
        final newOdooSession = await client.authenticate(
          session.database,
          session.userLogin,
          session.password,
        );

        _client = client;

        final refreshedSession = session.copyWith(
          odooSession: newOdooSession,
          expiresAt: DateTime.now().add(const Duration(hours: 24)),
        );

        _cachedSession = refreshedSession;
        _lastAuthTime = DateTime.now();
        await refreshedSession.saveToPrefs();
        _onSessionUpdated?.call(refreshedSession);

        ConnectivityService.instance.setCurrentServerUrl(
          refreshedSession.serverUrl,
        );

        return true;
      } on NoInternetException catch (e) {
        return false;
      } on ServerUnreachableException catch (e) {
        return false;
      }
    } finally {
      _isRefreshing = false;
    }
  }

  /// Get authenticated client (nullable version)
  /// The server version ("19.0", "18.0+e"…) without touching the network.
  ///
  /// It is saved with the session, so screens can branch on it offline;
  /// asking `getClient()` for it fails its reachability check without a
  /// connection and used to stop those screens before the offline cache
  /// could answer.
  static Future<String> serverVersion() async {
    final session = await getCurrentSession();
    final saved = session?.odooSession.serverVersion;
    if (saved != null && saved.isNotEmpty) return saved;
    final client = await getClient();
    return client?.sessionId?.serverVersion ?? '0';
  }

  /// Major version as a number (19 for "19.0"); 0 when unknown.
  static Future<int> serverMajorVersion() async =>
      int.tryParse((await serverVersion()).split(RegExp(r'[^0-9]')).first) ?? 0;

  /// Version as (major, minor) — "19.5+e" is (19, 5), "20.0" is (20, 0).
  static Future<List<int>> serverVersionParts() async {
    final digits = RegExp(
      r'\d+',
    ).allMatches(await serverVersion()).map((m) => m.group(0)!).toList();
    final major = digits.isNotEmpty ? int.tryParse(digits[0]) ?? 0 : 0;
    final minor = digits.length > 1 ? int.tryParse(digits[1]) ?? 0 : 0;
    return [major, minor];
  }

  /// Odoo 19.5 rewrote `read_group`: it now takes
  /// (domain, groupby, aggregates) and returns tuples, and
  /// `formatted_read_group` is what returns the web-client shape the old
  /// `read_group(fields:, groupby:, lazy:)` used to. Calling the old
  /// signature on 19.5 / 20 raises "unexpected keyword argument 'fields'",
  /// which is why grouped screens came back empty there.
  static Future<bool> usesFormattedReadGroup() => serverAtLeast(19, 5);

  /// The new API sorts by the groupby spec, not by the bare field, so
  /// "check_in desc" has to become "check_in:month desc" when that is how
  /// the groups were asked for.
  static String _groupOrder(String order, List<String> groupby) {
    final parts = order.split(' ');
    final field = parts.first;
    for (final spec in groupby) {
      if (spec.contains(':') && spec.split(':').first == field) {
        return [spec, ...parts.skip(1)].join(' ');
      }
    }
    return order;
  }

  /// Whether the signed-in user belongs to [xmlId].
  ///
  /// Odoo 18 made has_group an instance method: it needs the user, and from
  /// Odoo 20 calling it without one raises "missing 1 required positional
  /// argument". Several screens read the version out of SharedPreferences
  /// instead of the session and fell into the old one-argument form, which
  /// left those screens waiting on a call that could never succeed.
  /// A group that does not exist on this version simply means "not a member".
  static Future<bool> hasGroup(String xmlId) async {
    try {
      final session = await getCurrentSession();
      final uid = session?.userId;
      final majorVersion = await serverMajorVersion();
      final res = await callKwWithCompany({
        'model': 'res.users',
        'method': 'has_group',
        'args': (majorVersion >= 18 && uid != null) ? [uid, xmlId] : [xmlId],
        'kwargs': {},
      });
      return res == true;
    } catch (_) {
      return false;
    }
  }

  // ── Time off dashboard ─────────────────────────────────────────────────
  // hr.employee.get_time_off_dashboard_data arrived in 19.0. On 18.0 the
  // same three pieces are still there, just not wrapped up in one call, so
  // compose them and hand callers one shape on every version.
  static Future<Map<String, dynamic>?> timeOffDashboardData({
    String? targetDate,
    int? companyId,
  }) async {
    final majorVersion = await serverMajorVersion();
    if (majorVersion >= 19) {
      final res = await callKwWithCompany({
        'model': 'hr.employee',
        'method': 'get_time_off_dashboard_data',
        'args': [if (targetDate != null) targetDate],
        'kwargs': {},
      }, allowedCompanyIds: companyId != null ? [companyId] : null);
      return res is Map ? Map<String, dynamic>.from(res) : null;
    }

    final typeModel = await leaveTypeModel();
    final allocations = await callKwWithCompany({
      'model': typeModel,
      'method': 'get_allocation_data_request',
      'args': [targetDate, false],
      'kwargs': {},
    }, allowedCompanyIds: companyId != null ? [companyId] : null);
    final pending = await callKwWithCompany({
      'model': 'hr.employee',
      'method': 'get_allocation_requests_amount',
      'args': [],
      'kwargs': {},
    }, allowedCompanyIds: companyId != null ? [companyId] : null);
    final accrual = await callKwWithCompany({
      'model': typeModel,
      'method': 'has_accrual_allocation',
      'args': [],
      'kwargs': {},
    }, allowedCompanyIds: companyId != null ? [companyId] : null);
    return {
      'allocation_data': allocations is List ? allocations : const [],
      'allocation_request_amount': pending is num ? pending : 0,
      'has_accrual_allocation': accrual == true,
    };
  }

  // ── Time off renames (19.5 / 20) ───────────────────────────────────────
  // Odoo 19.5 merged hr.leave.type into hr.work.entry.type and renamed
  // hr.leave.holiday_status_id to work_entry_type_id. The field names on the
  // type itself (name, max_leaves, virtual_remaining_leaves, allocation_count,
  // requires_allocation, has_valid_allocation) did not change, so reading the
  // other model under the other key is enough.
  static Future<bool> serverAtLeast(int major, int minor) async {
    final v = await serverVersionParts();
    return v[0] > major || (v[0] == major && v[1] >= minor);
  }

  static Future<String> leaveTypeModel() async =>
      await serverAtLeast(19, 5) ? 'hr.work.entry.type' : 'hr.leave.type';

  static Future<String> leaveTypeField() async =>
      await serverAtLeast(19, 5) ? 'work_entry_type_id' : 'holiday_status_id';

  /// Copies work_entry_type_id onto holiday_status_id in read results, so the
  /// models and screens keep one key whatever the server calls it.
  static List<dynamic> aliasLeaveType(dynamic records) {
    if (records is! List) return const [];
    for (final row in records) {
      if (row is Map &&
          !row.containsKey('holiday_status_id') &&
          row.containsKey('work_entry_type_id')) {
        row['holiday_status_id'] = row['work_entry_type_id'];
      }
    }
    return records;
  }

  // ── Binary fields (Odoo 20) ────────────────────────────────────────────
  // Up to 19.x a binary field came back as a plain base64 string. Odoo 20
  // wraps it: {"content": "<base64>", "size": 42377} — with "filename" too on
  // an attachment. Every avatar, photo and downloaded file in the app expects
  // the string, and a screen that assigned it to a String field threw
  // "_Map<String, dynamic> is not a subtype of type String?" and showed its
  // empty state instead (the employee detail page did exactly that).
  // Unwrapping it here means each screen keeps reading one shape.
  static dynamic normalizeBinaries(dynamic value) {
    if (value is List) {
      return [for (final item in value) normalizeBinaries(item)];
    }
    if (value is Map) {
      final content = value['content'];
      if (content is String &&
          value.containsKey('size') &&
          value.keys.every(
            (k) => k == 'content' || k == 'size' || k == 'filename',
          )) {
        return content;
      }
      // A new map rather than an edit in place: the decoded payload may be
      // typed (Map<String, Object>) and refuse a rewritten value. Keep the
      // usual String keys so `as Map<String, dynamic>` still holds.
      if (value.keys.every((k) => k is String)) {
        return <String, dynamic>{
          for (final entry in value.entries)
            entry.key as String: normalizeBinaries(entry.value),
        };
      }
      return <dynamic, dynamic>{
        for (final entry in value.entries)
          entry.key: normalizeBinaries(entry.value),
      };
    }
    return value;
  }

  // ── Field drift between Odoo versions ──────────────────────────────────
  // Odoo 20 dropped fields the app has always asked for (hr.attendance's
  // overtime_hours / validated_overtime_hours / overtime_status,
  // hr.employee's employee_type). A search_read naming one of them fails
  // outright, so a single removed field emptied whole screens instead of
  // losing one column. Ask the server what it actually has, once per model
  // per run, and drop what it does not.
  static final Map<String, Set<String>> _modelFields = {};

  static Future<Set<String>> modelFields(String model) async {
    final cached = _modelFields[model];
    if (cached != null) return cached;
    final res = await callKwWithCompany({
      'model': model,
      'method': 'fields_get',
      'args': [],
      'kwargs': {
        'attributes': ['type'],
      },
    });
    final names = res is Map
        ? res.keys.map((k) => k.toString()).toSet()
        : <String>{};
    if (names.isNotEmpty) _modelFields[model] = names;
    return names;
  }

  /// [wanted] minus whatever this server does not define. Aggregate specs
  /// ("worked_hours:sum") and granularities ("check_in:month") keep their
  /// suffix; only the field part is checked. Returns [wanted] unchanged when
  /// the server cannot be asked, so nothing breaks offline.
  static Future<List<String>> existingFields(
    String model,
    List<String> wanted,
  ) async {
    Set<String> have;
    try {
      have = await modelFields(model);
    } catch (_) {
      return wanted;
    }
    if (have.isEmpty) return wanted;
    return wanted.where((f) => have.contains(f.split(':').first)).toList();
  }

  /// [values] without the keys this server does not define — for create and
  /// write payloads, where one unknown key fails the whole call (hr.employee
  /// no longer has employee_type on Odoo 20, so saving an employee failed).
  static Future<Map<String, dynamic>> existingValues(
    String model,
    Map<String, dynamic> values,
  ) async {
    final keep = await existingFields(model, values.keys.toList());
    if (keep.length == values.length) return values;
    return {
      for (final entry in values.entries)
        if (keep.contains(entry.key)) entry.key: entry.value,
    };
  }

  /// Clears the cached field lists — call on logout or server switch.
  static void clearFieldCache() => _modelFields.clear();

  /// One grouped read that works on 18.0 through 20.0.
  ///
  /// [aggregates] are new-style specs ("worked_hours:sum"); on the old API
  /// they are passed as `fields`, which accepts the same strings. The
  /// result keeps whichever shape the server returns — the group models
  /// already read both `__domain`/`__extra_domain` and `x`/`x:sum`.
  static Future<dynamic> groupRead({
    required String model,
    required List<dynamic> domain,
    required List<String> groupby,
    List<String> aggregates = const [],
    int? limit,
    int? offset,
    String? order,
  }) async {
    final safeAggregates = await existingFields(model, aggregates);
    if (await usesFormattedReadGroup()) {
      return callKwWithCompany({
        'model': model,
        'method': 'formatted_read_group',
        'args': [],
        'kwargs': {
          'domain': domain,
          'groupby': groupby,
          'aggregates': ['__count', ...safeAggregates],
          if (limit != null) 'limit': limit,
          if (offset != null) 'offset': offset,
          if (order != null) 'order': _groupOrder(order, groupby),
        },
      });
    }
    return callKwWithCompany({
      'model': model,
      'method': 'read_group',
      'args': [],
      'kwargs': {
        'domain': domain,
        'fields': safeAggregates,
        'groupby': groupby,
        'lazy': false,
        if (limit != null) 'limit': limit,
        if (offset != null) 'offset': offset,
        if (order != null) 'orderby': order,
      },
    });
  }

  static Future<OdooClient?> getClient() async {
    try {
      return await getClientEnsured();
    } catch (e) {
      return null;
    }
  }

  /// Get authenticated client (throws on error)
  /// Reuses existing client when valid, only re-authenticates when necessary
  static Future<OdooClient> getClientEnsured() async {
    final session = await getCurrentSession();
    if (session == null) {
      throw StateError('No Odoo session available. Please login.');
    }

    /// Check if session is expired
    if (session.isExpired) {
      final refreshed = await refreshSession();
      if (!refreshed) {
        if (_client == null) {
          _client = OdooClient(session.serverUrl);
        }
        return _client!;
      }
    }

    /// Reuse existing client if valid
    if (_client != null &&
        _lastAuthTime != null &&
        DateTime.now().difference(_lastAuthTime!) <
            _sessionCacheValidDuration) {
      return _client!;
    }

    /// Create new authenticated client
    try {
      await ConnectivityService.instance.ensureInternetOrThrow();
      await ConnectivityService.instance.ensureServerReachable(
        session.serverUrl,
      );

      OdooClient client;
      final saved = await AppSessionData.fromPrefs();
      if (saved != null) {
        client = OdooClient(session.serverUrl, sessionId: session.odooSession);
      } else {
        client = OdooClient(session.serverUrl);

        /// Retry authentication on transient failures
        for (int attempt = 1; attempt <= _maxRetries; attempt++) {
          try {
            await client.authenticate(
              session.database,
              session.userLogin,
              session.password,
            );
            break;
          } catch (e) {
            if (attempt >= _maxRetries || !_isRetryableError(e)) rethrow;
            final delay = _baseDelay * attempt;
            await Future.delayed(delay);
          }
        }
      }

      _client = client;
      _lastAuthTime = DateTime.now();

      /// Update session expiry
      final updatedSession = session.copyWith(
        expiresAt: DateTime.now().add(const Duration(hours: 24)),
      );
      _cachedSession = updatedSession;
      await updatedSession.saveToPrefs();

      return client;
    } on NoInternetException catch (e) {
      final client = OdooClient(session.serverUrl);
      _client = client;
      return client;
    } on ServerUnreachableException catch (e) {
      final client = OdooClient(session.serverUrl);
      _client = client;
      return client;
    }
  }

  /// Execute action with auto session refresh on auth errors
  ///
  /// [timeout] defaults to 25 s. Pass more only for calls known to be slow on
  /// the server (a biometric device test can take 70 s on an unreachable IP);
  /// otherwise the app gives up first and reports the network as down.
  static Future<T> callWithSession<T>(
    Future<T> Function(OdooClient client) action, {
    Duration timeout = const Duration(seconds: 25),
  }) async {
    // Every request tells the connection banner how it went, so "offline"
    // shows the moment a call fails on the network, and clears on the next
    // success.
    final revision = ConnectivityService.instance.requestRevision;
    try {
      final result = await _callWithSession(action).timeout(timeout);
      ConnectivityService.instance.reportSuccess(revision: revision);
      return result;
    } catch (e) {
      if (OfflineCache.isNetworkError(e)) {
        ConnectivityService.instance.reportNetworkFailure(revision: revision);
      }
      rethrow;
    }
  }

  static Future<T> _callWithSession<T>(
    Future<T> Function(OdooClient client) action,
  ) async {
    final client = await getClientEnsured();

    try {
      return await action(client);
    } catch (e) {
      /// Don't retry on connectivity issues
      if (e is NoInternetException || e is ServerUnreachableException) {
        rethrow;
      }

      /// Retry once on auth errors
      if (_isAuthError(e)) {
        final refreshed = await refreshSession();
        if (refreshed) {
          final newClient = await getClientEnsured();
          return await action(newClient);
        } else {}
      }

      rethrow;
    }
  }

  /// Safe wrapper for callKw with automatic company context injection
  /// This is the recommended method for all RPC calls to ensure proper multi-company support
  static Future<dynamic> safeCallKw(Map<String, dynamic> payload) {
    return callKwWithCompany(payload);
  }

  /// Safe wrapper for callKw WITHOUT company context injection
  /// Use this only for system-level calls that should not be company-filtered
  /// (e.g., fetching company list, user authentication, etc.)
  static Future<dynamic> safeCallKwWithoutCompany(
    Map<String, dynamic> payload,
  ) async {
    Future<dynamic> live() async => normalizeBinaries(
      await callWithSession((client) => client.callKw(payload)),
    );
    // The company list comes through here; offline it must still load.
    if (!_isReadMethod(payload['method'])) {
      RpcMemo.invalidate();
      return live();
    }
    final scope = await _cacheScope();
    if (scope == null) return live();
    final key = '$scope|kw0:${jsonEncode(payload)}';
    return RpcMemo.run(
      key,
      () => OfflineCache.guard(
        scope,
        'kw0:${jsonEncode(payload)}',
        live,
        online: ConnectivityService.instance.online.value,
      ),
    );
  }

  /// Safe wrapper for callRPC
  static Future<dynamic> safeCallRPC(
    String path,
    String method,
    Map<String, dynamic> args,
  ) async {
    Future<dynamic> live() async => normalizeBinaries(
      await callWithSession((client) => client.callRPC(path, method, args)),
    );
    if (!_isCacheableRpc(path)) {
      // The uncacheable paths are exactly the ones that change something.
      RpcMemo.invalidate();
      return live();
    }
    final scope = await _cacheScope();
    if (scope == null) return live();
    final key = '$scope|rpc:$path:${jsonEncode(args)}';
    return RpcMemo.run(
      key,
      () => OfflineCache.guard(
        scope,
        'rpc:$path:${jsonEncode(args)}',
        live,
        online: ConnectivityService.instance.online.value,
      ),
    );
  }

  // ── Offline cache policy ────────────────────────────────────────────────
  // Reads only. Anything that changes data goes to the server or fails.
  static const _readMethods = {
    'search_read',
    'read',
    'search',
    'search_count',
    'read_group',
    'web_read_group',
    'web_search_read',
    'web_read',
    'fields_get',
    'name_search',
    'has_group',
  };

  static bool _isReadMethod(Object? method) =>
      method is String &&
      (_readMethods.contains(method) || method.startsWith('get_'));

  static bool _isCacheableRpc(String path) {
    if (path == '/web/session/get_session_info' ||
        path == '/hr_attendance/attendance_user_data' ||
        // The attendance suite's dashboard (read-only): usable offline too.
        path == '/attendance/main/dashboard/data' ||
        path == '/attendance/main/dashboard/filters') {
      return true;
    }
    if (!path.startsWith('/kormi/api/v1/')) return false;
    const changes = [
      '/download',
      '/toggle',
      '/edit',
      '/request',
      '/approve',
      '/update',
      '/auth/',
      '/token',
      '/enroll',
      '/refresh',
      '/revoke',
      '/act',
      // Live state: an old copy would re-show pop-ups already answered.
      '/notifications/',
      '/offline_sync',
      // Recruitment writes must reach Odoo (a cached "moved" reply offline
      // would lie), and CVs are personal data that stays off the disk cache.
      '/recruitment/move',
      '/recruitment/priority',
      // Logged time must reach Odoo, never be answered from the cache.
      '/timesheets/record',
      // Salaries are as personal as CVs: kept off the disk cache.
      '/payroll/',
      '/recruitment/note',
      '/recruitment/attachment',
    ];
    return !changes.any(path.contains);
  }

  /// Cache entries belong to one server, database and user.
  static Future<String?> _cacheScope() async {
    final session = await getCurrentSession();
    if (session == null) return null;
    return '${session.serverUrl}|${session.database}|${session.userId}';
  }

  /// Fetch the list of allowed companies (id, name) for the current user.
  /// This performs:
  /// 1) Read user's company_ids
  /// 2) search_read on res.company for id, name
  static Future<List<Map<String, dynamic>>> getAllowedCompaniesList() async {
    final client = await getClientEnsured();
    final session = await getCurrentSession();
    if (session == null) return [];

    final info = await _fetchUserCompanies(client, session.userId);
    final ids = (info['company_ids'] as List<int>? ?? []);
    if (ids.isEmpty) return [];

    /// Use safeCallKwWithoutCompany since we're fetching company list itself
    final companiesRes = await safeCallKwWithoutCompany({
      'model': 'res.company',
      'method': 'search_read',
      'args': [
        [
          ['id', 'in', ids],
        ],
      ],
      'kwargs': {
        'fields': ['id', 'name'],
        'order': 'name asc',
      },
    });

    if (companiesRes is List) {
      return companiesRes.cast<Map<String, dynamic>>();
    }
    return [];
  }

  /// Convenience helper to retrieve companies and the currently selected company id
  /// for populating dropdowns.
  /// Returns a map: { 'companies': List<Map<String,dynamic>>, 'selectedCompanyId': int? }
  static Future<Map<String, dynamic>> getCompaniesForDropdown() async {
    final companies = await getAllowedCompaniesList();
    final selectedId = await getSelectedCompanyId();
    return {'companies': companies, 'selectedCompanyId': selectedId};
  }

  /// Make authenticated HTTP request with retry logic
  Future<http.Response> makeAuthenticatedRequest(
    String url, {
    Map<String, dynamic>? body,
  }) async {
    final session = await getCurrentSession();
    if (session == null) {
      throw Exception('No active Odoo session');
    }

    final headers = {
      'Cookie': 'session_id=${session.sessionId}',
      'Content-Type': 'application/json',
      'Accept':
          'application/pdf,application/octet-stream,application/json;q=0.9,*/*;q=0.8',
      'X-Requested-With': 'XMLHttpRequest',
      'Referer': '${session.serverUrl}/web',
      'User-Agent': 'Mozilla/5.0 (Linux; Android) FlutterApp/1.0',
    };

    http.Response? lastResponse;
    for (int attempt = 1; attempt <= _maxRetries; attempt++) {
      try {
        final uri = Uri.parse(url);
        final future = body != null
            ? http.post(uri, headers: headers, body: jsonEncode(body))
            : http.get(uri, headers: headers);
        final response = await future.timeout(const Duration(seconds: 20));

        /// Check for HTML response (session expired)
        final contentType = response.headers['content-type'] ?? '';
        final isHtml =
            contentType.contains('text/html') ||
            (response.bodyBytes.isNotEmpty &&
                String.fromCharCodes(
                  response.bodyBytes.take(64),
                ).toLowerCase().contains('<!doctype html'));

        if (isHtml && attempt < _maxRetries) {
          await refreshSession();
          final delay = _baseDelay * attempt;
          await Future.delayed(delay);
          continue;
        }

        /// Retry on server errors
        if ([502, 503, 504].contains(response.statusCode) &&
            attempt < _maxRetries) {
          lastResponse = response;
          final delay = _baseDelay * attempt;
          await Future.delayed(delay);
          continue;
        }

        return response;
      } catch (e) {
        if (attempt >= _maxRetries || !_isRetryableError(e)) rethrow;
        final delay = _baseDelay * attempt;
        await Future.delayed(delay);
      }
    }

    if (lastResponse != null) return lastResponse;
    throw Exception('Request to $url failed after $_maxRetries attempts');
  }

  /// Get selected company ID from current session or preferences
  static Future<int?> getSelectedCompanyId() async {
    /// First check if we have it in the cached session
    final session = await getCurrentSession();
    if (session?.companyId != null) {
      return session!.companyId;
    }

    /// Fallback to reading from preferences directly
    try {
      final prefs = await SharedPreferences.getInstance();
      return prefs.getInt('selected_company_id');
    } catch (_) {
      return null;
    }
  }

  /// Get selected allowed company IDs from current session or preferences
  static Future<List<int>> getSelectedAllowedCompanyIds() async {
    /// First check if we have it in the cached session
    final session = await getCurrentSession();
    if (session != null && session.allowedCompanyIds.isNotEmpty) {
      return session.allowedCompanyIds;
    }

    /// Fallback to reading from preferences directly
    try {
      final prefs = await SharedPreferences.getInstance();
      final raw = prefs.getStringList('selected_allowed_company_ids') ?? [];
      return raw.map((e) => int.tryParse(e) ?? -1).where((e) => e > 0).toList();
    } catch (_) {
      return [];
    }
  }

  /// Update company selection in current session
  static Future<void> updateCompanySelection({
    required int companyId,
    required List<int> allowedCompanyIds,
  }) async {
    final session = await getCurrentSession();
    if (session == null) {
      return;
    }

    /// Ensure selected company is in allowed companies
    List<int> finalAllowedIds = [...allowedCompanyIds];
    if (!finalAllowedIds.contains(companyId)) {
      finalAllowedIds.add(companyId);
    }

    /// Update session with new company info
    final updatedSession = session.copyWith(
      selectedCompanyId: companyId,
      allowedCompanyIds: finalAllowedIds,
    );

    _cachedSession = updatedSession;
    await updatedSession.saveToPrefs();
    // Every held answer was read in the old company's context.
    RpcMemo.invalidate();

    _onSessionUpdated?.call(updatedSession);
  }

  /// Clear company selection from session
  static Future<void> clearCompanySelection() async {
    final session = await getCurrentSession();
    if (session == null) return;

    final updatedSession = session.copyWith(
      selectedCompanyId: null,
      allowedCompanyIds: [],
    );

    _cachedSession = updatedSession;
    await updatedSession.saveToPrefs();

    _onSessionUpdated?.call(updatedSession);
  }

  /// Call Odoo method with company context
  /// Automatically injects company_id and allowed_company_ids into the request context
  static Future<dynamic> callKwWithCompany(
    Map<String, dynamic> payload, {
    int? companyId,
    List<int>? allowedCompanyIds,
    Duration? timeout,
  }) async {
    final map = Map<String, dynamic>.from(payload);

    Map<String, dynamic> kwargs = {};
    final rawKwargs = map['kwargs'];
    if (rawKwargs is Map) {
      kwargs = rawKwargs.map((key, value) => MapEntry(key.toString(), value));
    }

    Map<String, dynamic> ctx = {};
    final rawCtx = kwargs['context'];
    if (rawCtx is Map) {
      ctx = rawCtx.map((key, value) => MapEntry(key.toString(), value));
    }

    /// Get company info from parameters, session, or preferences (in that order)
    int? selectedCompany = companyId;
    List<int>? allowed = allowedCompanyIds;

    if (selectedCompany == null || allowed == null) {
      final session = await getCurrentSession();
      selectedCompany ??= session?.companyId ?? await getSelectedCompanyId();
      allowed ??= session?.allowedCompanyIds.isNotEmpty == true
          ? session!.allowedCompanyIds
          : await getSelectedAllowedCompanyIds();
    }

    if (selectedCompany != null) {
      ctx['company_id'] = selectedCompany;

      /// Ensure selected company is in allowed companies
      List<int> finalAllowed = [...(allowed ?? [])];
      if (!finalAllowed.contains(selectedCompany)) {
        finalAllowed.add(selectedCompany);
      }

      /// Deduplicate and set
      ctx['allowed_company_ids'] = <int>{...finalAllowed}.toList();
    }

    kwargs['context'] = ctx;
    map['kwargs'] = kwargs;

    // Portal users have no ACL on the HR models, so for them the same question
    // is answered by the grant-checked Kormi endpoints instead — in the shape
    // call_kw would have returned, which is what lets every existing screen
    // work unchanged for both kinds of user. Internal users fall straight
    // through: `handle` returns null before doing anything.
    final bridged = await KormiCallKwBridge.handle(map);
    if (bridged != null) return bridged.value;

    Future<dynamic> live() async => normalizeBinaries(
      timeout == null
          ? await callWithSession((client) => client.callKw(map))
          : await callWithSession(
              (client) => client.callKw(map),
              timeout: timeout,
            ),
    );
    if (!_isReadMethod(map['method'])) {
      // A write has just changed something, so nothing held in memory can be
      // trusted to describe the server any more.
      RpcMemo.invalidate();
      return live();
    }
    final scope = await _cacheScope();
    if (scope == null) return live();
    final key = '$scope|kw:${jsonEncode(map)}';
    return RpcMemo.run(
      key,
      () => OfflineCache.guard(
        scope,
        'kw:${jsonEncode(map)}',
        live,
        online: ConnectivityService.instance.online.value,
      ),
    );
  }

  /// Logout and clear session
  static Future<void> logout() async {
    /// Clear password from secure storage
    final session = _cachedSession ?? await getCurrentSession();

    // Logging out on the device must also end the session on the server.
    // Before this, nothing called /web/session/destroy, so a copied session
    // cookie kept working after "logout". Best-effort with a timeout: an
    // offline logout still has to clear local state below.
    try {
      final client =
          _client ??
          (session != null
              ? OdooClient(session.serverUrl, sessionId: session.odooSession)
              : null);
      await client?.destroySession().timeout(const Duration(seconds: 5));
    } catch (_) {}
    if (session?.userId != null) {
      await SecureStorageService.instance.deletePassword(
        'session_password_${session!.userId}',
      );
    }

    try {
      await CookieManager.instance().deleteAllCookies();
    } catch (_) {}
    _client = null;
    _cachedSession = null;
    _isRefreshing = false;
    _lastAuthTime = null;

    // Forget the detected plane and grant, so the next person to sign in on
    // this device is not judged by the previous person's permissions.
    KormiAccess.reset();

    ConnectivityService.instance.setCurrentServerUrl(null);

    final prefs = await SharedPreferences.getInstance();

    /// Only remove session-related keys to preserve app settings
    const keysToRemove = [
      'sessionId',
      'userLogin',
      'database',
      'serverUrl',
      'userId',
      'expiresAt',
      'isLoggedIn',
      'selected_company_id',
      'selected_allowed_company_ids',
      // The cached profile is not keyed by user: left behind, the next person
      // to sign in on this device sees the previous person's name and contact
      // details, and their queued offline edits would replay under the new
      // session.
      'user_profile',
      'user_profile_write_date',
      'user_profile_pending_users',
      'user_profile_pending_partner',
    ];

    for (final key in keysToRemove) {
      await prefs.remove(key);
    }

    // Cached HR data belongs to the person who just left.
    await OfflineCache.clearAll();
    RpcMemo.invalidate();
    // No reminder of the previous person may keep firing on this phone.
    await KormiNotificationService.instance.clearAll();

    _onSessionCleared?.call();
  }

  /// Clear cached client
  static void clearClientCache() {
    _client = null;
    _lastAuthTime = null;
  }

  /// Get last used server URL
  static Future<String?> getLastServerUrl() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getString('lastServerUrl');
  }

  /// Get last used database
  static Future<String?> getLastDatabase() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getString('lastDatabase');
  }

  /// Set last server info
  static Future<void> setLastServerInfo({
    required String serverUrl,
    required String database,
  }) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('lastServerUrl', serverUrl);
    await prefs.setString('lastDatabase', database);
  }

  static Future<void> saveSessionFromExistingSession(
    OdooClient client,
    OdooSession session,
    String serverUrl,
    String password,
  ) async {
    final sessionData = AppSessionData(
      odooSession: session,
      password: password,

      ///  no password
      serverUrl: serverUrl,
      database: session.dbName,
      expiresAt: DateTime.now().add(const Duration(hours: 24)),
      selectedCompanyId: session.companyId,
      isStockUser: false,
      allowedCompanyIds: session.allowedCompanies.map((s) => s.id).toList(),
    );

    await sessionData.saveToPrefs();

    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('lastServerUrl', serverUrl);
    await prefs.setString('lastDatabase', session.dbName);

    _client = client;
    _cachedSession = sessionData;
    _lastAuthTime = DateTime.now();

    ConnectivityService.instance.setCurrentServerUrl(serverUrl);
    _onSessionUpdated?.call(sessionData);
  }
}
