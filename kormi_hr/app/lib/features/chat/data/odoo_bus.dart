import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math';

import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:flutter/foundation.dart';

import 'chat_api.dart';

/// One notification from Odoo's bus: a type and its payload.
class BusEvent {
  const BusEvent(this.type, this.payload);
  final String type;
  final Map<String, Object?> payload;

  int? get channelId {
    final v = payload['channel_id'];
    return v is num ? v.toInt() : null;
  }
}

/// A live connection to Odoo's `/websocket`, the same one Odoo's web client
/// uses. It carries new messages, typing, receipts, call signalling and keeps
/// this person "online" for their colleagues.
///
/// Three things Odoo insists on, each read from its bus/websocket.py:
/// * the `Origin` header must match the server, or the session is silently
///   downgraded to an anonymous one that receives nothing;
/// * a client sending a User-Agent must name the server's own worker version
///   (`18.0-7`, `19.0-2`, `saas-19.5-1`…), or it is closed as outdated — the
///   server tells us its version in `/chat/settings`;
/// * presence is `update_presence` with `{inactivity_period}` — plus an
///   `im_status_ids_by_model` map on 18, which 19 and 20 reject.
class OdooBus {
  OdooBus._();
  static final OdooBus instance = OdooBus._();

  final _events = StreamController<BusEvent>.broadcast();
  Stream<BusEvent> get events => _events.stream;

  /// True while the socket is open.
  final ValueNotifier<bool> connected = ValueNotifier(false);

  WebSocket? _socket;
  StreamSubscription? _sub;
  Timer? _presenceTimer;
  Timer? _retryTimer;
  int _lastId = 0;
  StreamSubscription<List<ConnectivityResult>>? _netSub;
  int _attempt = 0;
  bool _wanted = false;
  String? _version;
  int _odooMajor = 0;

  /// Open (or keep open) the connection. Safe to call repeatedly.
  ///
  /// [lastId] is where a first connection starts reading (the server's
  /// newest id). From 0, Odoo 20 sends the whole day's events again — old
  /// call rings included. A reconnect keeps its own position, so events
  /// missed while the socket was down still arrive.
  Future<void> start({
    String? version,
    int odooMajor = 0,
    int lastId = 0,
  }) async {
    _wanted = true;
    _netSub ??= Connectivity().onConnectivityChanged.listen((r) {
      if (r.any((c) => c != ConnectivityResult.none)) reconnectNow();
    });
    if (_lastId == 0 && lastId > 0) _lastId = lastId;
    if (version != null) _version = version;
    if (odooMajor > 0) _odooMajor = odooMajor;
    if (_socket != null) return;
    await _connect();
  }

  /// The network is back: connect now instead of waiting out the backoff,
  /// which after a long outage had grown to 30 s — messages, rings and a
  /// call's reconnection all wait on this socket.
  void reconnectNow() {
    if (!_wanted || _socket != null) return;
    _retryTimer?.cancel();
    _attempt = 0;
    _connect();
  }

  /// Close and stay closed until [start] is called again.
  Future<void> stop() async {
    _wanted = false;
    _retryTimer?.cancel();
    await _close();
  }

  Future<void> _connect() async {
    final s = await ChatApi.session();
    if (s == null || !_wanted) return;
    final ws = s.base.replaceFirst(RegExp(r'^http'), 'ws');
    final url = _version == null
        ? '$ws/websocket'
        : '$ws/websocket?version=${Uri.encodeQueryComponent(_version!)}';
    try {
      final socket = await WebSocket.connect(
        url,
        headers: {'Cookie': 'session_id=${s.sessionId}', 'Origin': s.base},
      ).timeout(const Duration(seconds: 15));
      socket.pingInterval = const Duration(seconds: 25);
      _socket = socket;
      _attempt = 0;
      connected.value = true;
      _sub = socket.listen(
        _onData,
        onDone: _onClosed,
        onError: (_) => _onClosed(),
      );
      // check_outdated: required by Odoo 20 (a KeyError there otherwise, and
      // the socket receives nothing); 18 and 19 ignore it.
      _send('subscribe', {
        'channels': <Object>[],
        'last': _lastId,
        'check_outdated': false,
      });
      _sendPresence();
      _presenceTimer?.cancel();
      _presenceTimer = Timer.periodic(
        const Duration(seconds: 30),
        (_) => _sendPresence(),
      );
    } catch (e) {
      if (kDebugMode) debugPrint('kormi bus: connect failed: $e');
      _onClosed();
    }
  }

  void _onData(dynamic raw) {
    if (raw is! String) return;
    final Object? decoded;
    try {
      decoded = jsonDecode(raw);
    } catch (_) {
      return;
    }
    if (decoded is! List) return;
    for (final item in decoded) {
      if (item is! Map) continue;
      final id = item['id'];
      if (id is num && id > _lastId) _lastId = id.toInt();
      final message = item['message'];
      if (message is! Map) continue;
      final type = message['type'];
      final payload = message['payload'];
      if (type is! String) continue;
      _events.add(
        BusEvent(
          type,
          payload is Map
              ? Map<String, Object?>.from(payload)
              : <String, Object?>{},
        ),
      );
    }
  }

  void _onClosed() {
    final had = _socket != null;
    _close();
    if (!_wanted) return;
    // Back off 1, 2, 4… up to 30 s, with jitter so a whole office coming
    // back online does not reconnect in lockstep.
    final seconds = min(30, pow(2, _attempt).toInt());
    _attempt++;
    _retryTimer?.cancel();
    _retryTimer = Timer(
      Duration(milliseconds: seconds * 1000 + Random().nextInt(700)),
      _connect,
    );
    if (had && kDebugMode)
      debugPrint('kormi bus: closed, retrying in ${seconds}s');
  }

  Future<void> _close() async {
    _presenceTimer?.cancel();
    await _sub?.cancel();
    _sub = null;
    final s = _socket;
    _socket = null;
    connected.value = false;
    try {
      await s?.close();
    } catch (_) {}
  }

  void _send(String event, Map<String, Object?> data) {
    try {
      _socket?.add(jsonEncode({'event_name': event, 'data': data}));
    } catch (_) {}
  }

  void _sendPresence() {
    _send('update_presence', {
      'inactivity_period': 0,
      if (_odooMajor > 0 && _odooMajor < 19)
        'im_status_ids_by_model': <String, Object>{},
    });
  }
}
