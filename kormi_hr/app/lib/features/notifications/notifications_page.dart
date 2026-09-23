import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import '../../core/api/kormi_api.dart';
import '../../core/const/pagination.dart';
import '../../core/design/kormi_widgets.dart';
import '../../core/notifications/kormi_notification_center.dart';
import '../../core/offline/offline_queue.dart';
import '../recruitment/recruitment_pages.dart';

/// Every notification, newest first.
///
/// This is where notifications live once there is more than one. A pop-up
/// is fine for a single time-off request, but three requests meant three
/// dialogs to dismiss one after another, and they came back on the next
/// launch. Now several at once become one line pointing here, the bell shows
/// how many are unread, and tapping a notification in the phone's tray opens
/// this page.
class NotificationsPage extends StatefulWidget {
  const NotificationsPage({super.key});

  @override
  State<NotificationsPage> createState() => _NotificationsPageState();
}

class _NotificationsPageState extends State<NotificationsPage> {
  final List<Map<String, Object?>> _items = [];
  bool _loading = true;
  bool _loadingMore = false;
  bool _hasMore = true;
  String? _error;

  /// Rows being approved or refused, so their buttons show a spinner and
  /// cannot be pressed twice.
  final Set<int> _acting = {};

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    final result = await KormiApi.notificationsFeed(
      limit: KormiPaging.pageSize,
    );
    if (!mounted) return;
    if (!result.ok) {
      setState(() {
        _loading = false;
        _error = result.displayMessage;
      });
      return;
    }
    final rows = _rows(result);
    setState(() {
      _items
        ..clear()
        ..addAll(rows);
      _hasMore = rows.length >= KormiPaging.pageSize;
      _loading = false;
    });
    _syncBadge(result);
  }

  Future<void> _loadMore() async {
    if (_loadingMore || !_hasMore || _loading) return;
    setState(() => _loadingMore = true);
    final result = await KormiApi.notificationsFeed(
      limit: KormiPaging.pageSize,
      offset: _items.length,
    );
    if (!mounted) return;
    final rows = result.ok ? _rows(result) : const <Map<String, Object?>>[];
    setState(() {
      _items.addAll(rows);
      _hasMore = result.ok && rows.length >= KormiPaging.pageSize;
      _loadingMore = false;
    });
  }

  List<Map<String, Object?>> _rows(KormiResult result) =>
      (result.data['notifications'] as List? ?? const [])
          .whereType<Map>()
          .map((e) => Map<String, Object?>.from(e))
          .toList();

  void _syncBadge(KormiResult result) {
    final unread = result.data['unread'];
    if (unread is num) KormiNotificationCenter.unread.value = unread.toInt();
  }

  int _id(Map<String, Object?> n) => (n['id'] as num?)?.toInt() ?? 0;

  bool _isUnread(Map<String, Object?> n) => n['read'] != true;

  Future<void> _markRead(Map<String, Object?> n) async {
    if (!_isUnread(n)) return;
    setState(() => n['read'] = true);
    final count = KormiNotificationCenter.unread.value;
    if (count > 0) KormiNotificationCenter.unread.value = count - 1;
    await KormiApi.notificationsRead(ids: [_id(n)]);
  }

  Future<void> _markAllRead() async {
    setState(() {
      for (final n in _items) {
        n['read'] = true;
      }
    });
    KormiNotificationCenter.unread.value = 0;
    await KormiApi.notificationsRead(all: true);
  }

  Future<void> _open(Map<String, Object?> n) async {
    await _markRead(n);
    if (!mounted) return;
    if (n['kind'] == 'new_applicants') {
      Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) =>
              const RecruitmentApplicationsPage(title: 'All applications'),
        ),
      );
    }
  }

  Future<void> _decide(Map<String, Object?> n, {required bool refuse}) async {
    final id = _id(n);
    setState(() => _acting.add(id));
    final result = await KormiApi.notificationsAct(id, refuse: refuse);
    if (result.error == 'network_error') {
      // The person already chose by pressing the button; keep the decision
      // and send it when the connection is back, as the pop-up does.
      await OfflineQueue.instance.enqueue(
        'leave_decision',
        {
          'plane': 'notification',
          'notification_id': id,
          'action': refuse ? 'refuse' : 'approve',
        },
        label: '${refuse ? 'Refuse' : 'Approve'}: ${n['title']}',
      );
    }
    if (!mounted) return;
    setState(() {
      _acting.remove(id);
      if (result.ok) {
        n['can_act'] = false;
        n['leave_state'] = refuse ? 'refuse' : 'validate';
      }
    });
    await _markRead(n);
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(
          result.ok
              ? (refuse ? 'Time off refused' : 'Time off approved')
              : result.error == 'network_error'
              ? 'No internet — your decision is saved and will be sent when you are back online.'
              : result.displayMessage,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final hasUnread = _items.any(_isUnread);
    return Scaffold(
      appBar: AppBar(
        title: const Text('Notifications'),
        actions: [
          if (hasUnread)
            TextButton(
              onPressed: _markAllRead,
              child: const Text('Mark all read'),
            ),
        ],
      ),
      body: RefreshIndicator(onRefresh: _load, child: _body()),
    );
  }

  Widget _body() {
    if (_loading) {
      return const Center(child: CircularProgressIndicator());
    }
    if (_error != null && _items.isEmpty) {
      return ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        children: [
          const SizedBox(height: 80),
          KormiEmpty(
            icon: Icons.cloud_off_rounded,
            title: 'Cannot load notifications',
            body: _error!,
            action: KormiButton(
              label: 'Try again',
              fullWidth: false,
              onPressed: _load,
            ),
          ),
        ],
      );
    }
    if (_items.isEmpty) {
      return ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        children: const [
          SizedBox(height: 80),
          KormiEmpty(
            icon: Icons.notifications_none_rounded,
            title: 'No notifications',
            body:
                'Time-off requests, decisions and new applications will '
                'appear here.',
          ),
        ],
      );
    }
    return ListView.separated(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.symmetric(vertical: 8),
      itemCount: _items.length + (_hasMore ? 1 : 0),
      separatorBuilder: (_, __) => const Divider(height: 1),
      itemBuilder: (context, index) {
        if (_hasMore && KormiPaging.shouldLoadMore(index, _items.length)) {
          Future.microtask(_loadMore);
        }
        if (index >= _items.length) {
          return const Padding(
            padding: EdgeInsets.symmetric(vertical: 20),
            child: Center(
              child: SizedBox(
                height: 22,
                width: 22,
                child: CircularProgressIndicator(strokeWidth: 2),
              ),
            ),
          );
        }
        return _tile(_items[index]);
      },
    );
  }

  Widget _tile(Map<String, Object?> n) {
    final theme = Theme.of(context);
    final unread = _isUnread(n);
    final id = _id(n);
    final acting = _acting.contains(id);
    final canAct = n['can_act'] == true;

    return InkWell(
      onTap: () => _open(n),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            CircleAvatar(
              radius: 18,
              backgroundColor: theme.colorScheme.primary.withValues(
                alpha: 0.10,
              ),
              child: Icon(
                _icon(n['kind']),
                size: 18,
                color: theme.colorScheme.primary,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          '${n['title'] ?? ''}',
                          style: theme.textTheme.titleSmall?.copyWith(
                            fontWeight: unread
                                ? FontWeight.w700
                                : FontWeight.w500,
                          ),
                        ),
                      ),
                      Text(
                        _when(n['created']),
                        style: theme.textTheme.bodySmall,
                      ),
                    ],
                  ),
                  if ('${n['body'] ?? ''}'.isNotEmpty) ...[
                    const SizedBox(height: 4),
                    Text('${n['body']}', style: theme.textTheme.bodyMedium),
                  ],
                  if (canAct) ...[
                    const SizedBox(height: 8),
                    Row(
                      children: [
                        OutlinedButton(
                          onPressed: acting
                              ? null
                              : () => _decide(n, refuse: true),
                          child: const Text('Refuse'),
                        ),
                        const SizedBox(width: 8),
                        FilledButton(
                          onPressed: acting
                              ? null
                              : () => _decide(n, refuse: false),
                          child: acting
                              ? const SizedBox(
                                  height: 16,
                                  width: 16,
                                  child: CircularProgressIndicator(
                                    strokeWidth: 2,
                                  ),
                                )
                              : const Text('Approve'),
                        ),
                      ],
                    ),
                  ],
                ],
              ),
            ),
            if (unread) ...[
              const SizedBox(width: 8),
              Padding(
                padding: const EdgeInsets.only(top: 6),
                child: Container(
                  width: 8,
                  height: 8,
                  decoration: BoxDecoration(
                    color: theme.colorScheme.primary,
                    shape: BoxShape.circle,
                  ),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }

  IconData _icon(Object? kind) {
    switch (kind) {
      case 'leave_request':
        return Icons.event_note_rounded;
      case 'leave_decision':
        return Icons.task_alt_rounded;
      case 'new_applicants':
        return Icons.person_search_rounded;
      default:
        return Icons.notifications_none_rounded;
    }
  }

  /// The server sends UTC; show it in the phone's own time.
  String _when(Object? created) {
    if (created is! String || created.isEmpty) return '';
    final parsed = DateTime.tryParse('${created.replaceFirst(' ', 'T')}Z');
    if (parsed == null) return '';
    final local = parsed.toLocal();
    final now = DateTime.now();
    final diff = now.difference(local);
    if (diff.inMinutes < 1) return 'now';
    if (diff.inMinutes < 60) return '${diff.inMinutes}m';
    if (diff.inHours < 24 && local.day == now.day) {
      return DateFormat.jm().format(local);
    }
    if (diff.inDays < 7) return DateFormat.E().format(local);
    return DateFormat('d MMM').format(local);
  }
}
