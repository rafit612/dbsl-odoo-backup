import 'dart:math' as math;

import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';

import '../../core/api/kormi_api.dart';
import '../../core/design/kormi_widgets.dart';

/// Time-off statistics for HR and managers: totals, requests by status, leave
/// type and department, approved days per month and a sortable employee
/// ranking — Odoo's Time Off reporting, cut down for a phone.
///
/// The server decides whose time off is counted (the portal grant's scope, or
/// the internal user's Time Off rights), so this screen never filters people.
class LeaveStatsView extends StatefulWidget {
  const LeaveStatsView({
    super.key,
    this.padding = const EdgeInsets.fromLTRB(0, 4, 0, 100),
  });

  final EdgeInsets padding;

  @override
  State<LeaveStatsView> createState() => _LeaveStatsViewState();
}

enum _Period { thisMonth, lastThreeMonths, thisYear, lastYear }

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
  static const _monthNames = [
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

  _Period _period = _Period.thisYear;
  String _sort = 'approved_days';
  int _limit = 10;
  bool _loading = true;
  String? _error;
  Map<String, Object?> _data = const {};

  @override
  void initState() {
    super.initState();
    _load();
  }

  DateTimeRange _range() {
    final now = DateTime.now();
    return switch (_period) {
      _Period.thisMonth => DateTimeRange(
        start: DateTime(now.year, now.month),
        end: DateTime(now.year, now.month + 1, 0),
      ),
      _Period.lastThreeMonths => DateTimeRange(
        start: DateTime(now.year, now.month - 2),
        end: DateTime(now.year, now.month + 1, 0),
      ),
      _Period.thisYear => DateTimeRange(
        start: DateTime(now.year),
        end: DateTime(now.year, 12, 31),
      ),
      _Period.lastYear => DateTimeRange(
        start: DateTime(now.year - 1),
        end: DateTime(now.year - 1, 12, 31),
      ),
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
    );
    if (!mounted) return;
    setState(() {
      _loading = false;
      if (result.ok) {
        _data = result.data;
      } else {
        _data = const {};
        _error = result.message ?? 'Time-off statistics are unavailable.';
      }
    });
  }

  Map<String, dynamic> _map(Object? value) =>
      value is Map ? Map<String, dynamic>.from(value) : const {};

  List<Map<String, dynamic>> _list(Object? value) => value is List
      ? value.whereType<Map>().map((e) => Map<String, dynamic>.from(e)).toList()
      : const [];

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
                          _load();
                        },
                ),
            ],
          ),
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
            _byStatus(theme),
            _byMonth(theme),
            _breakdown(theme, 'By leave type', _list(_data['by_type'])),
            _breakdown(theme, 'By department', _list(_data['by_department'])),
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

  Widget _byStatus(ThemeData theme) {
    final rows = _list(_data['by_state']);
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
    final months = _list(_data['by_month']);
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
                    final month =
                        int.tryParse('${months[i]['month']}'.split('-').last) ??
                        1;
                    return SideTitleWidget(
                      axisSide: meta.axisSide,
                      child: Text(
                        _monthNames[(month - 1).clamp(0, 11)],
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
                      '${months[group.x]['month']}\n${_count(rod.toY, 'day')}',
                      const TextStyle(color: Colors.white),
                    ),
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget _breakdown(
    ThemeData theme,
    String title,
    List<Map<String, dynamic>> rows,
  ) {
    if (rows.isEmpty) return const SizedBox.shrink();
    final shown = rows.take(6).toList();
    final most = shown
        .map((r) => _double(r['approved_days']))
        .fold<double>(0, math.max);
    return _section(
      theme,
      title,
      Column(
        children: [
          for (final row in shown)
            Padding(
              padding: const EdgeInsets.only(bottom: 12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          '${row['name']}',
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                      const SizedBox(width: 8),
                      Text(
                        '${_count(row['approved_days'], 'day')} · ${_count(row['requests'], 'request')}',
                        style: theme.textTheme.bodySmall,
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
                ],
              ),
            ),
        ],
      ),
    );
  }

  Widget _ranking(ThemeData theme) {
    final rows = _list(_data['ranking']);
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
              leading: CircleAvatar(radius: 16, child: Text('${index + 1}')),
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

/// Full-screen statistics, for the portal manager's Approvals page.
class LeaveStatsPage extends StatelessWidget {
  const LeaveStatsPage({super.key});

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Time-off statistics')),
    body: const LeaveStatsView(padding: EdgeInsets.fromLTRB(20, 12, 20, 40)),
  );
}
