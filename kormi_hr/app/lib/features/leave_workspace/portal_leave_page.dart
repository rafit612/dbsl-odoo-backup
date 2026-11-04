import 'package:kormi_hr/core/offline/offline_queue.dart';
import 'package:material_ui/material_ui.dart';

import '../leave_balance/leave_balance_strip.dart';
import 'package:intl/intl.dart';
import '../../core/api/kormi_api.dart';
import '../../core/api/kormi_plane.dart';
import '../../core/design/kormi_widgets.dart';
import '../workforce/workspace_shortcuts.dart';
import 'leave_stats_page.dart';

/// Portal users use the same Kormi controls, with only the operations the
/// grant-checked backend can serve. No direct hr.leave ACLs are required.
class PortalLeavePage extends StatefulWidget {
  const PortalLeavePage({super.key, this.manager = false});
  final bool manager;
  @override
  State<PortalLeavePage> createState() => _PortalLeavePageState();
}

class _PortalLeavePageState extends State<PortalLeavePage> {
  List<Map<String, Object?>> _records = [];
  Map<String, Object?> _balance = {};
  final _balanceKey = GlobalKey<LeaveBalanceStripState>();
  bool _loading = true;
  String? _error, _filter;
  int _offset = 0, _count = 0;
  final Set<int> _busy = {};
  int _generation = 0;
  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final generation = ++_generation;
    _balanceKey.currentState?.reload();
    setState(() {
      _loading = true;
      _error = null;
    });
    final results = await Future.wait([
      KormiApi.leaveList(
        employeeId: widget.manager ? null : KormiAccess.employeeId,
        state: _filter,
        offset: _offset,
      ),
      KormiApi.leaveDashboard(),
    ]);
    if (!mounted || generation != _generation) return;
    setState(() {
      _loading = false;
      if (!results.first.ok) {
        _error = results.first.displayMessage;
        return;
      }
      _records = results.first.records;
      _count =
          (results.first.data['count'] as num?)?.toInt() ?? _records.length;
      if (results.last.ok) _balance = results.last.data;
    });
  }

  Future<void> _act(Map<String, Object?> row, bool refuse) async {
    final id = row['id'] as int;
    if (_busy.contains(id)) return;
    if (refuse) {
      final confirmed = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('Refuse this request?'),
          content: Text('${row['employee_name']} · ${row['leave_type']}'),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Keep request'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(context, true),
              child: const Text('Refuse request'),
            ),
          ],
        ),
      );
      if (confirmed != true || !mounted) return;
    }
    setState(() => _busy.add(id));
    final result = await KormiApi.approveLeave(id, refuse: refuse);
    if (!mounted) return;
    setState(() => _busy.remove(id));
    if (result.error == 'network_error') {
      final verb = refuse ? 'Refuse' : 'Approve';
      final agreed = await OfflineQueue.confirm(
        context: context,
        title: 'No internet connection',
        body:
            '$verb this request when you are back online? Your decision is '
            'kept on this phone until then.',
        action: '$verb later',
      );
      if (!agreed) return;
      await OfflineQueue.instance.enqueue('leave_decision', {
        'plane': 'portal',
        'leave_id': id,
        'action': refuse ? 'refuse' : 'approve',
      }, label: '$verb time off · ${row['employee_name']}');
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text(
              'Saved on this phone — it will be sent when you are back online.',
            ),
          ),
        );
      }
      return;
    }
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(result.ok ? 'Request updated' : result.displayMessage),
      ),
    );
    if (result.ok) await _load();
  }

  Future<void> _request() async {
    final added = await Navigator.push<bool>(
      context,
      MaterialPageRoute(builder: (_) => const PortalLeaveRequestPage()),
    );
    if (added == true && mounted) {
      _offset = 0;
      await _load();
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      floatingActionButton: KormiAccess.canRequestLeave && _records.isNotEmpty
          ? FloatingActionButton.extended(
              onPressed: _request,
              icon: const Icon(Icons.add_rounded),
              label: const Text('Request leave'),
            )
          : null,
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(20, 12, 20, 100),
          physics: const AlwaysScrollableScrollPhysics(),
          children: [
            // Time-off tools (allocations, public holidays, mandatory days),
            // the same strip internal managers see. Hides itself when the
            // grant allows none of them.
            if (widget.manager) ...[
              const WorkspaceShortcuts(group: ShortcutGroup.timeOff),
              const SizedBox(height: 12),
            ],
            // A manager also sees the team's balances; a plain employee never
            // gets this card (the server would refuse them anyway).
            if (widget.manager && KormiAccess.hasLeaveBalance) ...[
              KormiCard(
                padding: const EdgeInsets.all(18),
                onTap: () => Navigator.push(
                  context,
                  MaterialPageRoute(builder: (_) => const TeamBalancesPage()),
                ),
                child: Row(
                  children: [
                    Icon(
                      Icons.groups_outlined,
                      color: theme.colorScheme.primary,
                    ),
                    const SizedBox(width: 14),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'Team balances',
                            style: theme.textTheme.titleMedium,
                          ),
                          const SizedBox(height: 2),
                          Text(
                            'Time off left for each person in your team',
                            style: theme.textTheme.bodySmall,
                          ),
                        ],
                      ),
                    ),
                    const Icon(Icons.chevron_right_rounded),
                  ],
                ),
              ),
              const SizedBox(height: 12),
            ],
            if (widget.manager && KormiAccess.canViewLeaveStats) ...[
              KormiCard(
                padding: const EdgeInsets.all(18),
                onTap: () => Navigator.push(
                  context,
                  MaterialPageRoute(builder: (_) => const LeaveStatsPage()),
                ),
                child: Row(
                  children: [
                    Icon(
                      Icons.insights_outlined,
                      color: theme.colorScheme.primary,
                    ),
                    const SizedBox(width: 14),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'Time-off statistics',
                            style: theme.textTheme.titleMedium,
                          ),
                          const SizedBox(height: 2),
                          Text(
                            'Approved days, pending requests and employee ranking',
                            style: theme.textTheme.bodySmall,
                          ),
                        ],
                      ),
                    ),
                    const Icon(Icons.chevron_right_rounded),
                  ],
                ),
              ),
              const SizedBox(height: 16),
            ],
            // Own balance, one card per leave type — for portal employees and
            // portal managers alike (a manager takes time off too). Falls
            // back to the single total when the server has no balance cards.
            if (KormiAccess.hasLeaveBalance) ...[
              LeaveBalanceStrip(key: _balanceKey),
              const SizedBox(height: 20),
            ] else if (!widget.manager && _balance.isNotEmpty) ...[
              KormiCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Your time off', style: theme.textTheme.titleMedium),
                    const SizedBox(height: 12),
                    Text(
                      _days(_balance['remaining_days']),
                      style: theme.textTheme.headlineMedium,
                    ),
                    const SizedBox(height: 6),
                    Text(
                      'Allocation balance · ${_plural(_balance['pending_requests'], 'pending request')}',
                      style: theme.textTheme.bodySmall,
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 20),
            ],
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final entry in const <String?, String>{
                  null: 'All',
                  'confirm': 'Pending',
                  'validate1': 'Second approval',
                  'validate': 'Approved',
                  'refuse': 'Refused',
                }.entries)
                  ChoiceChip(
                    label: Text(entry.value),
                    selected: _filter == entry.key,
                    onSelected: (_) {
                      _filter = entry.key;
                      _offset = 0;
                      _load();
                    },
                  ),
              ],
            ),
            const SizedBox(height: 20),
            if (_loading)
              const Padding(
                padding: EdgeInsets.all(40),
                child: Center(child: CircularProgressIndicator()),
              )
            else if (_error != null)
              KormiEmpty(
                icon: Icons.cloud_off_rounded,
                title: 'Could not load time off',
                body: _error!,
                action: OutlinedButton(
                  onPressed: _load,
                  child: const Text('Try again'),
                ),
              )
            else if (_records.isEmpty)
              KormiEmpty(
                icon: Icons.event_available_outlined,
                title: 'No requests here',
                body: widget.manager
                    // A manager on Approvals is looking for other
                    // people's requests, not their own.
                    ? 'Requests from your team will appear here for approval. Try another filter.'
                    : 'Your leave requests will appear here. Try another filter.',
                action: KormiAccess.canRequestLeave
                    ? FilledButton.icon(
                        onPressed: _request,
                        icon: const Icon(Icons.add_rounded),
                        label: const Text('Request leave'),
                      )
                    : null,
              )
            else ...[
              ..._records.map(
                (row) => Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: KormiCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Wrap(
                          spacing: 12,
                          runSpacing: 8,
                          children: [
                            Text(
                              '${row['leave_type'] ?? 'Time off'}',
                              style: theme.textTheme.titleMedium,
                            ),
                            KormiStatusPill(
                              label: leaveStateLabel('${row['state']}'),
                              tone: row['state'] == 'validate'
                                  ? KormiTone.success
                                  : row['state'] == 'refuse'
                                  ? KormiTone.danger
                                  : KormiTone.warning,
                            ),
                          ],
                        ),
                        if (widget.manager) ...[
                          const SizedBox(height: 8),
                          Text('${row['employee_name'] ?? ''}'),
                        ],
                        const SizedBox(height: 12),
                        Text(
                          '${leaveDate(row['date_from'])} — ${leaveDate(row['date_to'])}',
                          style: theme.textTheme.bodyMedium,
                        ),
                        const SizedBox(height: 4),
                        Text(
                          _days(row['number_of_days']),
                          style: theme.textTheme.bodySmall,
                        ),
                        if (row['description'] != null) ...[
                          const SizedBox(height: 10),
                          Text(
                            '${row['description']}',
                            style: theme.textTheme.bodySmall,
                          ),
                        ],
                        if (widget.manager &&
                            KormiAccess.canApproveLeave &&
                            row['employee_id'] != KormiAccess.employeeId &&
                            [
                              'confirm',
                              'validate1',
                            ].contains(row['state'])) ...[
                          const SizedBox(height: 16),
                          Wrap(
                            spacing: 12,
                            runSpacing: 8,
                            children: [
                              FilledButton(
                                onPressed: _busy.contains(row['id'])
                                    ? null
                                    : () => _act(row, false),
                                child: Text(
                                  _busy.contains(row['id'])
                                      ? 'Updating…'
                                      : 'Approve',
                                ),
                              ),
                              OutlinedButton(
                                onPressed: _busy.contains(row['id'])
                                    ? null
                                    : () => _act(row, true),
                                child: const Text('Refuse'),
                              ),
                            ],
                          ),
                        ],
                      ],
                    ),
                  ),
                ),
              ),
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  IconButton(
                    tooltip: 'Previous page',
                    onPressed: _offset > 0
                        ? () {
                            _offset -= 40;
                            _load();
                          }
                        : null,
                    icon: const Icon(Icons.chevron_left_rounded),
                  ),
                  Text(
                    '${_offset + 1}–${_offset + _records.length} of $_count',
                    style: theme.textTheme.bodySmall,
                  ),
                  IconButton(
                    tooltip: 'Next page',
                    onPressed: _offset + _records.length < _count
                        ? () {
                            _offset += 40;
                            _load();
                          }
                        : null,
                    icon: const Icon(Icons.chevron_right_rounded),
                  ),
                ],
              ),
            ],
          ],
        ),
      ),
    );
  }
}

String leaveStateLabel(String state) =>
    const {
      'draft': 'Draft',
      'confirm': 'Pending',
      'validate1': 'Second approval',
      'validate': 'Approved',
      'refuse': 'Refused',
      'cancel': 'Cancelled',
    }[state] ??
    state;
String leaveDate(Object? value) {
  if (value is! String) return '—';
  final parsed = DateTime.tryParse(
    value.replaceFirst(' ', 'T') +
        (value.contains('Z') || value.contains('+') ? '' : 'Z'),
  );
  return parsed == null
      ? '—'
      : DateFormat('d MMM yyyy').format(parsed.toLocal());
}

class PortalLeaveRequestPage extends StatefulWidget {
  const PortalLeaveRequestPage({super.key});
  @override
  State<PortalLeaveRequestPage> createState() => _PortalLeaveRequestPageState();
}

class _PortalLeaveRequestPageState extends State<PortalLeaveRequestPage> {
  final _form = GlobalKey<FormState>();
  final _description = TextEditingController();
  late Future<KormiResult> _types;
  int? _type;
  DateTimeRange? _dates;
  bool _saving = false;
  String? _error;
  @override
  void initState() {
    super.initState();
    _types = KormiApi.leaveTypes();
  }

  @override
  void dispose() {
    _description.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    if (!_form.currentState!.validate()) return;
    if (_dates == null) {
      setState(() => _error = 'Choose a start and end date.');
      return;
    }
    setState(() {
      _saving = true;
      _error = null;
    });
    final result = await KormiApi.requestLeave(
      typeId: _type!,
      from: DateFormat('yyyy-MM-dd').format(_dates!.start),
      to: DateFormat('yyyy-MM-dd').format(_dates!.end),
      description: _description.text.trim(),
    );
    if (!mounted) return;
    setState(() => _saving = false);
    if (result.error == 'network_error') {
      final agreed = await OfflineQueue.confirm(
        context: context,
        title: 'No internet connection',
        body:
            'Send this time-off request when you are back online? It is kept '
            'on this phone until then.',
        action: 'Send later',
      );
      if (!agreed || !mounted) return;
      await OfflineQueue.instance.enqueue(
        'leave_request',
        {
          'plane': 'portal',
          'leave_type_id': _type,
          'date_from': DateFormat('yyyy-MM-dd').format(_dates!.start),
          'date_to': DateFormat('yyyy-MM-dd').format(_dates!.end),
          'description': _description.text.trim(),
        },
        label: 'Time-off request ${DateFormat('d MMM').format(_dates!.start)}',
      );
      if (mounted) Navigator.pop(context, true);
      return;
    }
    if (result.ok) {
      Navigator.pop(context, true);
    } else {
      setState(() => _error = result.displayMessage);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Request time off')),
    body: FutureBuilder<KormiResult>(
      future: _types,
      builder: (context, snapshot) {
        if (!snapshot.hasData)
          return const Center(child: CircularProgressIndicator());
        if (!snapshot.data!.ok)
          return KormiEmpty(
            icon: Icons.cloud_off_rounded,
            title: 'Could not load leave types',
            body: snapshot.data!.displayMessage,
            action: OutlinedButton(
              onPressed: () => setState(() => _types = KormiApi.leaveTypes()),
              child: const Text('Retry'),
            ),
          );
        return SingleChildScrollView(
          padding: const EdgeInsets.all(20),
          child: Form(
            key: _form,
            child: KormiCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    'Make room for what matters',
                    style: Theme.of(context).textTheme.titleLarge,
                  ),
                  const SizedBox(height: 8),
                  const Text(
                    'Your company’s working schedule determines the number of leave days.',
                  ),
                  const SizedBox(height: 24),
                  DropdownButtonFormField<int>(
                    initialValue: _type,
                    isExpanded: true,
                    decoration: const InputDecoration(labelText: 'Leave type'),
                    items: snapshot.data!.records
                        .map(
                          (r) => DropdownMenuItem(
                            value: r['id'] as int,
                            child: Text('${r['name']}'),
                          ),
                        )
                        .toList(),
                    onChanged: _saving
                        ? null
                        : (value) => setState(() => _type = value),
                    validator: (value) =>
                        value == null ? 'Select a leave type.' : null,
                  ),
                  const SizedBox(height: 16),
                  OutlinedButton.icon(
                    icon: const Icon(Icons.date_range_rounded),
                    label: Text(
                      _dates == null
                          ? 'Choose dates'
                          : '${DateFormat('d MMM').format(_dates!.start)} — ${DateFormat('d MMM yyyy').format(_dates!.end)}',
                    ),
                    onPressed: _saving
                        ? null
                        : () async {
                            final now = DateTime.now();
                            final dates = await showDateRangePicker(
                              context: context,
                              firstDate: DateTime(now.year - 1),
                              lastDate: DateTime(now.year + 3),
                              initialDateRange: _dates,
                            );
                            if (dates != null && mounted)
                              setState(() => _dates = dates);
                          },
                  ),
                  const SizedBox(height: 16),
                  TextFormField(
                    controller: _description,
                    enabled: !_saving,
                    minLines: 3,
                    maxLines: 5,
                    decoration: const InputDecoration(
                      labelText: 'Reason (optional)',
                      alignLabelWithHint: true,
                    ),
                  ),
                  if (_error != null) ...[
                    const SizedBox(height: 16),
                    Text(
                      _error!,
                      style: TextStyle(
                        color: Theme.of(context).colorScheme.error,
                      ),
                    ),
                  ],
                  const SizedBox(height: 24),
                  FilledButton(
                    onPressed: _saving ? null : _save,
                    child: Text(_saving ? 'Submitting…' : 'Submit request'),
                  ),
                ],
              ),
            ),
          ),
        );
      },
    ),
  );
}

/// "2 days", "1 day", "1.5 days" — not the raw "2.0 days" float.
String _days(Object? value) {
  if (value is! num) return '—';
  final text = value == value.roundToDouble()
      ? value.toInt().toString()
      : value.toStringAsFixed(1);
  return '$text ${value == 1 ? 'day' : 'days'}';
}

String _plural(Object? value, String noun) {
  final n = value is num ? value.toInt() : 0;
  return '$n $noun${n == 1 ? '' : 's'}';
}
