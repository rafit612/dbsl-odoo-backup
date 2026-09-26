import 'package:flutter_test/flutter_test.dart';
import 'package:kormi_hr/features/chat/data/chat_models.dart';
import 'package:kormi_hr/features/chat/widgets/chat_widgets.dart';

void main() {
  group('ChatCapabilities', () {
    test('reads switches, reasons and the bus version', () {
      final caps = ChatCapabilities.fromJson({
        'chat': true,
        'voice': true,
        'video': false,
        'video_denied': {'code': 'video_disabled', 'message': 'Video calls are turned off.'},
        'create_group': false,
        'turn_configured': false,
        'max_file_mb': 25,
        'attachments': {'images': true, 'voice': false},
        'bus_version': '19.0-2',
        'odoo_major': 19,
        'partner_id': 3,
      });
      expect(caps.chat, isTrue);
      expect(caps.video, isFalse);
      expect(caps.videoDenied?.code, 'video_disabled');
      expect(caps.allows('images'), isTrue);
      expect(caps.allows('voice'), isFalse);
      expect(caps.allows('gif'), isFalse, reason: 'missing kinds are not allowed');
      expect(caps.busVersion, '19.0-2');
      expect(caps.partnerId, 3);
    });
  });

  group('ChatMessage', () {
    test('parses ticks, reply and attachments; UTC becomes local', () {
      final m = ChatMessage.fromJson({
        'id': 7,
        'author_id': 3,
        'author_name': 'Admin',
        'mine': true,
        'text': 'Hello',
        'date': '2026-09-24T09:41:00Z',
        'state': 'delivered',
        'reply_to': {'id': 5, 'author_name': 'Bob', 'text': 'Hi'},
        'attachments': [
          {'id': 1, 'name': 'voice.m4a', 'mimetype': 'audio/mp4', 'size': 10, 'url': '/x', 'is_voice': true},
        ],
      });
      expect(m.state, MessageState.delivered);
      expect(m.replyToId, 5);
      expect(m.attachments.single.isVoice, isTrue);
      expect(m.date.isUtc, isFalse);
      expect(m.date.toUtc(), DateTime.utc(2026, 9, 24, 9, 41));
    });

    test('previews: deleted, text, voice, photo, file', () {
      ChatMessage make({String text = '', bool deleted = false, List<Map<String, Object?>> att = const []}) =>
          ChatMessage.fromJson({'id': 1, 'text': text, 'deleted': deleted, 'attachments': att, 'date': null});
      expect(make(deleted: true).preview, 'Message deleted');
      expect(make(text: 'hey').preview, 'hey');
      expect(make(att: [{'mimetype': 'audio/mp4', 'is_voice': true}]).preview, '🎤 Voice message');
      expect(make(att: [{'mimetype': 'image/png'}]).preview, '📷 Photo');
      expect(make(att: [{'mimetype': 'application/pdf', 'name': 'a.pdf'}]).preview, '📎 a.pdf');
    });

    test('someone else’s message carries no tick', () {
      final m = ChatMessage.fromJson({'id': 1, 'mine': false, 'state': null});
      expect(m.state, isNull);
    });
  });

  group('ChatConversation', () {
    test('mute is only in force while in the future', () {
      final past = ChatConversation.fromJson({'id': 1, 'type': 'chat', 'muted_until': '2000-01-01T00:00:00Z'});
      final future = ChatConversation.fromJson({'id': 2, 'type': 'group', 'muted_until': '9999-12-31T00:00:00Z'});
      expect(past.muted, isFalse);
      expect(future.muted, isTrue);
      expect(future.isGroup, isTrue);
    });
  });

  group('denialText', () {
    test('tells people to ask the admin when only the admin can fix it', () {
      expect(denialText('ice_not_configured', null), contains('administrator'));
      expect(denialText('turn_unreachable', null), contains('TURN'));
      expect(denialText('blocked', 'You are blocked from chat: Spam'), contains('Spam'));
      expect(denialText('something_new', 'Server words'), 'Server words');
    });
  });

  test('call log entry: incoming missed call', () {
    final e = CallLogEntry.fromJson({
      'id': 1,
      'channel_id': 5,
      'name': 'Bob',
      'direction': 'incoming',
      'video': true,
      'state': 'missed',
      'missed': true,
      'start': '2026-09-24T09:00:00Z',
      'duration': 0,
    });
    expect(e.outgoing, isFalse);
    expect(e.missed, isTrue);
    expect(e.video, isTrue);
  });
}
