import 'package:cached_network_image/cached_network_image.dart';
import 'package:material_ui/material_ui.dart';
import 'package:intl/intl.dart';

import '../data/chat_api.dart';
import '../data/chat_models.dart';

/// Server base and cookie, fetched once and reused by every avatar.
class _Auth {
  static Future<({String base, Map<String, String> headers})>? _future;

  static Future<({String base, Map<String, String> headers})> get() {
    return _future ??= () async {
      final s = await ChatApi.session();
      return (
        base: s?.base ?? '',
        headers: s == null
            ? const <String, String>{}
            : {'Cookie': 'session_id=${s.sessionId}'},
      );
    }();
  }

  static void reset() => _future = null;
}

/// Forget the cached session (after sign-out or a server switch).
void resetChatAuth() => _Auth.reset();

const _palette = [
  Color(0xFF3262A8),
  Color(0xFF7550A0),
  Color(0xFF94651A),
  Color(0xFF167967),
  Color(0xFFBB4155),
  Color(0xFF167C8A),
  Color(0xFFA74076),
  Color(0xFF5458A5),
];

Color colorFor(String name) =>
    _palette[name.codeUnits.fold<int>(0, (a, b) => a + b) % _palette.length];

String initialsOf(String name) => name
    .trim()
    .split(RegExp(r'\s+'))
    .where((p) => p.isNotEmpty)
    .take(2)
    .map((p) => p[0].toUpperCase())
    .join();

/// A signed-in image from Odoo: the path needs the session cookie.
class OdooImage extends StatelessWidget {
  const OdooImage({
    super.key,
    required this.path,
    this.fit = BoxFit.cover,
    this.placeholder,
  });

  final String path;
  final BoxFit fit;
  final Widget? placeholder;

  @override
  Widget build(BuildContext context) {
    return FutureBuilder(
      future: _Auth.get(),
      builder: (context, snap) {
        final auth = snap.data;
        if (auth == null) return placeholder ?? const SizedBox.shrink();
        final url = path.startsWith('http') ? path : '${auth.base}$path';
        return CachedNetworkImage(
          imageUrl: url,
          httpHeaders: auth.headers,
          fit: fit,
          placeholder: (_, _) => placeholder ?? const SizedBox.shrink(),
          errorWidget: (_, _, _) => placeholder ?? const SizedBox.shrink(),
        );
      },
    );
  }
}

/// Round avatar with initials behind the photo and an optional presence dot.
class ChatAvatar extends StatelessWidget {
  const ChatAvatar({
    super.key,
    required this.name,
    this.path,
    this.size = 48,
    this.status,
    this.group = false,
  });

  final String name;
  final String? path;
  final double size;

  /// 'online', 'away', 'offline' or null for no dot.
  final String? status;
  final bool group;

  @override
  Widget build(BuildContext context) {
    final initials = Container(
      width: size,
      height: size,
      alignment: Alignment.center,
      decoration: BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [
            colorFor(name),
            Color.lerp(colorFor(name), const Color(0xFF142237), 0.32)!,
          ],
        ),
      ),
      child: group
          ? Icon(Icons.groups_rounded, color: Colors.white, size: size * 0.5)
          : Text(
              initialsOf(name),
              style: TextStyle(
                color: Colors.white,
                fontWeight: FontWeight.w700,
                fontSize: size * 0.36,
              ),
            ),
    );
    final dot = switch (status) {
      'online' => const Color(0xFF22C55E),
      'away' => const Color(0xFFF59E0B),
      _ => null,
    };
    return SizedBox(
      width: size,
      height: size,
      child: Stack(
        clipBehavior: Clip.none,
        children: [
          ClipOval(
            child: SizedBox(
              width: size,
              height: size,
              child: path == null
                  ? initials
                  : Stack(
                      fit: StackFit.expand,
                      children: [
                        initials,
                        OdooImage(path: path!, placeholder: initials),
                      ],
                    ),
            ),
          ),
          if (dot != null)
            Positioned(
              right: 0,
              bottom: 0,
              child: Container(
                width: size * 0.28,
                height: size * 0.28,
                decoration: BoxDecoration(
                  color: dot,
                  shape: BoxShape.circle,
                  border: Border.all(
                    color: Theme.of(context).colorScheme.surface,
                    width: 2,
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}

/// One tick sent, two grey delivered, two blue seen; a clock while sending.
class MessageTicks extends StatelessWidget {
  const MessageTicks({
    super.key,
    required this.state,
    this.color,
    this.size = 16,
  });

  final MessageState? state;
  final Color? color;
  final double size;

  @override
  Widget build(BuildContext context) {
    final muted = color ?? Theme.of(context).colorScheme.onSurfaceVariant;
    return switch (state) {
      MessageState.sending => Icon(
        Icons.schedule_rounded,
        size: size - 2,
        color: muted,
      ),
      MessageState.failed => Icon(
        Icons.error_outline_rounded,
        size: size,
        color: Colors.redAccent,
      ),
      MessageState.sent => Icon(Icons.done_rounded, size: size, color: muted),
      MessageState.delivered => Icon(
        Icons.done_all_rounded,
        size: size,
        color: muted,
      ),
      MessageState.seen => Icon(
        Icons.done_all_rounded,
        size: size,
        color: const Color(0xFF38BDF8),
      ),
      null => const SizedBox.shrink(),
    };
  }
}

/// "09:41", "Yesterday", "Mon", "12 Sep".
String listTime(DateTime? t) {
  if (t == null) return '';
  final now = DateTime.now();
  final today = DateTime(now.year, now.month, now.day);
  final day = DateTime(t.year, t.month, t.day);
  final diff = today.difference(day).inDays;
  if (diff == 0) return DateFormat.Hm().format(t);
  if (diff == 1) return 'Yesterday';
  if (diff < 7) return DateFormat.E().format(t);
  return DateFormat('d MMM').format(t);
}

/// "Today", "Yesterday", "Monday, 12 Sep".
String dayLabel(DateTime t) {
  final now = DateTime.now();
  final today = DateTime(now.year, now.month, now.day);
  final day = DateTime(t.year, t.month, t.day);
  final diff = today.difference(day).inDays;
  if (diff == 0) return 'Today';
  if (diff == 1) return 'Yesterday';
  if (diff < 7) return DateFormat.EEEE().format(t);
  return DateFormat('EEE, d MMM yyyy').format(t);
}

/// "online", "last seen today at 09:41", "offline".
String presenceText(ChatPerson? p) {
  if (p == null) return '';
  if (p.online) return 'online';
  if (p.away) return 'away';
  final seen = p.lastSeen;
  if (seen == null) return p.job.isNotEmpty ? p.job : 'offline';
  return 'last seen ${dayLabel(seen).toLowerCase()} at ${DateFormat.Hm().format(seen)}';
}

String durationText(int seconds) {
  if (seconds <= 0) return '';
  final m = seconds ~/ 60;
  final s = seconds % 60;
  if (m >= 60) return '${m ~/ 60}h ${m % 60}m';
  return m > 0 ? '$m:${s.toString().padLeft(2, '0')} min' : '${s}s';
}

/// A refusal from the server as a short sentence, with the admin hint where
/// only an administrator can fix it.
String denialText(String? code, String? message) {
  switch (code) {
    case 'call_ended':
      return 'This call has already ended.';
    case 'callee_busy':
      return message ?? 'They are on another call.';
    case 'ice_not_configured':
      return 'Calls are not set up yet. Ask your administrator to add a call server in kormiDotHRM settings.';
    case 'turn_unreachable':
      return 'The call could not connect. The network may be blocking calls — ask your administrator to set up a TURN server.';
    case 'calls_disabled':
      return 'Calls are turned off for your company.';
    case 'video_disabled':
      return 'Video calls are turned off for your company.';
    case 'portal_not_allowed':
      return message ?? 'Your account is not allowed to do this.';
    case 'blocked':
      return message ?? 'You are blocked due to a violation.';
    case 'recipient_blocked':
      return message ?? 'This person cannot receive messages right now.';
    case 'file_too_large':
      return message ?? 'This file is too large.';
    case 'file_type_not_allowed':
      return 'Your company does not allow sending this kind of file.';
    case 'network_error':
      return 'No connection. Check your internet and try again.';
  }
  return message ?? 'Something went wrong.';
}
