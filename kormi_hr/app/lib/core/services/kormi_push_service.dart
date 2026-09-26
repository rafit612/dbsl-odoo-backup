import 'dart:async';
import 'dart:convert';

import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../features/chat/chat_push_router.dart';
import '../api/kormi_api.dart';
import '../notifications/kormi_notification_service.dart';

/// Push notifications, using the Firebase project of whichever company this
/// phone is signed in to.
///
/// The app carries no `google-services.json`. Each company creates its own
/// Firebase project and pastes the values into its own Odoo, and the app asks
/// for them after login. That way one company's notifications never travel
/// through anyone else's project, and no credential of ours ships inside a
/// public APK.
///
/// The consequence is that Firebase cannot start until someone has signed in
/// once. The values are kept on the phone afterwards so later launches — and
/// messages that arrive while the app is closed — can start Firebase before
/// anyone signs in again.
class KormiPushService {
  KormiPushService._();

  static const _prefsKey = 'kormi_firebase_options';

  static bool _ready = false;
  static String? _token;

  /// Called when someone taps a push notification — with the app in the
  /// background, or to start it. The notification host sets this to open
  /// the notifications page.
  static void Function()? onOpened;

  /// Called when someone taps a chat message push: opens that chat.
  static void Function(int channelId)? onOpenChat;

  /// True once Firebase is up, which needs a company that has configured it.
  static bool get ready => _ready;

  /// The registration token this device is currently known by, if any.
  static String? get token => _token;

  /// Start Firebase from values saved on a previous run, if there are any.
  /// Called at launch, before anyone has signed in.
  static Future<void> restore() async {
    final options = await _savedOptions();
    if (options == null) return;
    await _start(options);
  }

  /// Start Firebase in the background isolate that handles a data push
  /// while the app is closed: no listeners, no registration.
  static Future<void> startForBackground() async {
    if (Firebase.apps.isNotEmpty) return;
    final options = await _savedOptions();
    if (options == null) return;
    try {
      await Firebase.initializeApp(options: options);
    } catch (_) {}
  }

  /// Ask the server this session belongs to for its Firebase values, start
  /// Firebase with them, and register this device for notifications.
  ///
  /// Called after a successful login. Safe to call again; it is also what
  /// picks up a company that turns push on later.
  static Future<void> configureFromServer() async {
    final result = await KormiApi.pushConfig();
    if (!result.ok) {
      // An older server has no such route, or the request failed. Either way
      // the app keeps working: notifications still arrive through the feed
      // while the app is open.
      return;
    }
    final data = result.data;
    if (data['enabled'] != true) {
      // This company has not set push up, or has turned it off. Forget any
      // values from a company this phone used before.
      await _forget();
      return;
    }

    final firebase = data['firebase'];
    if (firebase is! Map) return;
    final options = _optionsFrom(Map<String, dynamic>.from(firebase));
    if (options == null) return;

    await _remember(options);
    await _start(options);
    await _register();
  }

  /// Tell the server this device should no longer be sent notifications, and
  /// forget the company's Firebase values. Called on logout, so the next
  /// person on this phone never receives the previous one's messages.
  static Future<void> signOut() async {
    try {
      await KormiApi.pushRegister(token: '');
    } catch (_) {
      // Best effort: a logout must not fail because the server is away.
    }
    _token = null;
    await _forget();
  }

  // ── Firebase lifecycle ──────────────────────────────────────────────────

  static Future<void> _start(FirebaseOptions options) async {
    if (_ready) return;
    try {
      await Firebase.initializeApp(options: options);
      _ready = true;
    } catch (error) {
      if (kDebugMode) debugPrint('firebase: could not start ($error)');
      return;
    }

    // Permission is already asked for by KormiNotificationService; asking
    // again here would show a second system dialog.
    FirebaseMessaging.instance.onTokenRefresh.listen((fresh) {
      _token = fresh;
      KormiApi.pushRegister(token: fresh);
    });

    // Chat and call pushes are data-only; while the app is not in the
    // foreground this handler rings or shows them.
    FirebaseMessaging.onBackgroundMessage(kormiFirebaseBackgroundHandler);

    // Tapped in the tray while the app was in the background.
    FirebaseMessaging.onMessageOpenedApp.listen(_opened);
    // Tapped while the app was closed: this is the message that started it.
    try {
      final initial = await FirebaseMessaging.instance.getInitialMessage();
      if (initial != null) _opened(initial);
    } catch (_) {}

    // Android draws nothing itself while the app is in the foreground, so a
    // message that arrives now becomes the same local notification the rest
    // of the app shows.
    FirebaseMessaging.onMessage.listen((message) {
      if (ChatPushRouter.isChatPush(message.data)) {
        ChatPushRouter.foreground(message.data);
        return;
      }
      final notification = message.notification;
      if (notification == null) return;
      KormiNotificationService.instance.showNow(
        key: message.messageId ?? 'fcm:${DateTime.now()}',
        title: notification.title ?? 'kormiDotHRM',
        body: notification.body ?? '',
        payload: message.data['payload'] as String?,
      );
    });
  }

  static void _opened(RemoteMessage message) {
    final channel = int.tryParse('${message.data['channel_id']}');
    if (message.data['kind'] == 'chat_message' &&
        channel != null &&
        onOpenChat != null) {
      onOpenChat!(channel);
      return;
    }
    onOpened?.call();
  }

  static Future<void> _register() async {
    try {
      _token = await FirebaseMessaging.instance.getToken();
      if (_token == null) return;
      await KormiApi.pushRegister(token: _token!);
    } catch (error) {
      if (kDebugMode) debugPrint('firebase: could not register ($error)');
    }
  }

  // ── The company's values, kept between launches ─────────────────────────

  /// The validation above, reachable from tests. Building real options needs
  /// no device, so this is the one part of push worth testing off-device.
  @visibleForTesting
  static FirebaseOptions? optionsForTesting(Map<String, dynamic> raw) =>
      _optionsFrom(raw);

  static FirebaseOptions? _optionsFrom(Map<String, dynamic> raw) {
    final apiKey = raw['apiKey'];
    final appId = raw['appId'];
    final senderId = raw['messagingSenderId'];
    final projectId = raw['projectId'];
    if (apiKey is! String ||
        appId is! String ||
        senderId is! String ||
        projectId is! String ||
        apiKey.isEmpty ||
        appId.isEmpty ||
        senderId.isEmpty ||
        projectId.isEmpty) {
      return null;
    }
    return FirebaseOptions(
      apiKey: apiKey,
      appId: appId,
      messagingSenderId: senderId,
      projectId: projectId,
    );
  }

  static Future<FirebaseOptions?> _savedOptions() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final saved = prefs.getString(_prefsKey);
      if (saved == null || saved.isEmpty) return null;
      final decoded = jsonDecode(saved);
      if (decoded is! Map) return null;
      return _optionsFrom(Map<String, dynamic>.from(decoded));
    } catch (_) {
      return null;
    }
  }

  static Future<void> _remember(FirebaseOptions options) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(
        _prefsKey,
        jsonEncode({
          'apiKey': options.apiKey,
          'appId': options.appId,
          'messagingSenderId': options.messagingSenderId,
          'projectId': options.projectId,
        }),
      );
    } catch (_) {}
  }

  static Future<void> _forget() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.remove(_prefsKey);
    } catch (_) {}
  }
}
