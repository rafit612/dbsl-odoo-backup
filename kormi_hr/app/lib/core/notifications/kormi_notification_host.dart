import 'dart:async';
import '../services/kormi_push_service.dart';

import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../features/call/call_manager.dart';
import '../../features/chat/data/chat_store.dart';
import '../../features/chat/widgets/chat_widgets.dart';
import '../../features/recruitment/recruitment_pages.dart';
import '../api/kormi_api.dart';
import '../api/kormi_plane.dart';
import '../const/keys/global_keys.dart';
import '../services/session_service.dart';
import '../offline/offline_queue.dart';
import 'kormi_notification_center.dart';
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
    // A notification tapped in the phone's tray, whether the app was open,
    // in the background or closed, opens the notifications page.
    // A chat message notification opens that chat instead.
    _taps = _service.taps.stream.listen(_onTap);
    KormiNotificationCenter.homeReady.addListener(_onHome);
    KormiPushService.onOpened = _openWhenSignedIn;
    KormiPushService.onOpenChat = _openChat;
  }

  StreamSubscription<String?>? _taps;
  bool _openPending = false;
  int? _chatPending;

  void _onTap(String? payload) {
    final chat = _chatFrom(payload);
    if (chat != null) {
      _openChat(chat);
    } else {
      _openWhenSignedIn();
    }
  }

  int? _chatFrom(String? payload) =>
      payload != null && payload.startsWith('chat:')
      ? int.tryParse(payload.substring(5))
      : null;

  bool get _homeUp =>
      _session.hasValidSession &&
      KormiNotificationCenter.homeReady.value &&
      navigatorKey.currentState != null;

  void _openChat(int channelId) {
    if (_homeUp) {
      _service.clearChat(channelId);
      unawaited(ChatStore.instance.openChannel(channelId));
    } else {
      _chatPending = channelId;
    }
  }

  /// Home has just appeared: anything held back can be shown now.
  void _onHome() {
    if (!KormiNotificationCenter.homeReady.value || !_active) return;
    final chat = _chatPending;
    if (chat != null) {
      _chatPending = null;
      _openChat(chat);
    } else if (_openPending) {
      _openPending = false;
      unawaited(KormiNotificationCenter.openPage());
    }
    _refresh();
  }

  /// Open the list now if someone is signed in; otherwise as soon as they
  /// are, since a tap can wake the app before the session is restored.
  void _openWhenSignedIn() {
    if (_session.hasValidSession &&
        KormiNotificationCenter.homeReady.value &&
        navigatorKey.currentState != null) {
      KormiNotificationCenter.openPage();
    } else {
      _openPending = true;
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _session.removeListener(_onSession);
    _timer?.cancel();
    _taps?.cancel();
    KormiNotificationCenter.homeReady.removeListener(_onHome);
    KormiPushService.onOpened = null;
    KormiPushService.onOpenChat = null;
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
      if (await _service.launchedFromTap()) {
        final chat = _chatFrom(await _service.launchPayload());
        if (chat != null) {
          _chatPending = chat;
        } else {
          _openPending = true;
        }
      }
      // Let the home screen settle before anything pops up.
      await Future<void>.delayed(const Duration(seconds: 3));
      if (!mounted || !_session.hasValidSession) return;
      await _service.requestPermission();
      if (_openPending && KormiNotificationCenter.homeReady.value) {
        _openPending = false;
        unawaited(KormiNotificationCenter.openPage());
      }
      // Push runs on this company's own Firebase project, so the values come
      // from its Odoo. After the permission prompt, so the token is asked for
      // once the person has already said yes.
      unawaited(KormiPushService.configureFromServer());
      // Chat and calls: the websocket, the conversation list, and ringing.
      unawaited(
        ChatStore.instance.start().then((_) => CallManager.instance.init()),
      );
      await _refresh();
      _timer = Timer.periodic(const Duration(minutes: 1), (_) => _refresh());
    } else if (!signedIn && _active) {
      _active = false;
      _timer?.cancel();
      _queue.clear();
      _handled.clear();
      _showing = false;
      OfflineQueue.instance.stop();
      await _service.clearAll();
      KormiNotificationCenter.unread.value = 0;
      // Stop this phone being sent the previous person's notifications, and
      // forget the company's Firebase values.
      await KormiPushService.signOut();
      if (CallManager.instance.busy) await CallManager.instance.hangUp();
      await ChatStore.instance.stop();
      resetChatAuth();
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
      // Odoo's own inbox has its own numbering ("m<id>"), so its own mark.
      final inboxKey = 'kormi_notif_inbox_seen|$scope';
      final inboxSeen = prefs.getInt(inboxKey);
      var inboxNewest = inboxSeen ?? 0;
      final unread = result.data['unread'];
      if (unread is num) {
        KormiNotificationCenter.unread.value = unread.toInt();
      }
      // Notifications already shown in a summary. They stay unread — the
      // bell and the list still show them — but never pop up again, which is
      // what made the old dialogs come back on every launch.
      final poppedKey = 'kormi_notif_popped|$scope';
      final popped = (prefs.getStringList(poppedKey) ?? const []).toSet();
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
        if (n['source'] == 'odoo') {
          // Odoo inbox messages go to the phone's tray once; activities are
          // to-dos on the page, not alerts. On the first poll nothing old is
          // replayed — the mark just starts at the newest.
          final raw = '${n['id']}';
          final inboxId = raw.startsWith('m')
              ? int.tryParse(raw.substring(1)) ?? 0
              : 0;
          if (inboxId > inboxNewest) inboxNewest = inboxId;
          if (inboxSeen != null && inboxId > inboxSeen && n['read'] != true) {
            await _service.showNow(
              key: 'kormi-odoo-$inboxId',
              title: '${n['title']}',
              body: '${n['body']}',
              payload: 'notification:$raw',
            );
          }
          continue;
        }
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
          if (n['popup'] == true &&
              !popped.contains('n:$batch') &&
              _handled.add('n:$batch')) {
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
        if (n['popup'] == true &&
            !popped.contains('n:$id') &&
            _handled.add('n:$id')) {
          _queue.add(_Popup.notification(n));
        }
      }
      if (newest != lastSeen) await prefs.setInt(seenKey, newest);
      if (inboxNewest != (inboxSeen ?? -1)) {
        await prefs.setInt(inboxKey, inboxNewest);
      }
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
      _drain(prefs, dismissedKey, poppedKey);
    } catch (error, stack) {
      // Notifications are best effort; a failed poll retries next minute.
      // Logged, though: swallowed silently, a bug here looks exactly like
      // "no notifications".
      debugPrint('kormi: notification poll failed: $error\n$stack');
    } finally {
      _refreshing = false;
    }
  }

  Future<void> _drain(
    SharedPreferences prefs,
    String dismissedKey,
    String poppedKey,
  ) async {
    if (_showing || _queue.isEmpty) return;
    // Nothing pops up until home is on screen; _onHome drains then.
    if (!KormiNotificationCenter.homeReady.value) return;
    final context = navigatorKey.currentContext;
    if (context == null || !_session.hasValidSession) return;

    // Already looking at the list: nothing needs to pop up over it.
    if (KormiNotificationCenter.isOpen) {
      await _retire(List.of(_queue), prefs, dismissedKey, poppedKey);
      _queue.clear();
      return;
    }

    // One pop-up is useful. Several in a row, each to be dismissed before
    // the next, is a chore — so more than one becomes a single summary that
    // leads to the list, where they can be read and answered together.
    if (_queue.length > 1) {
      _showing = true;
      final batch = List.of(_queue);
      _queue.clear();
      final open = await showDialog<bool>(
        context: context,
        barrierDismissible: false,
        builder: (_) => _SummaryDialog(popups: batch),
      );
      _showing = false;
      if (open == null) {
        // Nobody answered: the dialog went with the route under it — the
        // splash handing over to home does that. Keep them for next time
        // rather than counting them as seen.
        _queue.insertAll(0, batch);
        return;
      }
      await _retire(batch, prefs, dismissedKey, poppedKey);
      if (open) unawaited(KormiNotificationCenter.openPage());
      return;
    }

    _showing = true;
    final popup = _queue.removeAt(0);
    final action = await showDialog<String>(
      context: context,
      barrierDismissible: false,
      builder: (dialogContext) => _PopupDialog(popup: popup),
    );
    if (action == null) {
      // Not an answer — the dialog was removed with its route. Before this
      // the notification was marked read anyway and never seen again.
      _queue.insert(0, popup);
      _showing = false;
      return;
    }
    if (popup.reminderKey != null) {
      final dismissed = (prefs.getStringList(dismissedKey) ?? <String>[])
        ..add(popup.reminderKey!);
      await prefs.setStringList(dismissedKey, dismissed);
    } else if (popup.notificationId != null) {
      final id = popup.notificationId!;
      // Answered here, so it is read: the bell should not wait a minute for
      // the next poll to agree.
      final unread = KormiNotificationCenter.unread.value;
      if (unread > 0) KormiNotificationCenter.unread.value = unread - 1;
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
    if (mounted) _drain(prefs, dismissedKey, poppedKey);
  }

  /// Make sure these never pop up again: reminders are marked dismissed,
  /// notifications remembered as shown. Neither is marked read — they stay
  /// in the list, and on the bell, until someone opens them.
  Future<void> _retire(
    List<_Popup> popups,
    SharedPreferences prefs,
    String dismissedKey,
    String poppedKey,
  ) async {
    final dismissed = (prefs.getStringList(dismissedKey) ?? <String>[]);
    final popped = (prefs.getStringList(poppedKey) ?? <String>[]);
    for (final p in popups) {
      if (p.reminderKey != null) {
        dismissed.add(p.reminderKey!);
      } else if (p.notificationId != null) {
        popped.add(p.popKey);
      }
    }
    await prefs.setStringList(dismissedKey, dismissed);
    // Bounded: only recent ids can still be unread and pop up.
    final trimmed = popped.length > 300
        ? popped.sublist(popped.length - 300)
        : popped;
    await prefs.setStringList(poppedKey, trimmed);
  }

  @override
  Widget build(BuildContext context) => widget.child;
}

class _Popup {
  _Popup.notification(Map<String, Object?> n)
    : notificationId = (n['id'] as num?)?.toInt(),
      reminderKey = null,
      // Same key the feed poll checks, so a CV batch that grows pops once
      // per new count and a summary retires exactly what it showed.
      popKey = n['kind'] == 'new_applicants'
          ? 'n:${n['id']}:${n['count']}'
          : 'n:${n['id']}',
      kind = '${n['kind']}',
      title = '${n['title']}',
      body = '${n['body']}',
      canAct = n['can_act'] == true;

  _Popup.reminder(Map<String, Object?> r)
    : notificationId = null,
      reminderKey = '${r['key']}',
      popKey = 'r:${r['key']}',
      kind = '${r['kind']}',
      title = '${r['title']}',
      body = _when(r),
      canAct = false;

  final int? notificationId;
  final String? reminderKey;
  final String popKey;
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

/// Shown instead of a queue of dialogs when several things arrive at once.
class _SummaryDialog extends StatelessWidget {
  const _SummaryDialog({required this.popups});

  final List<_Popup> popups;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final shown = popups.take(3).toList();
    final more = popups.length - shown.length;
    return AlertDialog(
      icon: Icon(
        Icons.notifications_active_outlined,
        color: theme.colorScheme.primary,
      ),
      title: Text(
        '${popups.length} new notifications',
        textAlign: TextAlign.center,
      ),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          for (final p in shown)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 4),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(p.icon, size: 18),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      p.title,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                ],
              ),
            ),
          if (more > 0)
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text('and $more more', style: theme.textTheme.bodySmall),
            ),
        ],
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context, false),
          child: const Text('Later'),
        ),
        FilledButton(
          onPressed: () => Navigator.pop(context, true),
          child: const Text('Open notifications'),
        ),
      ],
    );
  }
}
