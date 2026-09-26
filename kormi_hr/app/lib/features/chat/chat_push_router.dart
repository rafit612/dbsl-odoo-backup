import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_callkit_incoming/flutter_callkit_incoming.dart';

import '../../core/notifications/kormi_notification_service.dart';
import '../../core/services/kormi_push_service.dart';
import '../call/call_manager.dart';
import 'data/chat_api.dart';
import 'data/chat_store.dart';

/// Chat and call pushes (`kind` = chat_message, call_incoming, call_ended).
///
/// The server sends them data-only, so the app decides what to show: a
/// message becomes one notification per chat (none when that chat is on
/// screen), a call rings full screen through CallKit, and a call-ended push
/// stops a ring whose caller already gave up.
class ChatPushRouter {
  const ChatPushRouter._();

  static bool isChatPush(Map<String, dynamic> data) => const {
    'chat_message',
    'call_incoming',
    'call_ended',
    'recording_shared',
  }.contains(data['kind']);

  /// The app is open.
  static Future<void> foreground(Map<String, dynamic> data) async {
    switch (data['kind']) {
      case 'chat_message':
        final channel = int.tryParse('${data['channel_id']}');
        if (channel == null || ChatStore.instance.openChannelId == channel)
          return;
        await KormiNotificationService.instance.showChat(
          channelId: channel,
          title: '${data['title'] ?? 'kormiDotHRM'}',
          body: '${data['body'] ?? ''}',
        );
      case 'call_incoming':
      case 'call_ended':
        await CallManager.instance.onPush(data);
      case 'recording_shared':
        await _recordingShared(data);
    }
  }

  /// Someone shared a meeting recording: a plain notification (Chat ›
  /// Meetings › Meeting recordings has it).
  static Future<void> _recordingShared(Map<String, dynamic> data) =>
      KormiNotificationService.instance.showNow(
        key: 'recording:${data['recording_id']}',
        title: '${data['title'] ?? 'Meeting recording'}',
        body: '${data['body'] ?? ''}',
      );

  /// The app is in the background or closed: no app state, only plugins.
  static Future<void> background(Map<String, dynamic> data) async {
    if (data['kind'] == 'recording_shared') {
      await KormiNotificationService.instance.init();
      await _recordingShared(data);
      return;
    }
    final channel = int.tryParse('${data['channel_id']}');
    if (channel == null) return;
    switch (data['kind']) {
      case 'chat_message':
        await KormiNotificationService.instance.init();
        await KormiNotificationService.instance.showChat(
          channelId: channel,
          title: '${data['title'] ?? 'kormiDotHRM'}',
          body: '${data['body'] ?? ''}',
        );
      case 'call_incoming':
        debugPrint(
          'kormi-ring: background ch=$channel sent_at=${data['sent_at']} call=${data['call_id']}',
        );
        if (CallManager.staleRing(data['sent_at'])) return;
        final group =
            data['channel_type'] == 'group' ||
            data['channel_type'] == 'channel';
        await FlutterCallkitIncoming.showCallkitIncoming(
          CallManager.callkitParams(
            id: CallManager.callkitIdFor(channel, data['call_id']),
            caller: group
                ? '${data['caller_name'] ?? 'Call'} · ${data['channel_name'] ?? 'Group'}'
                : '${data['caller_name'] ?? data['title'] ?? 'Call'}',
            video: data['video'] == '1',
            avatar: data['caller_avatar'] as String?,
            channelId: channel,
            group: group,
            sentAt: data['sent_at'],
            callId: data['call_id'],
          ),
        );
        try {
          await ChatApi.callRinging(channel);
        } catch (_) {}
      case 'call_ended':
        // Only the ring for the call that ended — not a newer ring in the
        // same chat (this push can arrive late).
        final ended = '${data['call_id'] ?? ''}';
        // CallKitParams objects: read as maps (as this did) nothing ever
        // matched, and the ring went on for its full 45 s after the caller
        // hung up — leaving Android's call entry "ringing" behind it.
        for (final c in await FlutterCallkitIncoming.activeCalls()) {
          final extra = c.extra ?? const {};
          final ringCall = '${extra['call_id'] ?? ''}';
          final sameChat = '${extra['channel_id'] ?? ''}' == '$channel';
          if (sameChat &&
              (ended.isEmpty ||
                  ended == '0' ||
                  ringCall.isEmpty ||
                  ringCall == ended)) {
            await FlutterCallkitIncoming.endCall(c.id);
          }
        }
    }
  }
}

/// Firebase calls this in its own isolate for data messages that arrive
/// while the app is not in the foreground.
@pragma('vm:entry-point')
Future<void> kormiFirebaseBackgroundHandler(RemoteMessage message) async {
  WidgetsFlutterBinding.ensureInitialized();
  await KormiPushService.startForBackground();
  if (ChatPushRouter.isChatPush(message.data)) {
    await ChatPushRouter.background(message.data);
  }
}
