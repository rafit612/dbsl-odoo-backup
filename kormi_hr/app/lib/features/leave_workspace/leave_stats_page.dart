import 'dart:math' as math;

import 'package:fl_chart/fl_chart.dart';
import 'package:material_ui/material_ui.dart';
import 'package:kormi_hr/core/design/kormi_person_avatar.dart';

import '../../core/api/kormi_api.dart';
import '../../core/design/kormi_sheet.dart';
import '../../core/design/kormi_tokens.dart';
import '../../core/design/kormi_widgets.dart';

/// Time-off statistics for HR and managers: totals, requests by status,
/// approved days per month, a breakdown grouped by leave type, department,
/// employee, month or status, and a sortable employee ranking — Odoo's Time
/// Off reporting, cut down for a phone. Filters: period (or a custom date
/// range), leave types, departments and employees.
///
/// The server decides whose time off is counted (the portal grant's scope, or
/// the internal user's Time Off rights) and which filter choices exist; the
/// filters can only narrow that.
class LeaveStatsView extends StatefulWidget {
  const LeaveStatsView({
    super.key,
    this.padding = const EdgeInsets.fromLTRB(0, 4, 0, 100),
  });

  final EdgeInsets padding;

  @override
  State<LeaveStatsView> createState() => _LeaveStatsViewState();
}

enum _Period { thisMonth, lastThreeMonths, thisYear, lastYear, custom }

const _monthNames = [
  'Jan',
  'Feb',
  'Mar',
  'Apr',
  'May',
  'Jun',
  'Jul',
  'Aug',
  'Sep',
  'Oct',
  'Nov',
  'Dec',
];

/// "2026-09" → "Sep 2026".
String _monthLabel(Object? key) {
  final parts = '$key'.split('-');
  final month = parts.length == 2 ? int.tryParse(parts[1]) : null;
  if (month == null || month < 1 || month > 12) return '$key';
  return '${_monthNames[month - 1]} ${parts[0]}';
}

List<Map<String, dynamic>> _mapList(Object? value) => value is List
    ? value.whereType<Map>().map((e) => Map<String, dynamic>.from(e)).toList()
    : const [];

class _LeaveStatsViewState extends State<LeaveStatsView> {
  static const _periods = {
    _Period.thisMonth: 'This month',
    _Period.lastThreeMonths: 'Last 3 months',
    _Period.thisYear: 'This year',
    _Period.lastYear: 'Last year',
  };
  static const _sorts = {
    'approved_days': 'Approved days',
    'requests': 'Requests',
    'pending': 'Pending',
    'refused': 'Refused',
  };
  static const _groupBys = {
    'leave_type': 'Time off type',
    'department': 'Department',
    'employee': 'Employee',
    'month': 'Month',
    'state': 'Status',
  };

  _Period _period = _Period.thisYear;
  DateTimeRange? _customRange;
  String _sort = 'approved_days';
  String _groupBy = 'leave_type';
  final Set<int> _types = {};
  final Set<int> _departments = {};
  final Set<int> _employees = {};
  int _limit = 10;
  bool _showAllGroups = false;
  bool _loading = true;
  String? _error;
  Map<String, Object?> _data = const {};
  Map<String, Object?> _options = const {};

  @override
  void initState() {
    super.initState();
    _load();
  }

  int get _filterCount =>
      _types.length + _departments.length + _employees.length;

  DateTimeRange _range() {
    final now = DateTime.now();
    final thisYear = DateTimeRange(
      start: DateTime(now.year),
      end: DateTime(now.year, 12, 31),
    );
    return switch (_period) {
      _Period.thisMonth => DateTimeRange(
        start: DateTime(now.year, now.month),
        end: DateTime(now.year, now.month + 1, 0),
      ),
      _Period.lastThreeMonths => DateTimeRange(
        start: DateTime(now.year, now.month - 2),
        end: DateTime(now.year, now.month + 1, 0),
      ),
      _Period.thisYear => thisYear,
      _Period.lastYear => DateTimeRange(
        start: DateTime(now.year - 1),
        end: DateTime(now.year - 1, 12, 31),
      ),
      _Period.custom => _customRange ?? thisYear,
    };
  }

  String _date(DateTime value) => value.toIso8601String().split('T').first;

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    final range = _range();
    final result = await KormiApi.leaveStats(
      from: _date(range.start),
      to: _date(range.end),
      sort: _sort,
      limit: _limit,
      groupBy: _groupBy,
      leaveTypeIds: _types.toList(),
      departmentIds: _departments.toList(),
      employeeIds: _employees.toList(),
      withOptions: _options.isEmpty,
    );
    if (!mounted) return;
    setState(() {
      _loading = false;
      if (result.ok) {
        _data = result.data;
        final options = result.data['options'];
        if (options is Map) _options = Map<String, Object?>.from(options);
      } else {
        _data = const {};
        _error = result.message ?? 'Time-off statistics are unavailable.';
      }
    });
  }

  Future<void> _pickCustomRange() async {
    final now = DateTime.now();
    final picked = await showDateRangePicker(
      context: context,
      firstDate: DateTime(now.year - 10),
      lastDate: DateTime(now.year + 2, 12, 31),
      initialDateRange: _customRange ?? _range(),
    );
    if (picked == null || !mounted) return;
    _customRange = picked;
    _period = _Period.custom;
    _limit = 10;
    _load();
  }

  Future<void> _openFilters() async {
    final result = await showModalBottomSheet<(Set<int>, Set<int>, Set<int>)>(
      context: context,
      isScrollControlled: true,
      builder: (_) => _LeaveStatsFilterSheet(
        options: _options,
        types: _types,
        departments: _departments,
        employees: _employees,
      ),
    );
    if (result == null || !mounted) return;
    _types
      ..clear()
      ..addAll(result.$1);
    _departments
      ..clear()
      ..addAll(result.$2);
    _employees
      ..clear()
      ..addAll(result.$3);
    _limit = 10;
    _load();
  }

  String _optionName(String key, int id) {
    for (final option in _mapList(_options[key])) {
      if (option['id'] == id) return '${option['name']}';
    }
    return '#$id';
  }

  Map<String, dynamic> _map(Object? value) =>
      value is Map ? Map<String, dynamic>.from(value) : const {};

  double _double(Object? value) => (value as num?)?.toDouble() ?? 0;

  String _num(Object? value) {
    final number = _double(value);
    return number == number.roundToDouble()
        ? number.toInt().toString()
        : number.toStringAsFixed(1);
  }

  String _count(Object? value, String noun) =>
      '${_num(value)} $noun${_double(value) == 1 ? '' : 's'}';

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final custom = _customRange;
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: widget.padding,
        physics: const AlwaysScrollableScrollPhysics(),
        children: [
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final entry in _periods.entries)
                ChoiceChip(
                  label: Text(entry.value),
                  selected: _period == entry.key,
                  onSelected: _loading
                      ? null
                      : (_) {
                          _period = entry.key;
                          _limit = 10;
                          _load();
                        },
                ),
              ChoiceChip(
                avatar: const Icon(Icons.date_range_rounded, size: 18),
                label: Text(
                  _period == _Period.custom && custom != null
                      ? '${_date(custom.start)} – ${_date(custom.end)}'
                      : 'Custom range',
                ),
                selected: _period == _Period.custom,
                onSelected: _loading ? null : (_) => _pickCustomRange(),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              OutlinedButton.icon(
                onPressed: _loading && _options.isEmpty ? null : _openFilters,
                icon: const Icon(Icons.filter_list_rounded),
                label: Text(
                  _filterCount == 0 ? 'Filters' : 'Filters ($_filterCount)',
                ),
              ),
              if (_filterCount > 0) ...[
                const SizedBox(width: 8),
                TextButton(
                  onPressed: _loading
                      ? null
                      : () {
                          _types.clear();
                          _departments.clear();
                          _employees.clear();
                          _load();
                        },
                  child: const Text('Clear'),
                ),
              ],
            ],
          ),
          if (_filterCount > 0) ...[
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final (key, ids) in [
                  ('leave_types', _types),
                  ('departments', _departments),
                  ('employees', _employees),
                ])
                  for (final id in ids.toList())
                    KormiRemovableChip(
                      label: _optionName(key, id),
                      onRemove: () {
                        if (_loading) return;
                        ids.remove(id);
                        _load();
                      },
                    ),
              ],
            ),
          ],
          const SizedBox(height: 16),
          if (_loading && _data.isEmpty)
            const Padding(
              padding: EdgeInsets.all(40),
              child: Center(child: CircularProgressIndicator()),
            )
          else if (_error != null)
            KormiEmpty(
              icon: Icons.insights_outlined,
              title: 'Could not load statistics',
              body: _error!,
              action: OutlinedButton(
                onPressed: _load,
                child: const Text('Try again'),
              ),
            )
          else ...[
            if (_loading)
              const Padding(
                padding: EdgeInsets.only(bottom: 12),
                child: LinearProgressIndicator(),
              ),
            _kpis(theme, _map(_data['totals'])),
            const SizedBox(height: 16),
            _grouped(theme),
            _byStatus(theme),
            _byMonth(theme),
            _ranking(theme),
          ],
        ],
      ),
    );
  }

  Widget _section(ThemeData theme, String title, Widget child) => Padding(
    padding: const EdgeInsets.only(bottom: 16),
    child: KormiCard(
      padding: const EdgeInsets.all(18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(title, style: theme.textTheme.titleMedium),
          const SizedBox(height: 12),
          child,
        ],
      ),
    ),
  );

  Widget _kpis(ThemeData theme, Map<String, dynamic> totals) {
    final tiles = <(IconData, String, String)>[
      (
        Icons.event_available_outlined,
        _num(totals['approved_days']),
        'Approved days',
      ),
      (
        Icons.hourglass_top_rounded,
        _num(totals['pending_requests']),
        'Pending · ${_count(totals['pending_days'], 'day')}',
      ),
      (Icons.block_rounded, _num(totals['refused_requests']), 'Refused'),
      (
        Icons.beach_access_outlined,
        _num(totals['on_leave_today']),
        'On leave today',
      ),
      (Icons.receipt_long_outlined, _num(totals['requests']), 'Requests'),
      (
        Icons.people_outline_rounded,
        '${_num(totals['employees_with_requests'])}/${_num(totals['employees_in_scope'])}',
        'Employees with time off',
      ),
    ];
    return LayoutBuilder(
      builder: (context, constraints) {
        final width = (constraints.maxWidth - 12) / 2;
        return Wrap(
          spacing: 12,
          runSpacing: 12,
          children: [
            for (final (icon, value, label) in tiles)
              SizedBox(
                width: width,
                child: KormiCard(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Icon(icon, size: 20, color: theme.colorScheme.primary),
                      const SizedBox(height: 8),
                      Text(value, style: theme.textTheme.headlineSmall),
                      const SizedBox(height: 2),
                      Text(
                        label,
                        style: theme.textTheme.bodySmall,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ],
                  ),
                ),
              ),
          ],
        );
      },
    );
  }

  Widget _grouped(ThemeData theme) {
    final rows = _mapList(_data['groups']);
    final shown = _showAllGroups ? rows : rows.take(8).toList();
    final most = rows
        .map((r) => _double(r['approved_days']))
        .fold<double>(0, math.max);
    String name(Map<String, dynamic> row) {
      if (_groupBy == 'month') return _monthLabel(row['key']);
      final text = '${row['name'] ?? ''}';
      return text.isEmpty ? 'Unknown' : text;
    }

    return _section(
      theme,
      'Group by',
      Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final entry in _groupBys.entries)
                ChoiceChip(
                  label: Text(entry.value),
                  selected: _groupBy == entry.key,
                  onSelected: _loading
                      ? null
                      : (_) {
                          _groupBy = entry.key;
                          _showAllGroups = false;
                          _load();
                        },
                ),
            ],
          ),
          const SizedBox(height: 16),
          if (rows.isEmpty)
            Text(
              'No time off in this period.',
              style: theme.textTheme.bodyMedium,
            ),
          for (final row in shown)
            Padding(
              padding: const EdgeInsets.only(bottom: 14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          name(row),
                          overflow: TextOverflow.ellipsis,
                          style: theme.textTheme.bodyLarge,
                        ),
                      ),
                      const SizedBox(width: 8),
                      Text(
                        _count(row['approved_days'], 'day'),
                        style: theme.textTheme.titleSmall,
                      ),
                    ],
                  ),
                  const SizedBox(height: 6),
                  ClipRRect(
                    borderRadius: BorderRadius.circular(4),
                    child: LinearProgressIndicator(
                      value: most == 0
                          ? 0
                          : _double(row['approved_days']) / most,
                      minHeight: 6,
                    ),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    [
                      _count(row['requests'], 'request'),
                      if (_double(row['pending']) > 0)
                        '${_num(row['pending'])} pending',
                      if (_double(row['refused']) > 0)
                        '${_num(row['refused'])} refused',
                    ].join(' · '),
                    style: theme.textTheme.bodySmall,
                  ),
                ],
              ),
            ),
          if (rows.length > 8)
            TextButton(
              onPressed: () => setState(() => _showAllGroups = !_showAllGroups),
              child: Text(
                _showAllGroups ? 'Show less' : 'Show all ${rows.length}',
              ),
            ),
        ],
      ),
    );
  }

  Widget _byStatus(ThemeData theme) {
    final rows = _mapList(_data['by_state']);
    if (rows.every((r) => _double(r['count']) == 0)) {
      return const SizedBox.shrink();
    }
    KormiTone tone(String state) => switch (state) {
      'validate' => KormiTone.success,
      'refuse' => KormiTone.danger,
      _ => KormiTone.warning,
    };
    return _section(
      theme,
      'Requests by status',
      Column(
        children: [
          for (final row in rows)
            Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: Row(
                children: [
                  KormiStatusPill(
                    label: '${row['label']}',
                    tone: tone('${row['state']}'),
                  ),
                  const Spacer(),
                  Text(
                    '${_count(row['count'], 'request')} · ${_count(row['days'], 'day')}',
                    style: theme.textTheme.bodyMedium,
                  ),
                ],
              ),
            ),
        ],
      ),
    );
  }

  Widget _byMonth(ThemeData theme) {
    final months = _mapList(_data['by_month']);
    if (months.length < 2 ||
        months.every((m) => _double(m['approved_days']) == 0)) {
      return const SizedBox.shrink();
    }
    final values = [for (final m in months) _double(m['approved_days'])];
    final top = values.reduce(math.max);
    final color = theme.colorScheme.primary;
    return _section(
      theme,
      'Approved days per month',
      SizedBox(
        height: 180,
        child: BarChart(
          BarChartData(
            minY: 0,
            maxY: top * 1.25,
            barGroups: [
              for (var i = 0; i < values.length; i++)
                BarChartGroupData(
                  x: i,
                  barRods: [
                    BarChartRodData(
                      toY: values[i],
                      width: values.length > 6 ? 10 : 18,
                      color: color,
                      borderRadius: const BorderRadius.vertical(
                        top: Radius.circular(4),
                      ),
                    ),
                  ],
                ),
            ],
            gridData: FlGridData(show: false),
            borderData: FlBorderData(show: false),
            titlesData: FlTitlesData(
              topTitles: const AxisTitles(
                sideTitles: SideTitles(showTitles: false),
              ),
              rightTitles: const AxisTitles(
                sideTitles: SideTitles(showTitles: false),
              ),
              leftTitles: AxisTitles(
                sideTitles: SideTitles(
                  showTitles: true,
                  reservedSize: 32,
                  getTitlesWidget: (value, meta) =>
                      Text(_num(value), style: theme.textTheme.bodySmall),
                ),
              ),
              bottomTitles: AxisTitles(
                sideTitles: SideTitles(
                  showTitles: true,
                  reservedSize: 24,
                  getTitlesWidget: (value, meta) {
                    final i = value.toInt();
                    // Every other label when a year of bars shares the width.
                    if (i < 0 ||
                        i >= months.length ||
                        (months.length > 6 && i.isOdd)) {
                      return const SizedBox.shrink();
                    }
                    return SideTitleWidget(
                      meta: meta,
                      child: Text(
                        _monthLabel(months[i]['month']).split(' ').first,
                        style: theme.textTheme.bodySmall,
                      ),
                    );
                  },
                ),
              ),
            ),
            barTouchData: BarTouchData(
              touchTooltipData: BarTouchTooltipData(
                getTooltipItem: (group, groupIndex, rod, rodIndex) =>
                    BarTooltipItem(
                      '${_monthLabel(months[group.x]['month'])}\n${_count(rod.toY, 'day')}',
                      const TextStyle(color: Colors.white),
                    ),
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget _ranking(ThemeData theme) {
    final rows = _mapList(_data['ranking']);
    final total = _double(
      _map(_data['totals'])['employees_with_requests'],
    ).toInt();
    return _section(
      theme,
      'Employee ranking',
      Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text('Sort by', style: theme.textTheme.bodySmall),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final entry in _sorts.entries)
                ChoiceChip(
                  label: Text(entry.value),
                  selected: _sort == entry.key,
                  onSelected: _loading
                      ? null
                      : (_) {
                          _sort = entry.key;
                          _load();
                        },
                ),
            ],
          ),
          const SizedBox(height: 8),
          if (rows.isEmpty)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 12),
              child: Text(
                'No time off in this period.',
                style: theme.textTheme.bodyMedium,
              ),
            ),
          for (final (index, row) in rows.indexed)
            ListTile(
              contentPadding: EdgeInsets.zero,
              // The person's photo, with their rank as a small badge.
              leading: Badge(
                label: Text('${index + 1}'),
                alignment: AlignmentDirectional.bottomEnd,
                offset: const Offset(2, 2),
                child: KormiPersonAvatar(
                  name: '${row['name']}',
                  employeeId: (row['id'] as num?)?.toInt(),
                  size: 36,
                ),
              ),
              title: Text('${row['name']}'),
              subtitle: Text(
                [
                  if (row['department'] != null) '${row['department']}',
                  _count(row['requests'], 'request'),
                  if (_double(row['pending']) > 0)
                    '${_num(row['pending'])} pending',
                  if (_double(row['refused']) > 0)
                    '${_num(row['refused'])} refused',
                ].join(' · '),
              ),
              trailing: Text(
                _sort == 'approved_days'
                    ? _count(row['approved_days'], 'day')
                    : _num(row[_sort]),
                style: theme.textTheme.titleMedium,
              ),
            ),
          if (total > rows.length && _limit < 50)
            TextButton(
              onPressed: _loading
                  ? null
                  : () {
                      _limit = 50;
                      _load();
                    },
              child: Text('Show more (${rows.length} of $total)'),
            ),
        ],
      ),
    );
  }
}

/// Leave types, departments and employees to count. Returns the chosen ids,
/// or empty sets for "Clear all"; dismissing it changes nothing.
class _LeaveStatsFilterSheet extends StatefulWidget {
  const _LeaveStatsFilterSheet({
    required this.options,
    required this.types,
    required this.departments,
    required this.employees,
  });

  final Map<String, Object?> options;
  final Set<int> types;
  final Set<int> departments;
  final Set<int> employees;

  @override
  State<_LeaveStatsFilterSheet> createState() => _LeaveStatsFilterSheetState();
}

class _LeaveStatsFilterSheetState extends State<_LeaveStatsFilterSheet> {
  late final Set<int> _types = {...widget.types};
  late final Set<int> _departments = {...widget.departments};
  late final Set<int> _employees = {...widget.employees};
  String _search = '';

  Widget _chips(String key, Set<int> selected, {String query = ''}) {
    var rows = _mapList(widget.options[key]);
    if (rows.isEmpty) {
      return Text(
        'Nothing to choose from.',
        style: Theme.of(context).textTheme.bodySmall,
      );
    }
    if (query.isNotEmpty) {
      rows = rows
          .where(
            (r) =>
                selected.contains(r['id']) ||
                '${r['name']}'.toLowerCase().contains(query),
          )
          .toList();
    }
    // Chosen first, then at most 40 more: a big company has hundreds.
    rows.sort(
      (a, b) =>
          (selected.contains(b['id']) ? 1 : 0) -
          (selected.contains(a['id']) ? 1 : 0),
    );
    final shown = rows.take(math.max(40, selected.length)).toList();
    return Wrap(
      spacing: KormiSpace.xs,
      runSpacing: KormiSpace.xs,
      children: [
        for (final row in shown)
          KormiChoiceChip(
            label: '${row['name']}',
            selected: selected.contains(row['id']),
            onTap: () => setState(() {
              final id = (row['id'] as num).toInt();
              if (!selected.remove(id)) selected.add(id);
            }),
          ),
        if (rows.length > shown.length)
          Padding(
            padding: const EdgeInsets.only(top: KormiSpace.xxs),
            child: Text(
              '${rows.length - shown.length} more — search to narrow',
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    final employees = _mapList(widget.options['employees']);
    return KormiSheet(
      title: 'Filter statistics',
      subtitle:
          'Only time off matching every choice is counted. Leave a group '
          'empty to include all.',
      primaryLabel: 'Show results',
      onPrimary: () =>
          Navigator.pop(context, (_types, _departments, _employees)),
      secondaryLabel: 'Clear all',
      onSecondary: () => Navigator.pop(context, (<int>{}, <int>{}, <int>{})),
      children: [
        const KormiSheetLabel('Time off type'),
        _chips('leave_types', _types),
        const SizedBox(height: KormiSpace.lg),
        const KormiSheetLabel('Department'),
        _chips('departments', _departments),
        const SizedBox(height: KormiSpace.lg),
        const KormiSheetLabel('Employee'),
        if (employees.length > 12)
          Padding(
            padding: const EdgeInsets.only(bottom: KormiSpace.xs),
            child: TextField(
              decoration: const InputDecoration(
                hintText: 'Search employees',
                prefixIcon: Icon(Icons.search_rounded),
                isDense: true,
              ),
              onChanged: (value) =>
                  setState(() => _search = value.trim().toLowerCase()),
            ),
          ),
        _chips('employees', _employees, query: _search),
        const SizedBox(height: KormiSpace.xs),
      ],
    );
  }
}

/// Full-screen statistics, for the portal manager's Approvals page.
class LeaveStatsPage extends StatelessWidget {
  const LeaveStatsPage({super.key});

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Time-off statistics')),
    body: const LeaveStatsView(padding: EdgeInsets.fromLTRB(20, 12, 20, 40)),
  );
}
