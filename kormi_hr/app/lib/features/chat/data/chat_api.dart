import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

import '../../../core/api/kormi_api.dart';
import '../../../core/services/odoo_session_manager.dart';
import 'chat_models.dart';

/// The `dotbd_kormi_chat` endpoints. JSON calls go through [KormiApi], so
/// they share the app's one session; uploads and images need the session
/// cookie on a plain HTTP request, which [session] provides.
class ChatApi {
  const ChatApi._();

  static const _p = '/chat';

  static Future<KormiResult> settings() => KormiApi.call('$_p/settings');

  static Future<KormiResult> contacts({
    String search = '',
    int limit = 200,
    int offset = 0,
  }) => KormiApi.call('$_p/contacts', {
    'search': search,
    'limit': limit,
    'offset': offset,
  });

  static Future<KormiResult> conversations({int limit = 50, int offset = 0}) =>
      KormiApi.call('$_p/conversations', {'limit': limit, 'offset': offset});

  static Future<KormiResult> open(int partnerId) =>
      KormiApi.call('$_p/open', {'partner_id': partnerId});

  static Future<KormiResult> createGroup(String name, List<int> partnerIds) =>
      KormiApi.call('$_p/group/create', {
        'name': name,
        'partner_ids': partnerIds,
      });

  static Future<KormiResult> groupMembers(int channelId) =>
      KormiApi.call('$_p/group/members', {'channel_id': channelId});

  /// Add people to a group, channel or meeting; [ring] calls them into its
  /// call when one is going on.
  static Future<KormiResult> groupAdd(
    int channelId,
    List<int> partnerIds, {
    bool ring = false,
  }) => KormiApi.call('$_p/group/add', {
    'channel_id': channelId,
    'partner_ids': partnerIds,
    'ring': ring,
  });

  /// Add people to a one-to-one call: it moves into a new group call.
  static Future<KormiResult> callUpgrade(int channelId, List<int> partnerIds) =>
      KormiApi.call('$_p/call/upgrade', {
        'channel_id': channelId,
        'partner_ids': partnerIds,
      });

  static Future<KormiResult> favorite(int channelId, bool on) =>
      KormiApi.call('$_p/favorite', {'channel_id': channelId, 'on': on});

  static Future<KormiResult> message(int channelId, int messageId) =>
      KormiApi.call('$_p/message', {
        'channel_id': channelId,
        'message_id': messageId,
      });

  static Future<KormiResult> pollCreate(
    int channelId, {
    required String question,
    required List<String> options,
    int minutes = 1440,
    bool multiple = false,
  }) => KormiApi.call('$_p/poll/create', {
    'channel_id': channelId,
    'question': question,
    'options': options,
    'minutes': minutes,
    'multiple': multiple,
  });

  static Future<KormiResult> pollVote(int pollId, List<int> optionIds) =>
      KormiApi.call('$_p/poll/vote', {
        'poll_id': pollId,
        'option_ids': optionIds,
      });

  static Future<KormiResult> pollEnd(int pollId) =>
      KormiApi.call('$_p/poll/end', {'poll_id': pollId});

  static Future<KormiResult> leave(int channelId) =>
      KormiApi.call('$_p/leave', {'channel_id': channelId});

  // ── Meetings ──────────────────────────────────────────────────────────────

  static Future<KormiResult> meetingStart({
    String name = '',
    List<int> partnerIds = const [],
  }) => KormiApi.call('$_p/meeting/start', {
    'name': name,
    'partner_ids': partnerIds,
  });

  static Future<KormiResult> meetingSchedule({
    required String name,
    required DateTime start,
    required int minutes,
    List<int> partnerIds = const [],
    String description = '',
  }) => KormiApi.call('$_p/meeting/schedule', {
    'name': name,
    'start': start.toUtc().toIso8601String(),
    'minutes': minutes,
    'partner_ids': partnerIds,
    'description': description,
    // So "Meeting on … 12:00" reads in the phone's time even when the
    // Odoo account has no timezone set (app-only users often have none).
    'utc_offset': start.timeZoneOffset.inMinutes,
  });

  static Future<KormiResult> meetings() => KormiApi.call('$_p/meetings');

  // ── Recordings ────────────────────────────────────────────────────────────

  static Future<KormiResult> recordingStatus(int channelId) =>
      KormiApi.call('$_p/recording/status', {'channel_id': channelId});

  static Future<KormiResult> recordings() => KormiApi.call('$_p/recordings');

  static Future<KormiResult> recordingShare(
    int recordingId,
    List<int> partnerIds,
  ) => KormiApi.call('$_p/recording/share', {
    'recording_id': recordingId,
    'partner_ids': partnerIds,
  });

  static Future<KormiResult> recordingUnshare(
    int recordingId,
    List<int> userIds,
  ) => KormiApi.call('$_p/recording/unshare', {
    'recording_id': recordingId,
    'user_ids': userIds,
  });

  /// [access]: 'people' or 'public'; [renew] retires the old public link.
  static Future<KormiResult> recordingLink(
    int recordingId, {
    String? access,
    bool renew = false,
  }) => KormiApi.call('$_p/recording/link', {
    'recording_id': recordingId,
    'access': ?access,
    'renew': renew,
  });

  static Future<KormiResult> recordingDelete(int recordingId) =>
      KormiApi.call('$_p/recording/delete', {'recording_id': recordingId});

  static Future<KormiResult> messages(
    int channelId, {
    int? beforeId,
    int? afterId,
    int limit = 30,
  }) => KormiApi.call('$_p/messages', {
    'channel_id': channelId,
    'before_id': ?beforeId,
    'after_id': ?afterId,
    'limit': limit,
  });

  static Future<KormiResult> pinned(int channelId) =>
      KormiApi.call('$_p/pinned', {'channel_id': channelId});

  static Future<KormiResult> send(
    int channelId, {
    String text = '',
    List<int> attachmentIds = const [],
    int? replyTo,
    List<int> mentionIds = const [],
    bool mentionAll = false,
  }) => KormiApi.call('$_p/send', {
    'channel_id': channelId,
    'text': text,
    'attachment_ids': attachmentIds,
    'reply_to': ?replyTo,
    if (mentionIds.isNotEmpty) 'mention_ids': mentionIds,
    if (mentionAll) 'mention_all': true,
  });

  static Future<KormiResult> edit(int channelId, int messageId, String text) =>
      KormiApi.call('$_p/edit', {
        'channel_id': channelId,
        'message_id': messageId,
        'text': text,
      });

  static Future<KormiResult> delete(int channelId, int messageId) =>
      KormiApi.call('$_p/delete', {
        'channel_id': channelId,
        'message_id': messageId,
      });

  static Future<KormiResult> pin(int channelId, int messageId, bool pinned) =>
      KormiApi.call('$_p/pin', {
        'channel_id': channelId,
        'message_id': messageId,
        'pinned': pinned,
      });

  static Future<KormiResult> react(
    int channelId,
    int messageId,
    String emoji, {
    bool add = true,
  }) => KormiApi.call('$_p/react', {
    'channel_id': channelId,
    'message_id': messageId,
    'emoji': emoji,
    'add': add,
  });

  static Future<KormiResult> delivered(int channelId, int messageId) =>
      KormiApi.call('$_p/delivered', {
        'channel_id': channelId,
        'message_id': messageId,
      });

  static Future<KormiResult> seen(int channelId, {int? messageId}) =>
      KormiApi.call('$_p/seen', {
        'channel_id': channelId,
        'message_id': ?messageId,
      });

  static Future<KormiResult> typing(int channelId, bool isTyping) =>
      KormiApi.call('$_p/typing', {
        'channel_id': channelId,
        'is_typing': isTyping,
      });

  /// [minutes]: 480, 1440, 10080, -1 (until turned back on), 0 (unmute).
  static Future<KormiResult> mute(int channelId, int minutes) =>
      KormiApi.call('$_p/mute', {'channel_id': channelId, 'minutes': minutes});

  static Future<KormiResult> calls({int limit = 30, int offset = 0}) =>
      KormiApi.call('$_p/calls', {'limit': limit, 'offset': offset});

  // ── Calls ─────────────────────────────────────────────────────────────────

  static Future<KormiResult> callStart(int channelId, {required bool video}) =>
      KormiApi.call('$_p/call/start', {
        'channel_id': channelId,
        'video': video,
      });

  static Future<KormiResult> callJoin(int channelId, {required bool video}) =>
      KormiApi.call('$_p/call/join', {'channel_id': channelId, 'video': video});

  static Future<KormiResult> callDecline(int channelId) =>
      KormiApi.call('$_p/call/decline', {'channel_id': channelId});

  /// Our phone is showing their ring (the caller's "Calling…" → "Ringing…").
  static Future<KormiResult> callRinging(int channelId) =>
      KormiApi.call('$_p/call/ringing', {'channel_id': channelId});

  static Future<KormiResult> callLeave(int channelId) =>
      KormiApi.call('$_p/call/leave', {'channel_id': channelId});

  static Future<KormiResult> callSignal(
    int sessionId,
    List<int> targets,
    Map<String, Object?> content,
  ) => KormiApi.call('$_p/call/signal', {
    'session_id': sessionId,
    'targets': targets,
    'content': jsonEncode(content),
  });

  /// Several signals in one request: [(targets, content)…].
  static Future<KormiResult> callSignalBatch(
    int sessionId,
    List<(List<int>, Map<String, Object?>)> items,
  ) => KormiApi.call('$_p/call/signal', {
    'session_id': sessionId,
    'notifications': [
      for (final (targets, content) in items)
        {'targets': targets, 'content': jsonEncode(content)},
    ],
  });

  static Future<KormiResult> callPing(
    int sessionId, {
    bool? camera,
    bool? muted,
    bool? screen,
  }) => KormiApi.call('$_p/call/ping', {
    'session_id': sessionId,
    'camera': ?camera,
    'muted': ?muted,
    'screen': ?screen,
  });

  // ── Plain HTTP: files and images ─────────────────────────────────────────

  static Future<({String base, String sessionId})?> session() async {
    final s = await OdooSessionManager.getCurrentSession();
    if (s == null) return null;
    final base = s.serverUrl.endsWith('/')
        ? s.serverUrl.substring(0, s.serverUrl.length - 1)
        : s.serverUrl;
    return (base: base, sessionId: s.sessionId);
  }

  /// Headers for an image or file request (avatars, attachments).
  static Future<Map<String, String>> authHeaders() async {
    final s = await session();
    return s == null ? const {} : {'Cookie': 'session_id=${s.sessionId}'};
  }

  static Future<String> absolute(String path) async {
    if (path.startsWith('http')) return path;
    final s = await session();
    return '${s?.base ?? ''}$path';
  }

  /// Upload one file to [channelId]; [kind] is image, camera, document,
  /// voice or gif. The server enforces the company's size and kind rules and
  /// answers with a stable error code when it refuses.
  static Future<KormiResult> upload(
    int channelId,
    File file,
    String kind, {
    String? filename,
  }) async {
    final s = await session();
    if (s == null)
      return KormiResult.failure('no_session', 'You are signed out.');
    final uri = Uri.parse('${s.base}/kormi/api/v1/chat/upload');
    final request = http.MultipartRequest('POST', uri)
      ..headers['Cookie'] = 'session_id=${s.sessionId}'
      ..fields['channel_id'] = '$channelId'
      ..fields['kind'] = kind
      ..files.add(
        await http.MultipartFile.fromPath(
          'file',
          file.path,
          filename: filename ?? file.uri.pathSegments.last,
        ),
      );
    try {
      final streamed = await request.send().timeout(const Duration(minutes: 3));
      final body = await streamed.stream.bytesToString();
      final json = jsonDecode(body);
      if (json is Map && json['success'] == true) {
        return KormiResult.success(
          Map<String, Object?>.from(json['data'] as Map),
        );
      }
      if (json is Map) {
        return KormiResult.failure(
          '${json['error'] ?? 'upload_failed'}',
          json['message'] as String?,
          extra: Map<String, Object?>.from(json),
        );
      }
      return KormiResult.failure(
        'upload_failed',
        'The file could not be sent.',
      );
    } on SocketException {
      return KormiResult.failure(
        'network_error',
        'No connection. The file was not sent.',
      );
    } catch (_) {
      return KormiResult.failure(
        'upload_failed',
        'The file could not be sent.',
      );
    }
  }

  static ChatCapabilities? capabilitiesFrom(KormiResult r) =>
      r.ok ? ChatCapabilities.fromJson(r.data) : null;
}
