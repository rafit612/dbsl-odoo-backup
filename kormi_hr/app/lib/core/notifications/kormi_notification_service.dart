import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:timezone/data/latest_all.dart' as tzdata;
import 'package:timezone/timezone.dart' as tz;

/// Phone notifications for kormiDotHRM.
///
/// * Time-off requests and decisions are shown in the notification bar as
///   soon as the app sees them in the server feed.
/// * Public-holiday and mandatory-day reminders come from the server with the
///   exact moments to fire (configured in Odoo › kormiDotHRM › Settings) and are
///   scheduled on the phone, so they arrive even when the app is closed.
///   Scheduling is inexact: Android may shift them by a few minutes, but no
///   exact-alarm permission is needed.
class KormiNotificationService {
  KormiNotificationService._();
  static final instance = KormiNotificationService._();

  final _plugin = FlutterLocalNotificationsPlugin();
  bool _ready = false;
  bool _asked = false;

  /// Payloads of notifications the user tapped (e.g. "leave:42").
  final taps = StreamController<String?>.broadcast();

  static const _details = NotificationDetails(
    android: AndroidNotificationDetails(
      'kormi_hr',
      'kormiDotHRM',
      channelDescription: 'Time off, approvals and holiday reminders',
      importance: Importance.high,
      priority: Priority.high,
    ),
    iOS: DarwinNotificationDetails(),
  );

  static const _scheduledKey = 'kormi_scheduled_reminders';

  Future<void> init() async {
    if (_ready) return;
    try {
      tzdata.initializeTimeZones();
      await _plugin.initialize(
        settings: const InitializationSettings(
          android: AndroidInitializationSettings('@mipmap/launcher_icon'),
          iOS: DarwinInitializationSettings(
            requestAlertPermission: false,
            requestBadgePermission: false,
            requestSoundPermission: false,
          ),
        ),
        onDidReceiveNotificationResponse: (r) => taps.add(r.payload),
      );
      _ready = true;
    } catch (error) {
      if (kDebugMode) debugPrint('kormi notifications: init failed: $error');
    }
  }

  /// True when the app was started by tapping one of its notifications
  /// while it was closed. The tap stream cannot report that one: nothing was
  /// listening yet.
  Future<bool> launchedFromTap() async {
    if (!_ready) return false;
    try {
      final details = await _plugin.getNotificationAppLaunchDetails();
      return details?.didNotificationLaunchApp ?? false;
    } catch (_) {
      return false;
    }
  }

  /// The payload of the notification that started the app, if one did.
  Future<String?> launchPayload() async {
    if (!_ready) return null;
    try {
      final details = await _plugin.getNotificationAppLaunchDetails();
      return details?.notificationResponse?.payload;
    } catch (_) {
      return null;
    }
  }

  /// Android 13+ asks once; older Android always allows.
  Future<void> requestPermission() async {
    if (!_ready || _asked) return;
    _asked = true;
    try {
      await _plugin
          .resolvePlatformSpecificImplementation<
            AndroidFlutterLocalNotificationsPlugin
          >()
          ?.requestNotificationsPermission();
      await _plugin
          .resolvePlatformSpecificImplementation<
            IOSFlutterLocalNotificationsPlugin
          >()
          ?.requestPermissions(alert: true, badge: true, sound: true);
    } catch (_) {}
  }

  Future<void> showNow({
    required String key,
    required String title,
    required String body,
    String? payload,
  }) async {
    if (!_ready) return;
    try {
      await _plugin.show(
        id: stableId(key),
        title: title,
        body: body,
        notificationDetails: _details,
        payload: payload,
      );
    } catch (error) {
      if (kDebugMode) debugPrint('kormi notifications: show failed: $error');
    }
  }

  static const _chatDetails = NotificationDetails(
    android: AndroidNotificationDetails(
      'kormi_chat',
      'Chat messages',
      channelDescription: 'Messages from colleagues',
      importance: Importance.high,
      priority: Priority.high,
      category: AndroidNotificationCategory.message,
    ),
    iOS: DarwinNotificationDetails(),
  );

  /// A chat message. One notification per conversation, replaced by the
  /// next message, so a busy group does not fill the tray. Tapping it opens
  /// the chat (payload `chat:<channel id>`).
  Future<void> showChat({
    required int channelId,
    required String title,
    required String body,
  }) async {
    if (!_ready) return;
    try {
      await _plugin.show(
        id: stableId('chat:$channelId'),
        title: title,
        body: body,
        notificationDetails: _chatDetails,
        payload: 'chat:$channelId',
      );
    } catch (error) {
      if (kDebugMode)
        debugPrint('kormi notifications: chat show failed: $error');
    }
  }

  /// The chat was opened: its notification has been read.
  Future<void> clearChat(int channelId) async {
    if (!_ready) return;
    try {
      await _plugin.cancel(id: stableId('chat:$channelId'));
    } catch (_) {}
  }

  /// Replace every reminder this app scheduled with [reminders] from the
  /// feed. Moments already in the past are skipped.
  Future<int> scheduleReminders(List<Map<String, Object?>> reminders) async {
    if (!_ready) return 0;
    final prefs = await SharedPreferences.getInstance();
    final previous = prefs.getStringList(_scheduledKey) ?? const [];
    for (final id in previous) {
      await _plugin.cancel(id: int.tryParse(id) ?? 0);
    }
    final now = DateTime.now().toUtc();
    final scheduled = <String>[];
    for (final item in reminders) {
      final moments = item['remind_at'];
      if (moments is! List) continue;
      for (final moment in moments.whereType<Map>()) {
        final at = DateTime.tryParse('${moment['at']}')?.toUtc();
        if (at == null || !at.isAfter(now)) continue;
        final id = stableId('${moment['id']}');
        try {
          await _plugin.zonedSchedule(
            id: id,
            scheduledDate: tz.TZDateTime.from(at, tz.UTC),
            notificationDetails: _details,
            androidScheduleMode: AndroidScheduleMode.inexactAllowWhileIdle,
            title: '${item['title']}',
            body: '${item['body']}',
            payload: 'reminder:${item['key']}',
          );
          scheduled.add('$id');
        } catch (error) {
          if (kDebugMode)
            debugPrint('kormi notifications: schedule failed: $error');
        }
      }
    }
    await prefs.setStringList(_scheduledKey, scheduled);
    return scheduled.length;
  }

  /// On logout: nothing of the previous person may keep firing.
  Future<void> clearAll() async {
    if (!_ready) return;
    try {
      await _plugin.cancelAll();
      final prefs = await SharedPreferences.getInstance();
      await prefs.remove(_scheduledKey);
    } catch (_) {}
  }

  /// A stable 31-bit id for a key, so re-scheduling replaces, never doubles.
  static int stableId(String key) {
    var h = 0x811c9dc5;
    for (final b in utf8.encode(key)) {
      h ^= b;
      h = (h * 0x01000193) & 0xFFFFFFFF;
    }
    return h & 0x7FFFFFFF;
  }
}
