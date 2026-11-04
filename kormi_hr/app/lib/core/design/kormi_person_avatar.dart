import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../api/kormi_api.dart';
import '../services/odoo_session_manager.dart';
import 'kormi_widgets.dart';

/// A small round photo next to a person's name, initials until it arrives.
///
/// Photos come from signed links (`/kormi/api/v1/avatars`): an image request
/// carries no Odoo session, and portal users may not read employee photos,
/// so the server signs a link only for people this user may already see.
/// Requests from one screen are batched into one call and cached for the
/// session; without the Kormi module, or for anyone not signed, it stays
/// initials.
class KormiPersonAvatar extends StatefulWidget {
  const KormiPersonAvatar({
    super.key,
    required this.name,
    this.employeeId,
    this.userId,
    this.size = 32,
  });

  final String name;
  final int? employeeId;

  /// A user rather than an employee (approvers, request owners).
  final int? userId;
  final double size;

  @override
  State<KormiPersonAvatar> createState() => _KormiPersonAvatarState();
}

class _KormiPersonAvatarState extends State<KormiPersonAvatar> {
  late String? _url = KormiAvatarLinks.instance.cached(
    employeeId: widget.employeeId,
    userId: widget.userId,
  );

  @override
  void initState() {
    super.initState();
    _resolve();
  }

  @override
  void didUpdateWidget(KormiPersonAvatar old) {
    super.didUpdateWidget(old);
    if (old.employeeId != widget.employeeId || old.userId != widget.userId) {
      _url = null;
      _resolve();
    }
  }

  Future<void> _resolve() async {
    final url = await KormiAvatarLinks.instance.url(
      employeeId: widget.employeeId,
      userId: widget.userId,
    );
    if (mounted && url != null && url != _url) setState(() => _url = url);
  }

  @override
  Widget build(BuildContext context) =>
      KormiAvatar(name: widget.name, imageUrl: _url, size: widget.size);
}

/// Batches and caches signed photo links.
class KormiAvatarLinks {
  KormiAvatarLinks._();

  static final instance = KormiAvatarLinks._();

  final Map<String, String?> _known = {};
  final Map<String, Completer<String?>> _waiting = {};
  final Set<int> _employees = {};
  final Set<int> _users = {};
  Timer? _flush;
  String? _server;
  String? _owner; // server + session: another user must not reuse links

  /// Forget everything (sign-out, another server).
  void clear() {
    _known.clear();
    _server = null;
    _owner = null;
  }

  /// Already-known link, without waiting (no flicker on rebuilds).
  String? cached({int? employeeId, int? userId}) => employeeId != null
      ? _known['e$employeeId']
      : userId != null
      ? _known['u$userId']
      : null;

  Future<String?> url({int? employeeId, int? userId}) async {
    final key = employeeId != null
        ? 'e$employeeId'
        : userId != null
        ? 'u$userId'
        : null;
    if (key == null) return null;
    final session = await OdooSessionManager.getCurrentSession();
    if (session == null) return null;
    final owner = '${session.serverUrl}|${session.sessionId}';
    if (_owner != owner) {
      clear();
      _server = session.serverUrl;
      _owner = owner;
    }
    if (_known.containsKey(key)) return _known[key];
    final waiting = _waiting.putIfAbsent(key, Completer<String?>.new);
    if (employeeId != null) _employees.add(employeeId);
    if (userId != null) _users.add(userId);
    _flush ??= Timer(const Duration(milliseconds: 60), _send);
    return waiting.future;
  }

  Future<void> _send() async {
    _flush = null;
    final employees = _employees.toList();
    final users = _users.toList();
    _employees.clear();
    _users.clear();
    final result = await KormiApi.call('/avatars', {
      if (employees.isNotEmpty) 'employee_ids': employees,
      if (users.isNotEmpty) 'user_ids': users,
    });
    final base = (_server ?? '').endsWith('/')
        ? _server!.substring(0, _server!.length - 1)
        : (_server ?? '');
    Map<String, Object?> part(String name) {
      final value = result.ok ? result.data[name] : null;
      return value is Map ? Map<String, Object?>.from(value) : const {};
    }

    final e = part('employees'), u = part('users');
    void settle(String key, Object? path) {
      final url = path is String && path.isNotEmpty ? '$base$path' : null;
      _known[key] = url;
      _waiting.remove(key)?.complete(url);
    }

    for (final id in employees) {
      settle('e$id', e['$id']);
    }
    for (final id in users) {
      settle('u$id', u['$id']);
    }
  }
}

/// Name with its photo in front — the row most lists need.
class KormiPersonLabel extends StatelessWidget {
  const KormiPersonLabel({
    super.key,
    required this.name,
    this.employeeId,
    this.userId,
    this.size = 24,
    this.style,
    this.maxLines = 1,
  });

  final String name;
  final int? employeeId;
  final int? userId;
  final double size;
  final TextStyle? style;
  final int maxLines;

  @override
  Widget build(BuildContext context) => Row(
    mainAxisSize: MainAxisSize.min,
    children: [
      KormiPersonAvatar(
        name: name,
        employeeId: employeeId,
        userId: userId,
        size: size,
      ),
      const SizedBox(width: 8),
      Flexible(
        child: Text(
          name,
          maxLines: maxLines,
          overflow: TextOverflow.ellipsis,
          style: style,
        ),
      ),
    ],
  );
}

/// Coloured initials circle with the person's photo laid over it once the
/// signed link arrives — for screens that keep their own avatar colours.
class KormiInitialsPhoto extends StatelessWidget {
  const KormiInitialsPhoto({
    super.key,
    required this.initials,
    required this.color,
    required this.size,
    this.employeeId,
    this.userId,
    this.textColor = Colors.white,
  });

  final String initials;
  final Color color;
  final Color textColor;
  final double size;
  final int? employeeId;
  final int? userId;

  @override
  Widget build(BuildContext context) {
    Widget circle(String? url) => CircleAvatar(
      radius: size / 2,
      backgroundColor: color,
      foregroundImage: url == null ? null : NetworkImage(url),
      onForegroundImageError: url == null ? null : (_, _) {},
      child: Text(
        initials,
        style: TextStyle(
          color: textColor,
          fontSize: size * 0.38,
          fontWeight: FontWeight.w700,
        ),
      ),
    );
    if (employeeId == null && userId == null) return circle(null);
    return FutureBuilder<String?>(
      initialData: KormiAvatarLinks.instance.cached(
        employeeId: employeeId,
        userId: userId,
      ),
      future: KormiAvatarLinks.instance.url(
        employeeId: employeeId,
        userId: userId,
      ),
      builder: (context, snap) => circle(snap.data),
    );
  }
}
