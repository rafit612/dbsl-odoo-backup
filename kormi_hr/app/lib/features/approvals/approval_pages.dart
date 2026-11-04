import 'package:material_ui/material_ui.dart';

import '../../core/api/kormi_api.dart';
import '../../core/api/kormi_plane.dart';
import '../../core/design/kormi_odoo_search.dart';
import '../../core/design/kormi_person_avatar.dart';
import '../../core/design/kormi_tokens.dart';
import '../../core/design/kormi_ui.dart';
import '../../core/design/kormi_widgets.dart';
import '../../core/utils/kormi_time.dart';
import '../expenses/expense_pages.dart' show kormiMoney, pickKormiDocument;

/// Odoo Approvals (an Enterprise app): business trips, borrowing items,
/// payments… Request one by category, follow it, and — as one of its
/// approvers — approve or refuse it.
///
/// Everything goes through `/kormi/api/v1/approvals/*` with the person's own
/// Odoo rights. Shown only where the server has the Approvals app, and never
/// to portal users.

String? _name(Object? ref) => ref is Map ? '${ref['name'] ?? ''}' : null;

(String, KormiTone) approvalStatus(Object? status) => switch (status) {
  'new' => ('To submit', KormiTone.neutral),
  'pending' => ('Submitted', KormiTone.info),
  'approved' => ('Approved', KormiTone.success),
  'refused' => ('Refused', KormiTone.danger),
  'cancel' => ('Cancelled', KormiTone.neutral),
  'waiting' => ('Waiting', KormiTone.neutral),
  _ => ('$status', KormiTone.neutral),
};

void _snack(BuildContext context, String text) =>
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));

// ─────────────────────────────────────────────────────────────────────────────
// List
// ─────────────────────────────────────────────────────────────────────────────

class ApprovalsPage extends StatefulWidget {
  const ApprovalsPage({super.key, this.initialTab = 0, this.status});

  /// 0 = mine, 1 = to review, 2 = all (officers).
  final int initialTab;

  /// Open "Mine" on one status ('pending' from the dashboard).
  final String? status;

  @override
  State<ApprovalsPage> createState() => _ApprovalsPageState();
}

class _ApprovalsPageState extends State<ApprovalsPage> {
  final _mineKey = GlobalKey<_RequestListState>();

  // Odoo's search view for requests, from the server.
  late final Future<KormiResult> _meta = KormiApi.approvalsMeta();

  Future<void> _new() async {
    final saved = await Navigator.push<bool>(
      context,
      MaterialPageRoute(builder: (_) => const ApprovalCategoryPage()),
    );
    if (saved == true) _mineKey.currentState?.reload();
  }

  OdooSearchState _initial(String scope) {
    if (scope != 'mine') return OdooSearchState();
    return switch (widget.status) {
      'pending' => OdooSearchState(filters: {'submitted'}),
      'approved' => OdooSearchState(filters: {'approved'}),
      'new' => OdooSearchState(filters: {'to_submit'}),
      _ => OdooSearchState(),
    };
  }

  @override
  Widget build(BuildContext context) {
    // A portal manager only reads the team's requests.
    final readOnly = KormiAccess.approvalsReadOnly;
    final tabs = readOnly
        ? const <(String, String)>[('all', 'Team')]
        : <(String, String)>[
            ('mine', 'Mine'),
            if (KormiAccess.canReviewApprovals) ('to_review', 'To review'),
            if (KormiAccess.isApprovalOfficer) ('all', 'All'),
          ];
    return DefaultTabController(
      length: tabs.length,
      initialIndex: widget.initialTab.clamp(0, tabs.length - 1),
      child: Scaffold(
        appBar: AppBar(
          title: Text(readOnly ? 'Team requests' : 'Approvals'),
          bottom: tabs.length > 1
              ? TabBar(tabs: [for (final t in tabs) Tab(text: t.$2)])
              : null,
        ),
        floatingActionButton: readOnly
            ? null
            : FloatingActionButton.extended(
                onPressed: _new,
                icon: const Icon(Icons.add_rounded),
                label: const Text('New request'),
              ),
        body: FutureBuilder<KormiResult>(
          future: _meta,
          builder: (context, snapshot) {
            if (snapshot.connectionState != ConnectionState.done) {
              return const Center(child: CircularProgressIndicator());
            }
            final spec = OdooSearchSpec.fromJson(snapshot.data?.data['search']);
            Widget list(String scope) => _RequestList(
              key: scope == 'mine' ? _mineKey : null,
              scope: scope,
              spec: spec,
              search: _initial(scope),
            );
            return tabs.length > 1
                ? TabBarView(children: [for (final t in tabs) list(t.$1)])
                : list(tabs.first.$1);
          },
        ),
      ),
    );
  }
}

class _RequestList extends StatefulWidget {
  const _RequestList({
    super.key,
    required this.scope,
    required this.spec,
    required this.search,
  });

  final String scope;
  final OdooSearchSpec spec;
  final OdooSearchState search;

  @override
  State<_RequestList> createState() => _RequestListState();
}

class _RequestListState extends State<_RequestList>
    with AutomaticKeepAliveClientMixin {
  late final OdooSearchState _search = widget.search;
  late Future<KormiResult> _future = _load();
  final List<Map<String, Object?>> _more = [];
  bool _loadingMore = false;

  @override
  bool get wantKeepAlive => true;

  Future<KormiResult> _load({int offset = 0}) => KormiApi.approvalsList(
    scope: widget.scope,
    search: _search.toParams(),
    groupBy: _search.groupBy,
    offset: offset,
  );

  Future<void> reload() async {
    setState(() {
      _more.clear();
      _future = _load();
    });
    await _future;
  }

  List<Map<String, Object?>> _rows(KormiResult result) =>
      (result.data['requests'] as List? ?? const [])
          .whereType<Map>()
          .map((e) => Map<String, Object?>.from(e))
          .toList();

  Future<void> _loadMore(int loaded) async {
    setState(() => _loadingMore = true);
    final next = await _load(offset: loaded);
    if (!mounted) return;
    setState(() {
      _loadingMore = false;
      if (next.ok) _more.addAll(_rows(next));
    });
  }

  Future<List<Map<String, Object?>>> _groupRows(
    Object? value,
    int offset,
  ) async {
    final result = await KormiApi.approvalsList(
      scope: widget.scope,
      search: _search.toParams(),
      groupBy: _search.groupBy,
      groupValue: value,
      openGroup: true,
      offset: offset,
    );
    return result.ok ? _rows(result) : const [];
  }

  Widget _tile(Map<String, Object?> row) => _RequestTile(
    row: row,
    showOwner: widget.scope != 'mine',
    onTap: () async {
      await Navigator.push(
        context,
        MaterialPageRoute(
          builder: (_) => ApprovalDetailPage(requestId: row['id'] as int),
        ),
      );
      if (mounted) reload();
    },
  );

  @override
  Widget build(BuildContext context) {
    super.build(context);
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
          child: OdooSearchBar(
            spec: widget.spec,
            state: _search,
            scope: widget.scope,
            hint: 'Search requests',
            onChanged: reload,
            aiTarget: 'approvals',
          ),
        ),
        Expanded(
          child: FutureBuilder<KormiResult>(
            future: _future,
            builder: (context, snapshot) {
              if (snapshot.connectionState != ConnectionState.done) {
                return const Center(child: CircularProgressIndicator());
              }
              final result = snapshot.data!;
              if (!result.ok) {
                return KormiEmpty(
                  icon: Icons.approval_outlined,
                  title: 'Approvals unavailable',
                  body: result.displayMessage,
                );
              }
              final groups = (result.data['groups'] as List? ?? const [])
                  .whereType<Map>()
                  .map((e) => Map<String, Object?>.from(e))
                  .toList();
              final rows = [..._rows(result), ..._more];
              final total = result.data['count'] as num? ?? rows.length;
              final empty = result.data.containsKey('groups')
                  ? groups.isEmpty
                  : rows.isEmpty;
              return RefreshIndicator(
                onRefresh: reload,
                child: ListView(
                  padding: const EdgeInsets.fromLTRB(16, 8, 16, 96),
                  physics: const AlwaysScrollableScrollPhysics(),
                  children: [
                    if (empty)
                      Padding(
                        padding: const EdgeInsets.only(top: 48),
                        child: KormiEmpty(
                          icon: Icons.approval_outlined,
                          title: _search.active
                              ? 'No matching requests'
                              : widget.scope == 'to_review'
                              ? 'Nothing waiting for you'
                              : 'No requests',
                          body: _search.active
                              ? 'Change the search or the filters.'
                              : widget.scope == 'mine'
                              ? 'Tap "New request" to ask for an approval.'
                              : 'Requests you approve appear here.',
                        ),
                      ),
                    for (final g in groups)
                      OdooGroupTile(
                        key: ValueKey('${_search.groupBy}:${g['value']}'),
                        group: g,
                        leading: _search.groupBy == 'owner' && g['value'] is num
                            ? KormiPersonAvatar(
                                name: '${g['label']}',
                                userId: (g['value'] as num).toInt(),
                                size: 36,
                              )
                            : null,
                        load: (offset) => _groupRows(g['value'], offset),
                        rowBuilder: _tile,
                      ),
                    for (final row in rows) ...[
                      _tile(row),
                      const SizedBox(height: KormiSpace.xs),
                    ],
                    if (groups.isEmpty && rows.length < total)
                      Center(
                        child: TextButton(
                          onPressed: _loadingMore
                              ? null
                              : () => _loadMore(rows.length),
                          child: Text(
                            _loadingMore
                                ? 'Loading…'
                                : 'Load more (${rows.length} of $total)',
                          ),
                        ),
                      ),
                  ],
                ),
              );
            },
          ),
        ),
      ],
    );
  }
}

class _RequestTile extends StatelessWidget {
  const _RequestTile({required this.row, this.onTap, this.showOwner = false});

  final Map<String, Object?> row;
  final VoidCallback? onTap;
  final bool showOwner;

  @override
  Widget build(BuildContext context) {
    final (label, tone) = approvalStatus(row['status']);
    final when = row['date'] ?? row['date_start'] ?? row['submitted_on'];
    final sub = [
      if (showOwner) _name(row['owner']),
      _name(row['category']),
      if (when != null) kormiOdooDateTime(when),
    ].whereType<String>().where((e) => e.isNotEmpty).join(' · ');
    return KormiCard(
      padding: const EdgeInsets.all(KormiSpace.md),
      onTap: onTap,
      child: Row(
        children: [
          if (showOwner && row['owner'] is Map) ...[
            KormiPersonAvatar(
              name: _name(row['owner']) ?? '',
              userId: (row['owner'] as Map)['id'] as int?,
              size: 36,
            ),
            const SizedBox(width: KormiSpace.sm),
          ],
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '${row['name']}',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: Theme.of(context).textTheme.titleSmall,
                ),
                const SizedBox(height: 2),
                Text(
                  sub,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ],
            ),
          ),
          const SizedBox(width: KormiSpace.sm),
          KormiStatusPill(label: label, tone: tone),
        ],
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// New request: category, then the fields that category asks for
// ─────────────────────────────────────────────────────────────────────────────

class ApprovalCategoryPage extends StatelessWidget {
  const ApprovalCategoryPage({super.key});

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('What do you need?')),
    body: FutureBuilder<KormiResult>(
      future: KormiApi.approvalsMeta(),
      builder: (context, snapshot) {
        if (snapshot.connectionState != ConnectionState.done) {
          return const Center(child: CircularProgressIndicator());
        }
        final result = snapshot.data!;
        if (!result.ok) {
          return KormiEmpty(
            icon: Icons.approval_outlined,
            title: 'Approvals unavailable',
            body: result.displayMessage,
          );
        }
        final categories = (result.data['categories'] as List? ?? const [])
            .whereType<Map>()
            .map((e) => Map<String, Object?>.from(e))
            .toList();
        if (categories.isEmpty) {
          return const KormiEmpty(
            icon: Icons.category_outlined,
            title: 'No approval types',
            body: 'Ask your Odoo administrator to add approval types.',
          );
        }
        return ListView(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
          children: [
            for (final c in categories) ...[
              KormiCard(
                padding: const EdgeInsets.all(KormiSpace.md),
                onTap: c['app_supported'] == true
                    ? () async {
                        final saved = await Navigator.push<bool>(
                          context,
                          MaterialPageRoute(
                            builder: (_) => ApprovalFormPage(category: c),
                          ),
                        );
                        if (saved == true && context.mounted) {
                          Navigator.pop(context, true);
                        }
                      }
                    : () => _snack(
                        context,
                        'This type needs product lines. Create it in Odoo.',
                      ),
                child: ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.approval_outlined),
                  title: Text('${c['name']}'),
                  subtitle: '${c['description'] ?? ''}'.isEmpty
                      ? null
                      : Text(
                          '${c['description']}',
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                        ),
                  trailing: c['app_supported'] == true
                      ? const Icon(Icons.chevron_right_rounded)
                      : const KormiOdooTag(),
                ),
              ),
              const SizedBox(height: KormiSpace.xs),
            ],
          ],
        );
      },
    ),
  );
}

class ApprovalFormPage extends StatefulWidget {
  const ApprovalFormPage({super.key, required this.category, this.existing});

  final Map<String, Object?> category;
  final Map<String, Object?>? existing;

  @override
  State<ApprovalFormPage> createState() => _ApprovalFormPageState();
}

class _ApprovalFormPageState extends State<ApprovalFormPage> {
  final _subject = TextEditingController();
  final _description = TextEditingController();
  final _amount = TextEditingController();
  final _quantity = TextEditingController();
  final _reference = TextEditingController();
  final _location = TextEditingController();
  DateTime? _date;
  DateTimeRange? _period;
  final List<Map<String, Object?>> _files = [];
  bool _busy = false;

  Map<String, Object?> get _flags {
    final f = widget.category['fields'];
    return f is Map ? Map<String, Object?>.from(f) : const {};
  }

  bool _shown(String key) => (_flags[key] ?? 'no') != 'no';
  bool _required(String key) => _flags[key] == 'required';

  @override
  void initState() {
    super.initState();
    final e = widget.existing;
    _subject.text = '${e?['name'] ?? widget.category['name'] ?? ''}';
    if (e != null) {
      _description.text = '${e['description'] ?? ''}';
      if ((e['amount'] as num? ?? 0) != 0) _amount.text = '${e['amount']}';
      if ((e['quantity'] as num? ?? 0) != 0) {
        _quantity.text = '${e['quantity']}';
      }
      _reference.text = '${e['reference'] ?? ''}';
      _location.text = '${e['location'] ?? ''}';
      _date = kormiParseOdoo(e['date']);
      final start = kormiParseOdoo(e['date_start']);
      final end = kormiParseOdoo(e['date_end']);
      if (start != null && end != null) {
        _period = DateTimeRange(start: start, end: end);
      }
    }
  }

  @override
  void dispose() {
    for (final c in [
      _subject,
      _description,
      _amount,
      _quantity,
      _reference,
      _location,
    ]) {
      c.dispose();
    }
    super.dispose();
  }

  String _utc(DateTime local) => local.toUtc().toIso8601String();

  Future<void> _save({required bool submit}) async {
    final missing = <String>[
      if (_required('date') && _date == null) 'date',
      if (_required('period') && _period == null) 'period',
      if (_required('amount') && _amount.text.trim().isEmpty) 'amount',
      if (_required('quantity') && _quantity.text.trim().isEmpty) 'quantity',
      if (_required('reference') && _reference.text.trim().isEmpty) 'reference',
      if (_required('location') && _location.text.trim().isEmpty) 'location',
    ];
    if (submit && missing.isNotEmpty) {
      _snack(context, 'Fill in: ${missing.join(', ')}.');
      return;
    }
    if (submit &&
        widget.category['requires_document'] == true &&
        _files.isEmpty &&
        (widget.existing?['attachments'] as num? ?? 0) == 0) {
      _snack(context, 'This request needs a document attached.');
      return;
    }
    final data = <String, Object?>{
      if (widget.existing == null) 'category_id': widget.category['id'],
      'name': _subject.text.trim(),
      'description': _description.text.trim(),
      if (_shown('date') && _date != null) 'date': _utc(_date!),
      if (_shown('period') && _period != null) ...{
        'date_start': _utc(_period!.start),
        'date_end': _utc(
          DateTime(
            _period!.end.year,
            _period!.end.month,
            _period!.end.day,
            23,
            59,
          ),
        ),
      },
      if (_shown('amount') && _amount.text.trim().isNotEmpty)
        'amount': double.tryParse(_amount.text.replaceAll(',', '').trim()),
      if (_shown('quantity') && _quantity.text.trim().isNotEmpty)
        'quantity': double.tryParse(_quantity.text.trim()),
      if (_shown('reference')) 'reference': _reference.text.trim(),
      if (_shown('location')) 'location': _location.text.trim(),
    };
    setState(() => _busy = true);
    final result = await KormiApi.approvalSave(
      id: widget.existing?['id'] as int?,
      data: data,
      files: _files,
      submit: submit,
    );
    if (!mounted) return;
    setState(() => _busy = false);
    if (!result.ok) {
      _snack(context, result.displayMessage);
      return;
    }
    _snack(context, submit ? 'Request submitted.' : 'Request saved.');
    Navigator.pop(context, true);
  }

  String _label(String text, String key) => _required(key) ? '$text *' : text;

  @override
  Widget build(BuildContext context) {
    final minimum = widget.category['minimum_approvers'];
    return Scaffold(
      appBar: AppBar(title: Text('${widget.category['name']}')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
        children: [
          KormiField(label: 'Subject', controller: _subject),
          const SizedBox(height: KormiSpace.md),
          if (_shown('date')) ...[
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: const Icon(Icons.event_outlined),
              title: Text(_label('Date', 'date')),
              subtitle: Text(_date == null ? 'Not set' : kormiDateTime(_date!)),
              onTap: () async {
                final now = DateTime.now();
                final day = await showDatePicker(
                  context: context,
                  initialDate: _date ?? now,
                  firstDate: DateTime(now.year - 1),
                  lastDate: DateTime(now.year + 3),
                );
                if (day == null || !context.mounted) return;
                final time = await showTimePicker(
                  context: context,
                  initialTime: TimeOfDay.fromDateTime(_date ?? now),
                );
                setState(
                  () => _date = DateTime(
                    day.year,
                    day.month,
                    day.day,
                    time?.hour ?? 9,
                    time?.minute ?? 0,
                  ),
                );
              },
            ),
          ],
          if (_shown('period')) ...[
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: const Icon(Icons.date_range_outlined),
              title: Text(_label('Period', 'period')),
              subtitle: Text(
                _period == null
                    ? 'Not set'
                    : '${MaterialLocalizations.of(context).formatMediumDate(_period!.start)}'
                          ' – ${MaterialLocalizations.of(context).formatMediumDate(_period!.end)}',
              ),
              onTap: () async {
                final now = DateTime.now();
                final range = await showDateRangePicker(
                  context: context,
                  initialDateRange: _period,
                  firstDate: DateTime(now.year - 1),
                  lastDate: DateTime(now.year + 3),
                );
                if (range != null) setState(() => _period = range);
              },
            ),
          ],
          if (_shown('amount')) ...[
            KormiField(
              label: _label('Amount', 'amount'),
              controller: _amount,
              keyboardType: const TextInputType.numberWithOptions(
                decimal: true,
              ),
            ),
            const SizedBox(height: KormiSpace.md),
          ],
          if (_shown('quantity')) ...[
            KormiField(
              label: _label('Quantity', 'quantity'),
              controller: _quantity,
              keyboardType: const TextInputType.numberWithOptions(
                decimal: true,
              ),
            ),
            const SizedBox(height: KormiSpace.md),
          ],
          if (_shown('reference')) ...[
            KormiField(
              label: _label('Reference', 'reference'),
              controller: _reference,
            ),
            const SizedBox(height: KormiSpace.md),
          ],
          if (_shown('location')) ...[
            KormiField(
              label: _label('Location', 'location'),
              controller: _location,
            ),
            const SizedBox(height: KormiSpace.md),
          ],
          KormiField(
            label: 'Description',
            controller: _description,
            maxLines: 4,
          ),
          const SizedBox(height: KormiSpace.md),
          Row(
            children: [
              Expanded(
                child: Text(
                  widget.category['requires_document'] == true
                      ? 'Documents *'
                      : 'Documents',
                  style: Theme.of(context).textTheme.titleSmall,
                ),
              ),
              TextButton.icon(
                onPressed: () async {
                  final doc = await pickKormiDocument(context);
                  if (doc != null) setState(() => _files.add(doc));
                },
                icon: const Icon(Icons.attach_file_rounded),
                label: const Text('Attach'),
              ),
            ],
          ),
          for (final (i, f) in _files.indexed)
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: const Icon(Icons.description_outlined),
              title: Text('${f['name']}', overflow: TextOverflow.ellipsis),
              trailing: IconButton(
                icon: const Icon(Icons.close_rounded),
                onPressed: () => setState(() => _files.removeAt(i)),
              ),
            ),
          if (minimum is num && minimum > 1)
            Padding(
              padding: const EdgeInsets.only(top: KormiSpace.xs),
              child: Text(
                'Needs $minimum approvals.',
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ),
          const SizedBox(height: KormiSpace.lg),
          KormiButton(
            label: 'Submit request',
            icon: Icons.send_rounded,
            busy: _busy,
            onPressed: _busy ? null : () => _save(submit: true),
          ),
          const SizedBox(height: KormiSpace.sm),
          KormiButton(
            label: 'Save as draft',
            kind: KormiButtonKind.secondary,
            onPressed: _busy ? null : () => _save(submit: false),
          ),
        ],
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Detail
// ─────────────────────────────────────────────────────────────────────────────

class ApprovalDetailPage extends StatefulWidget {
  const ApprovalDetailPage({super.key, required this.requestId});

  final int requestId;

  @override
  State<ApprovalDetailPage> createState() => _ApprovalDetailPageState();
}

class _ApprovalDetailPageState extends State<ApprovalDetailPage> {
  late Future<KormiResult> _future = KormiApi.approval(widget.requestId);
  bool _busy = false;

  Future<void> _reload() async {
    setState(() {
      _future = KormiApi.approval(widget.requestId);
    });
    await _future;
  }

  Future<void> _act(String action) async {
    String? reason;
    if (action == 'refuse') {
      final controller = TextEditingController();
      reason = await showDialog<String>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('Refuse request'),
          content: TextField(
            controller: controller,
            autofocus: true,
            maxLines: 3,
            decoration: const InputDecoration(labelText: 'Reason (optional)'),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context),
              child: const Text('Cancel'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(context, controller.text.trim()),
              child: const Text('Refuse'),
            ),
          ],
        ),
      );
      controller.dispose();
      if (reason == null || !mounted) return;
    }
    if (action == 'delete' || action == 'cancel') {
      final sure = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: Text(
            action == 'delete'
                ? 'Delete this request?'
                : 'Cancel this request?',
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('No'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(context, true),
              child: const Text('Yes'),
            ),
          ],
        ),
      );
      if (sure != true) return;
    }
    setState(() => _busy = true);
    final result = await KormiApi.approvalAct(
      widget.requestId,
      action,
      reason: reason,
    );
    if (!mounted) return;
    setState(() => _busy = false);
    if (!result.ok) {
      _snack(context, result.displayMessage);
      return;
    }
    if (action == 'delete') {
      Navigator.pop(context, true);
      return;
    }
    _reload();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Request')),
    body: FutureBuilder<KormiResult>(
      future: _future,
      builder: (context, snapshot) {
        if (snapshot.connectionState != ConnectionState.done) {
          return const Center(child: CircularProgressIndicator());
        }
        final result = snapshot.data!;
        if (!result.ok) {
          return KormiEmpty(
            icon: Icons.approval_outlined,
            title: 'Cannot open this request',
            body: result.displayMessage,
          );
        }
        final r = result.data;
        final (label, tone) = approvalStatus(r['status']);
        final approvers = (r['approvers'] as List? ?? const [])
            .whereType<Map>();
        final files = (r['files'] as List? ?? const []).whereType<Map>();
        final products = (r['products'] as List? ?? const []).whereType<Map>();
        Widget line(String title, Object? value) =>
            value == null || '$value'.isEmpty || value == 0 || value == 0.0
            ? const SizedBox.shrink()
            : ListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                title: Text(title),
                trailing: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 220),
                  child: Text('$value', textAlign: TextAlign.end, maxLines: 2),
                ),
              );
        final buttons = <Widget>[
          if (r['can_approve'] == true)
            KormiButton(
              label: 'Approve',
              icon: Icons.check_rounded,
              busy: _busy,
              onPressed: _busy ? null : () => _act('approve'),
            ),
          if (r['can_refuse'] == true)
            KormiButton(
              label: 'Refuse',
              kind: KormiButtonKind.danger,
              onPressed: _busy ? null : () => _act('refuse'),
            ),
          if (r['can_submit'] == true)
            KormiButton(
              label: 'Submit request',
              icon: Icons.send_rounded,
              busy: _busy,
              onPressed: _busy ? null : () => _act('submit'),
            ),
          if (r['can_edit'] == true)
            KormiButton(
              label: 'Edit',
              kind: KormiButtonKind.secondary,
              onPressed: () async {
                final category = r['category_detail'];
                final saved = await Navigator.push<bool>(
                  context,
                  MaterialPageRoute(
                    builder: (_) => ApprovalFormPage(
                      category: category is Map
                          ? Map<String, Object?>.from(category)
                          : const {},
                      existing: r,
                    ),
                  ),
                );
                if (saved == true) _reload();
              },
            ),
          if (r['can_withdraw'] == true)
            KormiButton(
              label: 'Withdraw my decision',
              kind: KormiButtonKind.quiet,
              onPressed: _busy ? null : () => _act('withdraw'),
            ),
          if (r['can_draft'] == true)
            KormiButton(
              label: 'Back to draft',
              kind: KormiButtonKind.quiet,
              onPressed: _busy ? null : () => _act('draft'),
            ),
          if (r['can_cancel'] == true)
            KormiButton(
              label: 'Cancel request',
              kind: KormiButtonKind.quiet,
              onPressed: _busy ? null : () => _act('cancel'),
            ),
          if (r['can_delete'] == true)
            KormiButton(
              label: 'Delete',
              kind: KormiButtonKind.quiet,
              onPressed: _busy ? null : () => _act('delete'),
            ),
        ];
        return RefreshIndicator(
          onRefresh: _reload,
          child: ListView(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
            children: [
              KormiCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Expanded(
                          child: Text(
                            '${r['name']}',
                            style: Theme.of(context).textTheme.titleMedium,
                          ),
                        ),
                        KormiStatusPill(label: label, tone: tone),
                      ],
                    ),
                    const SizedBox(height: 4),
                    Text(
                      _name(r['category']) ?? '',
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                    if (r['owner'] is Map) ...[
                      const SizedBox(height: KormiSpace.xs),
                      KormiPersonLabel(
                        name: _name(r['owner']) ?? '',
                        userId: (r['owner'] as Map)['id'] as int?,
                      ),
                    ],
                  ],
                ),
              ),
              const SizedBox(height: KormiSpace.sm),
              line(
                'Date',
                r['date'] == null ? null : kormiOdooDateTime(r['date']),
              ),
              line(
                'From',
                r['date_start'] == null
                    ? null
                    : kormiOdooDateTime(r['date_start']),
              ),
              line(
                'To',
                r['date_end'] == null ? null : kormiOdooDateTime(r['date_end']),
              ),
              line(
                'Amount',
                (r['amount'] as num? ?? 0) == 0
                    ? null
                    : kormiMoney(r['amount']),
              ),
              line('Quantity', r['quantity']),
              line('Reference', r['reference']),
              line('Location', r['location']),
              line('Contact', _name(r['partner'])),
              line(
                'Submitted',
                r['submitted_on'] == null
                    ? null
                    : kormiOdooDateTime(r['submitted_on']),
              ),
              if ('${r['description'] ?? ''}'.isNotEmpty) ...[
                const SizedBox(height: KormiSpace.xs),
                Text('${r['description']}'),
              ],
              if (products.isNotEmpty) ...[
                const SizedBox(height: KormiSpace.md),
                Text('Products', style: Theme.of(context).textTheme.titleSmall),
                for (final p in products)
                  ListTile(
                    dense: true,
                    contentPadding: EdgeInsets.zero,
                    title: Text(_name(p['product']) ?? '${p['description']}'),
                    trailing: Text('× ${p['quantity']}'),
                  ),
              ],
              const SizedBox(height: KormiSpace.md),
              Text('Approvers', style: Theme.of(context).textTheme.titleSmall),
              for (final a in approvers)
                ListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  leading: KormiPersonAvatar(
                    name: _name(a['user']) ?? '',
                    userId: (a['user'] as Map?)?['id'] as int?,
                  ),
                  title: Text(_name(a['user']) ?? ''),
                  subtitle: a['required'] == true
                      ? const Text('Required')
                      : null,
                  trailing: KormiStatusPill(
                    label: switch (a['status']) {
                      'new' => 'Not asked yet',
                      'pending' => 'To approve',
                      _ => approvalStatus(a['status']).$1,
                    },
                    tone: approvalStatus(a['status']).$2,
                  ),
                ),
              const SizedBox(height: KormiSpace.md),
              Text('Documents', style: Theme.of(context).textTheme.titleSmall),
              if (files.isEmpty)
                const Padding(
                  padding: EdgeInsets.symmetric(vertical: 8),
                  child: Text('None attached.'),
                ),
              for (final f in files)
                ListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.description_outlined),
                  title: Text('${f['name']}', overflow: TextOverflow.ellipsis),
                ),
              const SizedBox(height: KormiSpace.lg),
              for (final b in buttons) ...[
                b,
                const SizedBox(height: KormiSpace.sm),
              ],
            ],
          ),
        );
      },
    ),
  );
}
