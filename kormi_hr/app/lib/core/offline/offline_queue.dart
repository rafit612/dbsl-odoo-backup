import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math';

import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../api/kormi_api.dart';
import '../const/keys/global_keys.dart';
import '../events/workday_refresh_bus.dart';
import '../exceptions/odoo_user_message.dart';
import '../notifications/kormi_notification_service.dart';
import '../services/connectivity_service.dart';
import '../services/odoo_session_manager.dart';
import '../services/offline_cache.dart';

/// Things done without internet that must still reach Odoo: check-in and
/// check-out punches, time-off requests and time-off decisions.
///
/// The user is always asked first ([confirm]). Items are kept on the phone per
/// server, database and user, and sent as soon as the connection is back
/// (reconnect, app start / resume, and every 45 s while anything waits).
/// Punches go to `/attendance/offline_sync`, which stores them at the phone
/// time of the tap and marks them "Offline" for managers; time-off items are
/// replayed through the same calls the screens use online. Every result is
/// reported as a phone notification and a snackbar. A network failure keeps
/// the item for the next try; a refusal from the server removes it and says
/// why.
class OfflineQueue {
  OfflineQueue._();
  static final instance = OfflineQueue._();

  final ValueNotifier<List<Map<String, Object?>>> pending = ValueNotifier(
    const [],
  );
  bool _syncing = false;
  String? _key;
  StreamSubscription<void>? _reconnect;
  Timer? _timer;

  static Future<String?> _scopeKey() async {
    final s = await OdooSessionManager.getCurrentSession();
    if (s == null) return null;
    return 'kormi_offline_queue|${s.serverUrl}|${s.database}|${s.userId}';
  }

  /// Called when someone is signed in (from the notification host).
  Future<void> start() async {
    _key = await _scopeKey();
    await _load();
    _reconnect ??= ConnectivityService.instance.onReconnected.listen(
      (_) => sync(),
    );
    _timer ??= Timer.periodic(const Duration(seconds: 45), (_) {
      if (pending.value.isNotEmpty) sync();
    });
    unawaited(sync());
  }

  /// Signed out: stop, but keep this user's items for their next sign-in.
  void stop() {
    _reconnect?.cancel();
    _reconnect = null;
    _timer?.cancel();
    _timer = null;
    _key = null;
    pending.value = const [];
  }

  Future<void> _load() async {
    final key = _key;
    if (key == null) return;
    final prefs = await SharedPreferences.getInstance();
    try {
      final raw = jsonDecode(prefs.getString(key) ?? '[]');
      pending.value = List.unmodifiable(
        (raw as List).whereType<Map>().map((e) => Map<String, Object?>.from(e)),
      );
    } catch (_) {
      pending.value = const [];
    }
  }

  Future<void> _save(List<Map<String, Object?>> items) async {
    pending.value = List.unmodifiable(items);
    final key = _key ??= await _scopeKey();
    if (key == null) return;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(key, jsonEncode(items));
  }

  int get pendingPunches =>
      pending.value.where((i) => i['kind'] == 'attendance').length;

  /// Keep [payload] for later. [label] is what the user will read when it
  /// syncs ("Check-in at 09:02", "Approve time off · Rumana Akter").
  Future<void> enqueue(
    String kind,
    Map<String, Object?> payload, {
    required String label,
  }) async {
    final item = <String, Object?>{
      'id': _newId(),
      'kind': kind,
      'label': label,
      'created_at': DateTime.now().toUtc().toIso8601String(),
      'payload': payload,
    };
    await _save([...pending.value, item]);
  }

  static String _newId() {
    final r = Random.secure();
    return List.generate(
      16,
      (_) => r.nextInt(256).toRadixString(16).padLeft(2, '0'),
    ).join();
  }

  /// Ask before keeping something for later. True when the user agreed.
  static Future<bool> confirm({
    BuildContext? context,
    required String title,
    required String body,
    required String action,
  }) async {
    final ctx = (context != null && context.mounted)
        ? context
        : navigatorKey.currentContext;
    if (ctx == null) return false;
    return await showDialog<bool>(
          context: ctx,
          builder: (dialogContext) => AlertDialog(
            icon: const Icon(Icons.cloud_off_rounded, size: 32),
            title: Text(title, textAlign: TextAlign.center),
            content: Text(body),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(dialogContext, false),
                child: const Text('Cancel'),
              ),
              FilledButton(
                onPressed: () => Navigator.pop(dialogContext, true),
                child: Text(action),
              ),
            ],
          ),
        ) ==
        true;
  }

  /// Send everything waiting. Safe to call any time.
  Future<void> sync() async {
    if (_syncing ||
        pending.value.isEmpty ||
        !ConnectivityService.instance.online.value)
      return;
    _syncing = true;
    final batch = [...pending.value];
    final keep = <Map<String, Object?>>[];
    try {
      final punches = batch.where((i) => i['kind'] == 'attendance').toList();
      if (punches.isNotEmpty) await _syncPunches(punches, keep);
      for (final item in batch.where((i) => i['kind'] != 'attendance')) {
        try {
          final refusal = await _runLeave(item);
          _report(item, refusal == null, refusal);
        } catch (e) {
          if (OfflineCache.isNetworkError(e)) {
            keep.add(item);
          } else {
            _report(
              item,
              false,
              odooUserMessage(e) ?? 'The server refused this.',
            );
          }
        }
      }
    } finally {
      // Items added while this ran are kept too.
      final sent = batch.map((i) => i['id']).toSet();
      await _save([
        ...keep,
        ...pending.value.where((i) => !sent.contains(i['id'])),
      ]);
      _syncing = false;
    }
  }

  Future<void> _syncPunches(
    List<Map<String, Object?>> punches,
    List<Map<String, Object?>> keep,
  ) async {
    final result = await KormiApi.offlineSync([
      for (final p in punches)
        {
          ...Map<String, Object?>.from(p['payload'] as Map),
          'client_ref': p['id'],
        },
    ]);
    if (!result.ok) {
      const retry = {
        'network_error',
        'server_error',
        'endpoint_missing',
        'bad_response',
      };
      if (retry.contains(result.error)) {
        keep.addAll(punches);
      } else {
        for (final p in punches) {
          _report(p, false, result.displayMessage);
        }
      }
      return;
    }
    final byRef = {
      for (final r
          in (result.data['results'] as List? ?? const []).whereType<Map>())
        '${r['client_ref']}': r,
    };
    var applied = false;
    for (final p in punches) {
      final r = byRef['${p['id']}'];
      if (r == null || r['status'] == 'error') {
        keep.add(p);
        continue;
      }
      final done = r['status'] == 'applied' || r['status'] == 'duplicate';
      applied |= done;
      _report(
        p,
        done,
        done ? null : '${r['message'] ?? 'Refused by the server.'}',
      );
    }
    if (applied) WorkdayRefreshBus.notify();
  }

  /// Returns null when done, or the server's reason when it refused.
  /// Throws on a network failure (the item is then kept).
  Future<String?> _runLeave(Map<String, Object?> item) async {
    final p = Map<String, Object?>.from(item['payload'] as Map);
    KormiResult? kormi;
    if (item['kind'] == 'leave_request') {
      if (p['plane'] == 'portal') {
        kormi = await KormiApi.requestLeave(
          typeId: (p['leave_type_id'] as num).toInt(),
          from: '${p['date_from']}',
          to: '${p['date_to']}',
          description: p['description'] as String?,
        );
      } else {
        await OdooSessionManager.callKwWithCompany({
          'model': 'hr.leave',
          'method': 'create',
          'args': [p['values']],
          'kwargs': {},
        });
      }
    } else if (item['kind'] == 'leave_decision') {
      final id = (p['leave_id'] as num?)?.toInt() ?? 0;
      final refuse = p['action'] == 'refuse';
      switch (p['plane']) {
        case 'portal':
          kormi = await KormiApi.approveLeave(id, refuse: refuse);
        case 'notification':
          kormi = await KormiApi.notificationsAct(
            (p['notification_id'] as num).toInt(),
            refuse: refuse,
          );
        default:
          await OdooSessionManager.callKwWithCompany({
            'model': 'hr.leave',
            'method': '${p['method']}',
            'args': [
              [id],
            ],
            'kwargs': {},
          });
      }
    }
    if (kormi != null && !kormi.ok) {
      if (kormi.error == 'network_error')
        throw const SocketException('offline');
      return kormi.displayMessage;
    }
    return null;
  }

  void _report(Map<String, Object?> item, bool done, String? reason) {
    final label = '${item['label']}';
    final title = done ? 'Sent to Odoo: $label' : 'Could not record: $label';
    final body = done
        ? 'Your offline action has been recorded.'
        : (reason ?? 'The server refused it.');
    KormiNotificationService.instance.showNow(
      key: 'offline-${item['id']}',
      title: title,
      body: body,
    );
    scaffoldMessengerKey.currentState?.showSnackBar(
      SnackBar(content: Text('$title\n$body')),
    );
  }
}
