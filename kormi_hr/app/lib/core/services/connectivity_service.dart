import 'dart:async';
import 'dart:io';

import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

/// One answer to "can we reach Odoo right now?".
///
/// "Online" means the Odoo server answers, not that example.com resolves: an
/// Odoo on a local network without internet is fully usable, and a phone on
/// Wi-Fi without internet is not. Every request reports its outcome
/// ([reportSuccess] / [reportNetworkFailure]), so the state changes the moment
/// a call fails; while offline the server is re-checked every [_retryEvery]
/// until it answers, then [onReconnected] fires so screens can refetch.
class ConnectivityService {
  ConnectivityService._();
  static final ConnectivityService instance = ConnectivityService._();

  /// While offline the server is re-checked often, so the app comes back the
  /// moment the network does. While online it is checked rarely: every real
  /// request already reports success or failure through [reportSuccess] and
  /// [reportNetworkFailure], so the probe is only there to notice a link that
  /// died silently — Wi-Fi still associated, router uplink gone. At eight
  /// seconds it was 72% of all traffic the app sent.
  static const _retryWhenOffline = Duration(seconds: 8);
  static const _retryWhenOnline = Duration(seconds: 60);
  static const _probeTimeout = Duration(seconds: 5);

  /// A probe is pointless if a real request answered this recently.
  static const _trustRecentSuccess = Duration(seconds: 30);

  final Connectivity _connectivity = Connectivity();
  final StreamController<bool> _internetController =
      StreamController<bool>.broadcast();
  final StreamController<bool> _serverController =
      StreamController<bool>.broadcast();
  final StreamController<void> _reconnected =
      StreamController<void>.broadcast();

  /// Current state, for widgets (the connection banner) and for the offline
  /// cache's fast path. Optimistic until the first probe says otherwise.
  final ValueNotifier<bool> online = ValueNotifier(true);

  StreamSubscription<List<ConnectivityResult>>? _connectivitySub;
  Timer? _retryTimer;
  Duration? _retryInterval;
  DateTime? _lastSuccess;
  bool _probing = false;
  int _revision = 0;
  String? _currentServerUrl;

  /// Kept for existing listeners; both follow [online].
  Stream<bool> get onInternetChanged => _internetController.stream;
  Stream<bool> get onServerChanged => _serverController.stream;

  /// Fires once each time the server becomes reachable after being offline.
  Stream<void> get onReconnected => _reconnected.stream;

  /// Start monitoring (idempotent).
  void startMonitoring() {
    if (_connectivitySub != null) return;
    _connectivitySub = _connectivity.onConnectivityChanged.listen((_) {
      probeNow();
    });
    _rearm();
    probeNow();
  }

  /// (Re)start the timer at the interval the current state calls for.
  void _rearm() {
    final wanted = online.value ? _retryWhenOnline : _retryWhenOffline;
    if (_retryTimer != null && _retryInterval == wanted) return;
    _retryTimer?.cancel();
    _retryInterval = wanted;
    _retryTimer = Timer.periodic(wanted, (_) => probeNow());
  }

  /// A request reached the server.
  int get requestRevision => _revision;

  void reportSuccess({int? revision}) {
    _lastSuccess = DateTime.now();
    if (revision != null && revision != _revision) return;
    _revision++;
    _setOnline(true);
  }

  /// A request failed on the network (not a server-side error).
  void reportNetworkFailure({int? revision}) {
    if (revision != null && revision != _revision) return;
    _revision++;
    _setOnline(false);
  }

  void _setOnline(bool value) {
    if (online.value == value) {
      _rearm();
      return;
    }
    online.value = value;
    // Offline wants a fast retry, online a slow one.
    _rearm();
    _internetController.add(value);
    _serverController.add(value);
    if (value) _reconnected.add(null);
  }

  /// Check now and update [online].
  Future<void> probeNow() async {
    if (_probing) return;
    // A request got through a moment ago; asking /web/health as well would
    // only add traffic while a page is loading.
    final last = _lastSuccess;
    if (online.value &&
        last != null &&
        DateTime.now().difference(last) < _trustRecentSuccess) {
      return;
    }
    _probing = true;
    final revision = _revision;
    try {
      final reachable = await hasInternetAccess();
      if (revision == _revision) _setOnline(reachable);
    } finally {
      _probing = false;
    }
  }

  /// Returns true if device has any network (wifi/mobile/ethernet)
  Future<bool> isNetworkAvailable() async {
    final List<ConnectivityResult> results = await _connectivity
        .checkConnectivity();
    return results.any((r) => r != ConnectivityResult.none);
  }

  Future<String?> _serverUrl() async {
    if (_currentServerUrl != null) return _currentServerUrl;
    try {
      final prefs = await SharedPreferences.getInstance();
      return prefs.getString('serverUrl');
    } catch (_) {
      return null;
    }
  }

  /// True when the Odoo server (or, before login, the internet) answers.
  Future<bool> hasInternetAccess({String host = 'example.com'}) async {
    if (!await isNetworkAvailable()) return false;
    final url = await _serverUrl();
    if (url != null && url.isNotEmpty) return _serverAnswers(url);
    try {
      final result = await InternetAddress.lookup(host).timeout(_probeTimeout);
      return result.isNotEmpty && result.first.rawAddress.isNotEmpty;
    } catch (_) {
      return false;
    }
  }

  /// Any HTTP reply means the server is reachable, whatever the status:
  /// `/web/health` exists on 18.0/19.0, and a 404 elsewhere still proves the
  /// server is there.
  Future<bool> _serverAnswers(String serverUrl) async {
    try {
      final base = serverUrl.endsWith('/')
          ? serverUrl.substring(0, serverUrl.length - 1)
          : serverUrl;
      final response = await http
          .get(Uri.parse('$base/web/health'))
          .timeout(_probeTimeout);
      // A failed reverse proxy must not trigger a false reconnect loop.
      return response.statusCode >= 200 && response.statusCode < 500;
    } catch (_) {
      return false;
    }
  }

  /// Throws [NoInternetException] when the phone has no network at all.
  /// Deliberately does not require the public internet (see class comment).
  Future<void> ensureInternetOrThrow() async {
    if (!await isNetworkAvailable()) {
      throw NoInternetException(
        'No network connection. Please check Wi‑Fi or mobile data.',
      );
    }
  }

  /// Throws [ServerUnreachableException] unless [serverUrl] answers.
  Future<void> ensureServerReachable(String serverUrl) async {
    if (!await _serverAnswers(serverUrl)) {
      throw ServerUnreachableException(
        'Unable to reach server. Please verify the URL and network.',
      );
    }
  }

  /// Set current server URL to be monitored for reachability. Pass null to clear.
  void setCurrentServerUrl(String? serverUrl) {
    _revision++;
    _currentServerUrl = serverUrl;
    if (serverUrl != null) probeNow();
  }

  /// Returns last known server reachability state.
  bool get lastKnownServerReachable => online.value;
}

class NoInternetException implements Exception {
  final String message;
  NoInternetException(this.message);
  @override
  String toString() => 'NoInternetException: $message';
}

class ServerUnreachableException implements Exception {
  final String message;
  ServerUnreachableException(this.message);
  @override
  String toString() => 'ServerUnreachableException: $message';
}
