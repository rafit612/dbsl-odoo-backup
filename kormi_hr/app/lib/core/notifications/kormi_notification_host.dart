import 'dart:async';

import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../features/recruitment/recruitment_pages.dart';
import '../api/kormi_api.dart';
import '../api/kormi_plane.dart';
import '../const/keys/global_keys.dart';
import '../services/session_service.dart';
import '../offline/offline_queue.dart';
import 'kormi_notification_service.dart';

/// Sits above every screen (like the connection banner) and, while someone is
/// signed in:
///  * polls the Kormi feed on sign-in, on resume and every minute;
///  * puts new time-off events in the phone's notification bar;
///  * pops up unread requests / decisions (Approve / Refuse only when the
///    server says this user may act) and upcoming holidays / mandatory days
///    (once per day off, until dismissed);
///  * schedules holiday reminders on the phone.
/// A server without the notifications endpoint simply gets nothing.
class KormiNotificationHost extends StatefulWidget {
  const KormiNotificationHost({super.key, required this.child});

  final Widget child;

  @override
  State<KormiNotificationHost> createState() => _KormiNotificationHostState();
}

class _KormiNotificationHostState extends State<KormiNotificationHost>
    with WidgetsBindingObserver {
  final _session = SessionService.instance;
  final _service = KormiNotificationService.instance;
  Timer? _timer;
  bool _active = false;
  bool _refreshing = false;
  bool _showing = false;
  final _queue = <_Popup>[];
  // Everything already queued, shown or answered this session. A minute's
  // poll can land while a pop-up is open (it is still unread on the server
  // until answered) and must not queue it a second time.
  final _handled = <String>{};

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _session.addListener(_onSession);
    WidgetsBinding.instance.addPostFrameCallback((_) => _onSession());
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _session.removeListener(_onSession);
    _timer?.cancel();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed && _active) _refresh();
  }

  String? get _scope {
    final s = _session.currentSession;
    if (s == null) return null;
    return '${s.serverUrl}|${s.database}|${s.odooSession.userId}';
  }

  Future<void> _onSession() async {
    final signedIn = _session.hasValidSession;
    if (signedIn && !_active) {
      _active = true;
      // Offline punches / time-off actions waiting on this phone.
      unawaited(OfflineQueue.instance.start());
      await _service.init();
      // Let the home screen settle before anything pops up.
      await Future<void>.delayed(const Duration(seconds: 3));
      if (!mounted || !_session.hasValidSession) return;
      await _service.requestPermission();
      await _refresh();
      _timer = Timer.periodic(const Duration(minutes: 1), (_) => _refresh());
    } else if (!signedIn && _active) {
      _active = false;
      _timer?.cancel();
      _queue.clear();
      _handled.clear();
      OfflineQueue.instance.stop();
      await _service.clearAll();
    }
  }

  Future<void> _refresh() async {
    final scope = _scope;
    if (_refreshing || scope == null) return;
    _refreshing = true;
    try {
      final result = await KormiApi.notificationsFeed();
      if (!result.ok || !mounted) return;
      final prefs = await SharedPreferences.getInstance();
      final seenKey = 'kormi_notif_seen|$scope';
      final dismissedKey = 'kormi_reminder_dismissed|$scope';
      final lastSeen = prefs.getInt(seenKey) ?? 0;
      final dismissed = (prefs.getStringList(dismissedKey) ?? const []).toSet();
      final batchesKey = 'kormi_applicants_seen|$scope';
      final batchesSeen = (prefs.getStringList(batchesKey) ?? const []).toSet();
      final batchesNow = <String>{};

      final items = (result.data['notifications'] as List? ?? const [])
          .whereType<Map>()
          .map((e) => Map<String, Object?>.from(e))
          .toList();
      var newest = lastSeen;
      for (final n in items) {
        final id = (n['id'] as num?)?.toInt() ?? 0;
        if (id > newest) newest = id;
        if (n['read'] == true) continue;
        if (n['kind'] == 'new_applicants') {
          // One notification per batch of CVs: when more arrive before it is
          // read, the server updates the same row with a higher count. The
          // bar entry is replaced (same key) and the pop-up shows once with
          // the latest count, never one per applicant.
          final batch = '$id:${n['count']}';
          batchesNow.add(batch);
          if (!batchesSeen.contains(batch)) {
            await _service.showNow(
              key: 'kormi-notification-$id',
              title: '${n['title']}',
              body: '${n['body']}',
              payload: 'recruitment',
            );
          }
          if (n['popup'] == true && _handled.add('n:$batch')) {
            _queue.removeWhere((p) => p.notificationId == id);
            _queue.add(_Popup.notification(n));
          }
          continue;
        }
        if (id > lastSeen) {
          await _service.showNow(
            key: 'kormi-notification-$id',
            title: '${n['title']}',
            body: '${n['body']}',
            payload: 'notification:$id',
          );
        }
        if (n['popup'] == true && _handled.add('n:$id')) {
          _queue.add(_Popup.notification(n));
        }
      }
      if (newest != lastSeen) await prefs.setInt(seenKey, newest);
      await prefs.setStringList(batchesKey, batchesNow.toList());

      final reminders = (result.data['reminders'] as List? ?? const [])
          .whereType<Map>()
          .map((e) => Map<String, Object?>.from(e))
          .toList();
      await _service.scheduleReminders(reminders);
      for (final r in reminders) {
        final key = '${r['key']}';
        if (r['popup'] == true &&
            !dismissed.contains(key) &&
            _handled.add('r:$key')) {
          _queue.add(_Popup.reminder(r));
        }
      }
      _drain(prefs, dismissedKey);
    } catch (_) {
      // Notifications are best effort; a failed poll retries next minute.
    } finally {
      _refreshing = false;
    }
  }

  Future<void> _drain(SharedPreferences prefs, String dismissedKey) async {
    if (_showing || _queue.isEmpty) return;
    final context = navigatorKey.currentContext;
    if (context == null || !_session.hasValidSession) return;
    _showing = true;
    final popup = _queue.removeAt(0);
    final action = await showDialog<String>(
      context: context,
      barrierDismissible: false,
      builder: (dialogContext) => _PopupDialog(popup: popup),
    );
    if (popup.reminderKey != null) {
      final dismissed = (prefs.getStringList(dismissedKey) ?? <String>[])
        ..add(popup.reminderKey!);
      await prefs.setStringList(dismissedKey, dismissed);
    } else if (popup.notificationId != null) {
      final id = popup.notificationId!;
      if (action == 'approve' || action == 'refuse') {
        final result = await KormiApi.notificationsAct(
          id,
          refuse: action == 'refuse',
        );
        if (result.error == 'network_error') {
          // Already confirmed by tapping the button: keep it for later.
          await OfflineQueue.instance.enqueue(
            'leave_decision',
            {'plane': 'notification', 'notification_id': id, 'action': action},
            label:
                '${action == 'refuse' ? 'Refuse' : 'Approve'}: ${popup.title}',
          );
        }
        scaffoldMessengerKey.currentState?.showSnackBar(
          SnackBar(
            content: Text(
              result.ok
                  ? (action == 'approve'
                        ? 'Time off approved'
                        : 'Time off refused')
                  : result.error == 'network_error'
                  ? 'No internet — your decision is saved and will be sent when you are back online.'
                  : result.displayMessage,
            ),
          ),
        );
      } else {
        // Answered: a newer copy of the same batch still queued is stale.
        _queue.removeWhere((p) => p.notificationId == id);
        await KormiApi.notificationsRead(ids: [id]);
        if (action == 'view') {
          navigatorKey.currentState?.push(
            MaterialPageRoute(
              builder: (_) =>
                  const RecruitmentApplicationsPage(title: 'All applications'),
            ),
          );
        }
      }
    }
    _showing = false;
    if (mounted) _drain(prefs, dismissedKey);
  }

  @override
  Widget build(BuildContext context) => widget.child;
}

class _Popup {
  _Popup.notification(Map<String, Object?> n)
    : notificationId = (n['id'] as num?)?.toInt(),
      reminderKey = null,
      kind = '${n['kind']}',
      title = '${n['title']}',
      body = '${n['body']}',
      canAct = n['can_act'] == true;

  _Popup.reminder(Map<String, Object?> r)
    : notificationId = null,
      reminderKey = '${r['key']}',
      kind = '${r['kind']}',
      title = '${r['title']}',
      body = _when(r),
      canAct = false;

  final int? notificationId;
  final String? reminderKey;
  final String kind;
  final String title;
  final String body;
  final bool canAct;

  static String _when(Map<String, Object?> r) {
    final days = (r['days_until'] as num?)?.toInt() ?? 0;
    final when = days == 0
        ? 'Today'
        : days == 1
        ? 'Tomorrow'
        : 'In $days days';
    return '$when · ${r['body']}';
  }

  IconData get icon => switch (kind) {
    'holiday' => Icons.celebration_outlined,
    'mandatory_day' => Icons.event_busy_outlined,
    'leave_request' => Icons.pending_actions_outlined,
    'new_applicants' => Icons.person_search_outlined,
    _ => Icons.event_available_outlined,
  };
}

class _PopupDialog extends StatelessWidget {
  const _PopupDialog({required this.popup});
  final _Popup popup;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return AlertDialog(
      icon: Icon(popup.icon, color: theme.colorScheme.primary, size: 32),
      title: Text(popup.title, textAlign: TextAlign.center),
      content: Text(
        popup.body,
        textAlign: TextAlign.center,
        style: theme.textTheme.bodyMedium,
      ),
      actionsAlignment: MainAxisAlignment.center,
      actions: popup.canAct
          ? [
              TextButton(
                onPressed: () => Navigator.pop(context, 'later'),
                child: const Text('Later'),
              ),
              OutlinedButton(
                onPressed: () => Navigator.pop(context, 'refuse'),
                child: const Text('Refuse'),
              ),
              FilledButton(
                onPressed: () => Navigator.pop(context, 'approve'),
                child: const Text('Approve'),
              ),
            ]
          : popup.kind == 'new_applicants' && KormiAccess.canViewRecruitment
          ? [
              TextButton(
                onPressed: () => Navigator.pop(context, 'ok'),
                child: const Text('Later'),
              ),
              FilledButton(
                onPressed: () => Navigator.pop(context, 'view'),
                child: const Text('View applications'),
              ),
            ]
          : [
              FilledButton(
                onPressed: () => Navigator.pop(context, 'ok'),
                child: const Text('Got it'),
              ),
            ],
    );
  }
}
