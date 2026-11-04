import 'package:material_ui/material_ui.dart';
import 'package:intl/intl.dart';

import '../../core/api/kormi_api.dart';
import '../../core/const/pagination.dart';
import '../../core/design/kormi_widgets.dart';
import '../../core/notifications/kormi_notification_center.dart';
import '../../core/offline/offline_queue.dart';
import '../approvals/approval_pages.dart';
import '../expenses/expense_pages.dart';
import '../recruitment/recruitment_pages.dart';
import '../../core/design/kormi_person_avatar.dart';
import '../ai/ai_features.dart';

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

/// The page's tabs come from the server: General (everything, the default)
/// then one per kind of HR news this database has — Leave, Overtime, Late,
/// Payslips, Approvals, Recruitment. Odoo's own inbox and activities are in
/// them too, sorted by the record they are about.
const _fallbackTabs = [
  (key: 'general', label: 'General', icon: 'all'),
  (key: 'leave', label: 'Leave', icon: 'leave'),
];

IconData _tabIcon(String icon) => switch (icon) {
  'leave' => Icons.event_note_rounded,
  'overtime' => Icons.more_time_rounded,
  'late' => Icons.running_with_errors_rounded,
  'payslip' => Icons.receipt_long_rounded,
  'approvals' => Icons.fact_check_rounded,
  'recruitment' => Icons.person_search_rounded,
  _ => Icons.inbox_rounded,
};

class _NotificationsPageState extends State<NotificationsPage>
    with TickerProviderStateMixin {
  List<({String key, String label, String icon})> _tabs = _fallbackTabs;
  late TabController _controller = _newController();
  late List<GlobalKey<_TabFeedState>> _feeds = _newKeys();
  final Map<String, int> _unread = {};

  TabController _newController() =>
      TabController(length: _tabs.length, vsync: this)
        ..addListener(() => setState(() {}));

  List<GlobalKey<_TabFeedState>> _newKeys() => [
    for (final _ in _tabs) GlobalKey<_TabFeedState>(),
  ];

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  void _counts(KormiResult result) {
    final total = result.data['unread'];
    if (total is num) KormiNotificationCenter.unread.value = total.toInt();
    final tabs = result.data['tabs'];
    if (tabs is List && mounted) {
      final next = [
        for (final t in tabs.whereType<Map>())
          (
            key: '${t['key']}',
            label: '${t['label']}',
            icon: '${t['icon'] ?? t['key']}',
          ),
      ];
      final same =
          next.length == _tabs.length &&
          [
            for (var i = 0; i < next.length; i++) next[i].key == _tabs[i].key,
          ].every((x) => x);
      if (next.isNotEmpty && !same) {
        final keep = _tabs[_controller.index].key;
        setState(() {
          _controller.dispose();
          _tabs = next;
          _feeds = _newKeys();
          _controller = _newController();
          final at = _tabs.indexWhere((t) => t.key == keep);
          if (at >= 0) _controller.index = at;
        });
      }
    }
    final byTab = result.data['unread_by_tab'];
    if (byTab is Map && mounted) {
      setState(() {
        byTab.forEach((k, v) {
          if (v is num) _unread['$k'] = v.toInt();
        });
      });
    }
  }

  void _read(String tab, int count) {
    setState(() {
      _unread[tab] = ((_unread[tab] ?? 0) - count).clamp(0, 1 << 30);
      if (tab != 'general') {
        _unread['general'] = ((_unread['general'] ?? 0) - count).clamp(
          0,
          1 << 30,
        );
      }
    });
    final total = KormiNotificationCenter.unread.value - count;
    KormiNotificationCenter.unread.value = total < 0 ? 0 : total;
  }

  @override
  Widget build(BuildContext context) {
    final current = _tabs[_controller.index].key;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Notifications'),
        actions: [
          if ((_unread[current] ?? 0) > 0)
            TextButton(
              onPressed: () =>
                  _feeds[_controller.index].currentState?.markAllRead(),
              child: const Text('Mark all read'),
            ),
        ],
        bottom: TabBar(
          controller: _controller,
          // Many tabs on a phone: scroll, icon over a short label.
          isScrollable: true,
          tabAlignment: TabAlignment.start,
          tabs: [
            for (final t in _tabs)
              Tab(
                height: 60,
                icon: Badge(
                  isLabelVisible: (_unread[t.key] ?? 0) > 0,
                  label: Text('${_unread[t.key] ?? 0}'),
                  child: Icon(_tabIcon(t.icon), size: 22),
                ),
                text: t.label,
              ),
          ],
        ),
      ),
      body: TabBarView(
        controller: _controller,
        children: [
          for (var i = 0; i < _tabs.length; i++)
            _TabFeed(
              key: _feeds[i],
              tab: _tabs[i].key,
              onCounts: _counts,
              onRead: (n) => _read(_tabs[i].key, n),
              onJump: (tab) {
                final at = _tabs.indexWhere((t) => t.key == tab);
                if (at >= 0) _controller.animateTo(at);
              },
            ),
        ],
      ),
    );
  }
}

/// One tab's notifications, newest first, loaded a page at a time.
class _TabFeed extends StatefulWidget {
  const _TabFeed({
    super.key,
    required this.tab,
    required this.onCounts,
    required this.onRead,
    this.onJump,
  });

  final String tab;

  /// Opens another tab (the AI digest's lines point to theirs).
  final void Function(String tab)? onJump;
  final void Function(KormiResult) onCounts;
  final void Function(int count) onRead;

  @override
  State<_TabFeed> createState() => _TabFeedState();
}

class _TabFeedState extends State<_TabFeed> with AutomaticKeepAliveClientMixin {
  final List<Map<String, Object?>> _items = [];
  bool _loading = true;
  bool _loadingMore = false;
  bool _hasMore = true;
  String? _error;

  /// Rows being approved or refused, so their buttons show a spinner and
  /// cannot be pressed twice.
  final Set<int> _acting = {};

  @override
  bool get wantKeepAlive => true;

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
      tab: widget.tab,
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
    widget.onCounts(result);
  }

  Future<void> _loadMore() async {
    if (_loadingMore || !_hasMore || _loading) return;
    setState(() => _loadingMore = true);
    final result = await KormiApi.notificationsFeed(
      limit: KormiPaging.pageSize,
      offset: _items.length,
      tab: widget.tab,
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

  /// Kormi rows are numbered; Odoo inbox items are `m<id>`, activities
  /// `a<id>`.
  Object _key(Map<String, Object?> n) => n['id'] ?? 0;

  /// The number of a Kormi row; 0 for Odoo items (they are never approved
  /// or refused from here).
  int _id(Map<String, Object?> n) {
    final id = n['id'];
    return id is num ? id.toInt() : 0;
  }

  bool _isUnread(Map<String, Object?> n) => n['read'] != true;

  Future<void> _markRead(Map<String, Object?> n) async {
    if (!_isUnread(n)) return;
    setState(() => n['read'] = true);
    widget.onRead(1);
    final done = await KormiApi.notificationsRead(ids: [_key(n)]);
    if (!done.ok) {
      // Not recorded (offline, server refused): show it unread again rather
      // than pretend, so it is not silently lost.
      if (mounted) setState(() => n['read'] = false);
      widget.onRead(-1);
      return;
    }
    // Recount from the server once it has it: a background poll that left
    // before this read used to bring the old count (and bold row) back.
    final result = await KormiApi.notificationsFeed(limit: 1, tab: widget.tab);
    if (result.ok && mounted) widget.onCounts(result);
  }

  Future<void> markAllRead() async {
    setState(() {
      for (final n in _items) {
        n['read'] = true;
      }
    });
    await KormiApi.notificationsRead(all: true, tab: widget.tab);
    // Recount from the server: unread rows may sit beyond the loaded page.
    final result = await KormiApi.notificationsFeed(limit: 1, tab: widget.tab);
    if (result.ok) widget.onCounts(result);
  }

  Future<void> _open(Map<String, Object?> n) async {
    await _markRead(n);
    if (!mounted) return;
    final model = n['model'];
    final resId = (n['res_id'] as num?)?.toInt();
    if (resId != null && resId > 0) {
      final page = switch (model) {
        'hr.expense' => ExpenseDetailPage(expenseId: resId),
        'approval.request' => ApprovalDetailPage(requestId: resId),
        'hr.applicant' => RecruitmentApplicantPage(applicantId: resId),
        _ => null,
      };
      if (page != null) {
        Navigator.of(context).push(MaterialPageRoute(builder: (_) => page));
        return;
      }
    }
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
      await OfflineQueue.instance.enqueue('leave_decision', {
        'plane': 'notification',
        'notification_id': id,
        'action': refuse ? 'refuse' : 'approve',
      }, label: '${refuse ? 'Refuse' : 'Approve'}: ${n['title']}');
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
    super.build(context);
    return RefreshIndicator(onRefresh: _load, child: _body());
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
        children: [
          const SizedBox(height: 80),
          KormiEmpty(
            icon: Icons.notifications_none_rounded,
            title: 'Nothing here yet',
            body: _emptyText,
          ),
        ],
      );
    }
    // General tab: an AI digest of the unread ones on top (hidden when the
    // AI cannot run or there is nothing unread).
    final header = widget.tab == 'general' ? 1 : 0;
    return ListView.separated(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.symmetric(vertical: 8),
      itemCount: header + _items.length + (_hasMore ? 1 : 0),
      separatorBuilder: (_, index) =>
          index < header ? const SizedBox.shrink() : const Divider(height: 1),
      itemBuilder: (context, rawIndex) {
        if (rawIndex < header) return AiDigestCard(onTab: widget.onJump);
        final index = rawIndex - header;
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
            if (n['kind'] == 'odoo_message' &&
                (n['author_user_id'] as num? ?? 0) > 0)
              KormiPersonAvatar(
                name: '${n['author'] ?? ''}',
                userId: (n['author_user_id'] as num).toInt(),
                size: 36,
              )
            else
              CircleAvatar(
                radius: 18,
                backgroundColor: theme.colorScheme.primary.withValues(
                  alpha: 0.10,
                ),
                child: Icon(
                  _icon(n),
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
                  if (n['kind'] == 'odoo_message' &&
                      '${n['author'] ?? ''}'.isNotEmpty) ...[
                    const SizedBox(height: 2),
                    Text('${n['author']}', style: theme.textTheme.bodySmall),
                  ],
                  if ('${n['body'] ?? ''}'.isNotEmpty) ...[
                    const SizedBox(height: 4),
                    Text(
                      '${n['body']}',
                      style: theme.textTheme.bodyMedium,
                      maxLines: 4,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ],
                  if (n['kind'] == 'odoo_activity') ...[
                    const SizedBox(height: 6),
                    KormiStatusPill(
                      label: _due(n),
                      tone: n['state'] == 'overdue'
                          ? KormiTone.danger
                          : n['state'] == 'today'
                          ? KormiTone.warning
                          : KormiTone.info,
                    ),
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

  String get _emptyText => switch (widget.tab) {
    'leave' => 'Time-off requests, decisions and Odoo messages about them.',
    'overtime' => 'Overtime alerts will appear here.',
    'late' => 'Late check-ins will appear here.',
    'payslip' => 'News about your payslips will appear here.',
    'approvals' => 'Expenses and approval requests will appear here.',
    'recruitment' => 'New applications and recruitment news.',
    _ => 'Everything from Kormi HR and your Odoo inbox shows here.',
  };

  IconData _icon(Map<String, Object?> n) {
    switch (n['kind']) {
      case 'leave_request':
        return Icons.event_note_rounded;
      case 'leave_decision':
        return Icons.task_alt_rounded;
      case 'new_applicants':
        return Icons.person_search_rounded;
      case 'odoo_activity':
        return Icons.checklist_rounded;
    }
    final category = '${n['category'] ?? ''}';
    return category.isEmpty || category == 'general'
        ? Icons.notifications_none_rounded
        : _tabIcon(category == 'payslip' ? 'payslip' : category);
  }

  /// "To do · due 3 Oct" for an Odoo activity.
  String _due(Map<String, Object?> n) {
    final due = DateTime.tryParse('${n['due'] ?? ''}');
    if (due == null) return 'To do';
    return switch (n['state']) {
      'overdue' => 'Overdue · ${DateFormat('d MMM').format(due)}',
      'today' => 'Due today',
      _ => 'To do · due ${DateFormat('d MMM').format(due)}',
    };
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
