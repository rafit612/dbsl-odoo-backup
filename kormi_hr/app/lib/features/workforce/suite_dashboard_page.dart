import '../manager/manager_attendance_form/page/attendance_form_page.dart';
import '../manager/manager_attendance_form/bloc/attendance_form_bloc.dart';
import '../../core/utils/kormi_time.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:intl/intl.dart';
import 'package:fl_chart/fl_chart.dart';
import 'package:material_ui/material_ui.dart';
import 'package:kormi_hr/core/design/kormi_person_avatar.dart';

import '../../core/design/kormi_tokens.dart';
import '../../core/design/kormi_widgets.dart';
import '../../core/services/odoo_session_manager.dart';
import 'review_page.dart';
import 'suite_report_page.dart';

/// The attendance suite's own dashboard (KPIs, today's roster, month grid),
/// drawn natively. Data comes straight from the suite's endpoints — nothing is
/// recomputed here — and the suite itself limits a non-officer to their own
/// row. The HR workspace only offers this page to the suite's officers.
class SuiteDashboardPage extends StatefulWidget {
  const SuiteDashboardPage({super.key});

  @override
  State<SuiteDashboardPage> createState() => _SuiteDashboardPageState();
}

class _SuiteDashboardPageState extends State<SuiteDashboardPage> {
  static const _months = [
    'January',
    'February',
    'March',
    'April',
    'May',
    'June',
    'July',
    'August',
    'September',
    'October',
    'November',
    'December',
  ];

  final _now = DateTime.now();
  late int _month = _now.month;
  late int _year = _now.year;
  int? _department;
  int? _device;
  int? _workLocation;
  int? _employee;
  String _sort = '';

  Map<String, dynamic> _filters = {};
  Map<String, dynamic>? _data;
  String? _error;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _loadFilters();
    _load();
  }

  Future<void> _loadFilters() async {
    try {
      final raw = await OdooSessionManager.safeCallRPC(
        '/attendance/main/dashboard/filters',
        'call',
        {},
      );
      if (mounted && raw is Map) {
        setState(() => _filters = Map<String, dynamic>.from(raw));
      }
    } catch (_) {
      // Filters are a convenience; the dashboard still loads without them.
    }
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final raw = await OdooSessionManager.safeCallRPC(
        '/attendance/main/dashboard/data',
        'call',
        {
          'month': _month,
          'year': _year,
          'department_id': _department ?? false,
          'device_id': _device ?? false,
          'work_location_id': _workLocation ?? false,
          'employee_id': _employee ?? false,
        },
      );
      if (!mounted) return;
      setState(() {
        _data = raw is Map ? Map<String, dynamic>.from(raw) : null;
        _loading = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _error = 'Could not load the attendance dashboard.';
        _loading = false;
      });
    }
  }

  List<Map> _list(String key) => (_filters[key] as List? ?? []).cast<Map>();

  @override
  Widget build(BuildContext context) {
    final data = _data;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Attendance dashboard'),
        actions: [
          IconButton(
            tooltip: 'Download Excel',
            icon: const Icon(Icons.file_download_outlined),
            onPressed: () => Navigator.push(
              context,
              MaterialPageRoute(builder: (_) => const SuiteReportPage()),
            ),
          ),
          IconButton(
            tooltip: 'Refresh',
            icon: const Icon(Icons.refresh_rounded),
            onPressed: _loading ? null : _load,
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 32),
          children: [
            _filterBar(),
            if (_loading) const LinearProgressIndicator(minHeight: 2),
            if (_error != null)
              KormiEmpty(
                icon: Icons.insights_outlined,
                title: 'Dashboard unavailable',
                body: _error!,
              ),
            if (data != null) ...[
              if ('${data['today_holiday'] ?? ''}'.isNotEmpty)
                Padding(
                  padding: const EdgeInsets.only(top: 12),
                  child: Text(
                    'Today is a holiday: ${data['today_holiday']}',
                    style: Theme.of(context).textTheme.titleSmall,
                  ),
                ),
              _todayCards(data),
              _rosterCards(data),
              _todayChart(data),
              _monthChart(data),
              _grid(data),
            ],
          ],
        ),
      ),
    );
  }

  // ── Filters ───────────────────────────────────────────────────────────────

  Widget _filterBar() {
    Widget drop<T>({
      required String label,
      required T? value,
      required List<DropdownMenuItem<T?>> items,
      required ValueChanged<T?> onChanged,
    }) => SizedBox(
      width: 170,
      child: DropdownButtonFormField<T?>(
        initialValue: value,
        isExpanded: true,
        decoration: InputDecoration(labelText: label, isDense: true),
        items: items,
        onChanged: (v) {
          onChanged(v);
          _load();
        },
      ),
    );

    List<DropdownMenuItem<int?>> options(String key, String all) => [
      DropdownMenuItem(value: null, child: Text(all)),
      for (final row in _list(key))
        DropdownMenuItem(
          value: row['id'] as int?,
          child: Text('${row['name']}', overflow: TextOverflow.ellipsis),
        ),
    ];

    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Wrap(
        spacing: 12,
        runSpacing: 12,
        children: [
          drop<int>(
            label: 'Month',
            value: _month,
            items: [
              for (var m = 1; m <= 12; m++)
                DropdownMenuItem(value: m, child: Text(_months[m - 1])),
            ],
            onChanged: (v) => _month = v ?? _month,
          ),
          drop<int>(
            label: 'Year',
            value: _year,
            items: [
              for (var y = _now.year - 3; y <= _now.year + 1; y++)
                DropdownMenuItem(value: y, child: Text('$y')),
            ],
            onChanged: (v) => _year = v ?? _year,
          ),
          if (_list('departments').isNotEmpty)
            drop<int>(
              label: 'Department',
              value: _department,
              items: options('departments', 'All departments'),
              onChanged: (v) => _department = v,
            ),
          if (_list('devices').isNotEmpty)
            drop<int>(
              label: 'Device',
              value: _device,
              items: options('devices', 'All devices'),
              onChanged: (v) => _device = v,
            ),
          if (_list('work_locations').isNotEmpty)
            drop<int>(
              label: 'Work location',
              value: _workLocation,
              items: options('work_locations', 'All locations'),
              onChanged: (v) => _workLocation = v,
            ),
          if (_list('employees').isNotEmpty)
            drop<int>(
              label: 'Employee',
              value: _employee,
              items: options('employees', 'All employees'),
              onChanged: (v) => _employee = v,
            ),
        ],
      ),
    );
  }

  // ── KPI cards ─────────────────────────────────────────────────────────────

  Widget _todayCards(Map<String, dynamic> data) {
    final today = Map<String, dynamic>.from(data['today'] as Map? ?? {});
    final currency = '${today['currency_symbol'] ?? ''}';
    final fine = (today['total_fine'] as num? ?? 0).toStringAsFixed(2);
    return _CardGrid(
      title: 'Today',
      cards: [
        _Kpi(
          'Total employees',
          '${today['total'] ?? 0}',
          Icons.groups_outlined,
          KormiColors.inkStrong,
        ),
        _Kpi(
          'Present',
          '${today['present'] ?? 0}',
          Icons.check_circle_outline,
          KormiColors.success,
        ),
        _Kpi(
          'Absent',
          '${today['absent'] ?? 0}',
          Icons.cancel_outlined,
          KormiColors.danger,
        ),
        _Kpi(
          'On leave',
          '${today['on_leave'] ?? 0}',
          Icons.flight_takeoff_rounded,
          KormiColors.warning,
        ),
        _Kpi(
          'Late today',
          '${today['late'] ?? 0}',
          Icons.schedule_rounded,
          KormiColors.warning,
        ),
        if (today['late_enabled'] == true)
          _Kpi(
            'Total fine',
            '$currency$fine',
            Icons.payments_outlined,
            KormiColors.brand,
          ),
      ],
    );
  }

  Widget _rosterCards(Map<String, dynamic> data) {
    final roster = Map<String, dynamic>.from(data['roster'] as Map? ?? {});
    final review = Map<String, dynamic>.from(data['review'] as Map? ?? {});
    final cards = <_Kpi>[
      if (roster['enabled'] == true) ...[
        _Kpi(
          'Rostered today',
          '${roster['rostered'] ?? 0}',
          Icons.event_available_outlined,
          KormiColors.inkStrong,
        ),
        _Kpi(
          'On shift now',
          '${roster['on_shift'] ?? 0}',
          Icons.hourglass_bottom_rounded,
          KormiColors.success,
        ),
        _Kpi(
          'Present / rostered',
          '${roster['present'] ?? 0} / ${roster['rostered'] ?? 0}',
          Icons.how_to_reg_outlined,
          KormiColors.success,
        ),
        _Kpi(
          'Rostered, no punch',
          '${roster['missing'] ?? 0}',
          Icons.person_off_outlined,
          KormiColors.danger,
        ),
        _Kpi(
          'Off-schedule',
          '${roster['off_schedule'] ?? 0}',
          Icons.shuffle_rounded,
          KormiColors.warning,
        ),
        _Kpi(
          'Night shifts',
          '${roster['night'] ?? 0}',
          Icons.nightlight_outlined,
          KormiColors.inkStrong,
        ),
        _Kpi(
          'Flexible',
          '${roster['flexible'] ?? 0}',
          Icons.schedule_outlined,
          KormiColors.inkStrong,
        ),
      ],
      if (review['enabled'] == true)
        _Kpi(
          'Needs review',
          '${review['pending'] ?? 0}',
          Icons.fact_check_outlined,
          KormiColors.danger,
          onTap: () => Navigator.push(
            context,
            MaterialPageRoute(builder: (_) => const ReviewPage()),
          ),
        ),
    ];
    if (cards.isEmpty) return const SizedBox();
    // The roster section only exists when the suite's roster is on; with
    // just the review card left, call it what it is.
    return _CardGrid(
      title: roster['enabled'] == true ? "Today's roster" : 'Review',
      cards: cards,
    );
  }

  // ── Charts ────────────────────────────────────────────────────────────────

  Widget _todayChart(Map<String, dynamic> data) {
    final today = Map<String, dynamic>.from(data['today'] as Map? ?? {});
    final bars = [
      (
        'Present',
        (today['present'] as num? ?? 0).toDouble(),
        KormiColors.success,
      ),
      ('Absent', (today['absent'] as num? ?? 0).toDouble(), KormiColors.danger),
      (
        'Leave',
        (today['on_leave'] as num? ?? 0).toDouble(),
        KormiColors.warning,
      ),
      ('Late', (today['late'] as num? ?? 0).toDouble(), KormiColors.warning),
    ];
    return _ChartCard(
      title: 'Today at a glance',
      child: BarChart(
        BarChartData(
          gridData: const FlGridData(show: false),
          borderData: FlBorderData(show: false),
          titlesData: FlTitlesData(
            topTitles: const AxisTitles(
              sideTitles: SideTitles(showTitles: false),
            ),
            rightTitles: const AxisTitles(
              sideTitles: SideTitles(showTitles: false),
            ),
            leftTitles: const AxisTitles(
              sideTitles: SideTitles(showTitles: true, reservedSize: 28),
            ),
            bottomTitles: AxisTitles(
              sideTitles: SideTitles(
                showTitles: true,
                getTitlesWidget: (value, meta) => Padding(
                  padding: const EdgeInsets.only(top: 6),
                  child: Text(
                    bars[value.toInt()].$1,
                    style: const TextStyle(fontSize: 11),
                  ),
                ),
              ),
            ),
          ),
          barGroups: [
            for (var i = 0; i < bars.length; i++)
              BarChartGroupData(
                x: i,
                barRods: [
                  BarChartRodData(
                    toY: bars[i].$2,
                    color: bars[i].$3,
                    width: 26,
                    borderRadius: BorderRadius.circular(6),
                  ),
                ],
              ),
          ],
        ),
      ),
    );
  }

  Widget _monthChart(Map<String, dynamic> data) {
    final days = (data['days'] as List? ?? []).cast<num>();
    final rows = (data['calendar'] as List? ?? []).cast<Map>();
    if (days.isEmpty || rows.isEmpty) return const SizedBox();
    final present = List<double>.filled(days.length, 0);
    for (final row in rows) {
      final cells = (row['days'] as List? ?? []).cast<Map>();
      for (var i = 0; i < cells.length && i < days.length; i++) {
        final text = '${cells[i]['cell_text']}';
        if (text == 'P' || text == 'LT') present[i] += 1;
      }
    }
    return _ChartCard(
      title: 'Present per day — ${data['month_name'] ?? ''}',
      child: BarChart(
        BarChartData(
          gridData: const FlGridData(show: false),
          borderData: FlBorderData(show: false),
          titlesData: FlTitlesData(
            topTitles: const AxisTitles(
              sideTitles: SideTitles(showTitles: false),
            ),
            rightTitles: const AxisTitles(
              sideTitles: SideTitles(showTitles: false),
            ),
            leftTitles: const AxisTitles(
              sideTitles: SideTitles(showTitles: true, reservedSize: 28),
            ),
            bottomTitles: AxisTitles(
              sideTitles: SideTitles(
                showTitles: true,
                interval: 5,
                getTitlesWidget: (value, meta) {
                  final i = value.toInt();
                  if (i < 0 || i >= days.length || (days[i] % 5 != 1)) {
                    return const SizedBox();
                  }
                  return Text(
                    '${days[i]}',
                    style: const TextStyle(fontSize: 10),
                  );
                },
              ),
            ),
          ),
          barGroups: [
            for (var i = 0; i < days.length; i++)
              BarChartGroupData(
                x: i,
                barRods: [
                  BarChartRodData(
                    toY: present[i],
                    color: KormiColors.success,
                    width: 6,
                  ),
                ],
              ),
          ],
        ),
      ),
    );
  }

  // ── Month grid ────────────────────────────────────────────────────────────

  Widget _grid(Map<String, dynamic> data) {
    final days = (data['days'] as List? ?? []).cast<num>();
    var rows = (data['calendar'] as List? ?? []).cast<Map>().toList();
    if (rows.isEmpty) return const SizedBox();
    if (_sort.isNotEmpty) {
      int count(Map row) =>
          ((row['summary'] as Map?)?[_sort] as num? ?? 0).toInt();
      rows.sort((a, b) => count(b).compareTo(count(a)));
    }
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.only(top: 20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'Monthly attendance — ${data['month_name'] ?? ''}',
            style: theme.textTheme.titleMedium,
          ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final option in const [
                ('P', 'Top present'),
                ('A', 'Top absent'),
                ('LT', 'Top late'),
                ('L', 'Top leave'),
              ])
                ChoiceChip(
                  label: Text(option.$2),
                  selected: _sort == option.$1,
                  onSelected: (on) =>
                      setState(() => _sort = on ? option.$1 : ''),
                ),
            ],
          ),
          const SizedBox(height: 8),
          const _Legend(),
          const SizedBox(height: 8),
          // Names stay put and only the days slide sideways; tap a day for
          // that person's details and their attendance record.
          Card(
            margin: EdgeInsets.zero,
            clipBehavior: Clip.antiAlias,
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Column(
                  children: [
                    const _NameCell(text: 'Employee', header: true),
                    for (final row in rows)
                      _NameCell(
                        text: '${row['employee_name']}',
                        employeeId: _employeeId(row),
                      ),
                  ],
                ),
                Expanded(
                  child: SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            for (final day in days)
                              _HeaderCell(
                                day: day.toInt(),
                                month: _month,
                                year: _year,
                              ),
                          ],
                        ),
                        for (final row in rows)
                          Row(
                            children: [
                              for (final (i, cell)
                                  in (row['days'] as List? ?? [])
                                      .cast<Map>()
                                      .indexed)
                                _DayCell(
                                  cell: cell,
                                  onTap: () => _openDay(
                                    Map<String, dynamic>.from(row),
                                    cell,
                                    i < days.length ? days[i].toInt() : i + 1,
                                  ),
                                ),
                            ],
                          ),
                      ],
                    ),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  static const _statusLabel = {
    'o_cell_present': 'Present',
    'o_cell_present_late': 'Present · late',
    'o_cell_absent': 'Absent',
    'o_cell_leave': 'On leave',
    'o_cell_weekend': 'Weekend',
    'o_cell_holiday': 'Holiday',
  };

  Future<void> _openDay(Map<String, dynamic> row, Map cell, int day) async {
    final date = DateTime(_year, _month, day);
    String v(Object? x) => x == null || x == false || '$x'.isEmpty ? '—' : '$x';
    final facts = <(String, String)>[
      ('Status', _statusLabel['${cell['cell_class']}'] ?? v(cell['cell_text'])),
      // The grid sends local "HH:mm"; show it on the 12-hour clock.
      ('Check in', kormiClockText(v(cell['check_in']))),
      ('Check out', kormiClockText(v(cell['check_out']))),
      if (cell['worked_hours'] is num && (cell['worked_hours'] as num) > 0)
        ('Worked', '${(cell['worked_hours'] as num).toStringAsFixed(2)} h'),
      if ((cell['late_minutes'] as num? ?? 0) > 0)
        ('Late', '${cell['late_minutes']} min'),
      if (cell['leave_type'] is String && '${cell['leave_type']}'.isNotEmpty)
        ('Leave', '${cell['leave_type']}'),
    ];
    await showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (sheet) {
        final theme = Theme.of(sheet);
        return SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                KormiPersonLabel(
                  name: '${row['employee_name']}',
                  employeeId: _employeeId(row),
                  size: 40,
                  style: theme.textTheme.titleLarge,
                ),
                Text(
                  DateFormat('EEEE d MMMM y').format(date),
                  style: theme.textTheme.bodySmall,
                ),
                const SizedBox(height: 12),
                for (final f in facts)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 6),
                    child: Row(
                      children: [
                        SizedBox(
                          width: 110,
                          child: Text(f.$1, style: theme.textTheme.bodySmall),
                        ),
                        Expanded(
                          child: Text(f.$2, style: theme.textTheme.bodyMedium),
                        ),
                      ],
                    ),
                  ),
                const SizedBox(height: 12),
                FilledButton.icon(
                  icon: const Icon(Icons.open_in_new_rounded),
                  label: const Text('Open attendance'),
                  onPressed: () {
                    Navigator.pop(sheet);
                    _openAttendance(row, date);
                  },
                ),
              ],
            ),
          ),
        );
      },
    );
  }

  Future<void> _openAttendance(Map<String, dynamic> row, DateTime date) async {
    final raw = row['employee_id'];
    final employeeId = raw is List ? raw.first : raw;
    String utc(DateTime d) {
      final u = d.toUtc();
      String two(int x) => x.toString().padLeft(2, '0');
      return '${u.year}-${two(u.month)}-${two(u.day)} ${two(u.hour)}:${two(u.minute)}:${two(u.second)}';
    }

    var records = const <Map>[];
    try {
      final result = await OdooSessionManager.callKwWithCompany({
        'model': 'hr.attendance',
        'method': 'search_read',
        'args': [],
        'kwargs': {
          'domain': [
            ['employee_id', '=', employeeId],
            ['check_in', '>=', utc(date)],
            ['check_in', '<', utc(date.add(const Duration(days: 1)))],
          ],
          'fields': ['check_in', 'check_out'],
          'order': 'check_in asc',
        },
      });
      if (result is List) records = result.whereType<Map>().toList();
    } catch (_) {}
    if (!mounted) return;
    if (records.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('No attendance recorded on this day.')),
      );
      return;
    }
    final pick = records.length == 1
        ? records.first['id'] as int
        : await showModalBottomSheet<int>(
            context: context,
            showDragHandle: true,
            builder: (sheet) => SafeArea(
              child: ListView(
                shrinkWrap: true,
                children: [
                  for (final r in records)
                    ListTile(
                      leading: const Icon(Icons.schedule_rounded),
                      title: Text(
                        'In ${_hm(r['check_in'])} · Out ${_hm(r['check_out'])}',
                      ),
                      onTap: () => Navigator.pop(sheet, r['id'] as int),
                    ),
                ],
              ),
            ),
          );
    if (pick == null || !mounted) return;
    await Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => BlocProvider(
          create: (_) => AttendanceFormBloc(),
          child: AttendanceFormPage(attendanceId: pick, workingHours: ''),
        ),
      ),
    );
  }

  String _hm(Object? server) {
    if (server is! String || server.isEmpty) return '—';
    final t = DateTime.tryParse('${server.replaceFirst(' ', 'T')}Z')?.toLocal();
    return t == null ? '—' : kormiTime(t);
  }
}

// ── Small pieces ────────────────────────────────────────────────────────────

class _Kpi {
  const _Kpi(this.label, this.value, this.icon, this.color, {this.onTap});
  final String label;
  final String value;
  final IconData icon;
  final Color color;
  final VoidCallback? onTap;
}

class _CardGrid extends StatelessWidget {
  const _CardGrid({required this.title, required this.cards});
  final String title;
  final List<_Kpi> cards;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.only(top: 16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title, style: theme.textTheme.titleMedium),
          const SizedBox(height: 8),
          LayoutBuilder(
            builder: (context, constraints) {
              final columns = constraints.maxWidth >= 700 ? 4 : 2;
              final width =
                  (constraints.maxWidth - (columns - 1) * 10) / columns;
              return Wrap(
                spacing: 10,
                runSpacing: 10,
                children: [
                  for (final kpi in cards)
                    SizedBox(
                      width: width,
                      child: KormiCard(
                        onTap: kpi.onTap,
                        child: Row(
                          children: [
                            Container(
                              width: 40,
                              height: 40,
                              decoration: BoxDecoration(
                                color: kpi.color.withValues(alpha: 0.10),
                                shape: BoxShape.circle,
                              ),
                              child: Icon(kpi.icon, color: kpi.color, size: 22),
                            ),
                            const SizedBox(width: 10),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    kpi.label,
                                    style: theme.textTheme.bodySmall,
                                    maxLines: 2,
                                  ),
                                  Text(
                                    kpi.value,
                                    style: theme.textTheme.titleLarge?.copyWith(
                                      color: kpi.color,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                ],
              );
            },
          ),
        ],
      ),
    );
  }
}

class _ChartCard extends StatelessWidget {
  const _ChartCard({required this.title, required this.child});
  final String title;
  final Widget child;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(top: 16),
    child: KormiCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title, style: Theme.of(context).textTheme.titleSmall),
          const SizedBox(height: 12),
          SizedBox(height: 180, child: child),
        ],
      ),
    ),
  );
}

Map<String, (Color, Color)> get _cellColors => {
  'o_cell_present': (KormiColors.successSoft, KormiColors.success),
  'o_cell_present_late': (KormiColors.warningSoft, KormiColors.warning),
  'o_cell_absent': (KormiColors.dangerSoft, KormiColors.danger),
  'o_cell_leave': (KormiColors.warningSoft, KormiColors.warning),
  'o_cell_weekend': (KormiColors.surfaceSunk, KormiColors.inkFaint),
  'o_cell_holiday': (KormiColors.infoSoft, Color(0xFF1A56DB)),
};

class _Legend extends StatelessWidget {
  const _Legend();

  @override
  Widget build(BuildContext context) => Wrap(
    spacing: 12,
    runSpacing: 6,
    children: [
      for (final item in const [
        ('P', 'Present', 'o_cell_present'),
        ('A', 'Absent', 'o_cell_absent'),
        ('L', 'Leave', 'o_cell_leave'),
        ('W', 'Weekend', 'o_cell_weekend'),
        ('H', 'Holiday', 'o_cell_holiday'),
        ('LT', 'Late', 'o_cell_present_late'),
      ])
        Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
              decoration: BoxDecoration(
                color: _cellColors[item.$3]!.$1,
                borderRadius: BorderRadius.circular(4),
              ),
              child: Text(
                item.$1,
                style: TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.w700,
                  color: _cellColors[item.$3]!.$2,
                ),
              ),
            ),
            const SizedBox(width: 4),
            Text(item.$2, style: Theme.of(context).textTheme.bodySmall),
          ],
        ),
    ],
  );
}

int? _employeeId(Map row) {
  final raw = row['employee_id'];
  final id = raw is List && raw.isNotEmpty ? raw.first : raw;
  return id is num ? id.toInt() : null;
}

class _NameCell extends StatelessWidget {
  const _NameCell({required this.text, this.header = false, this.employeeId});
  final String text;
  final bool header;
  final int? employeeId;

  @override
  Widget build(BuildContext context) => Container(
    width: 150,
    height: 40,
    padding: const EdgeInsets.symmetric(horizontal: 10),
    alignment: Alignment.centerLeft,
    decoration: BoxDecoration(
      border: Border(bottom: BorderSide(color: Theme.of(context).dividerColor)),
    ),
    child: header
        ? Text(
            text,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: Theme.of(
              context,
            ).textTheme.labelMedium?.copyWith(fontWeight: FontWeight.w700),
          )
        : KormiPersonLabel(
            name: text,
            employeeId: employeeId,
            size: 22,
            style: Theme.of(context).textTheme.bodySmall,
          ),
  );
}

class _HeaderCell extends StatelessWidget {
  const _HeaderCell({
    required this.day,
    required this.month,
    required this.year,
  });
  final int day;
  final int month;
  final int year;

  @override
  Widget build(BuildContext context) {
    const names = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
    final weekday = names[DateTime(year, month, day).weekday - 1];
    return Container(
      width: 40,
      height: 40,
      alignment: Alignment.center,
      decoration: BoxDecoration(
        border: Border(
          bottom: BorderSide(color: Theme.of(context).dividerColor),
        ),
      ),
      child: Text(
        '$weekday\n$day',
        textAlign: TextAlign.center,
        style: const TextStyle(fontSize: 10, height: 1.2),
      ),
    );
  }
}

class _DayCell extends StatelessWidget {
  const _DayCell({required this.cell, this.onTap});
  final Map cell;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final colors = _cellColors['${cell['cell_class']}'];
    final text = '${cell['cell_text'] ?? ''}';
    final tip = [
      if ('${cell['check_in'] ?? ''}'.isNotEmpty) 'In ${cell['check_in']}',
      if ('${cell['check_out'] ?? ''}'.isNotEmpty) 'Out ${cell['check_out']}',
      if ((cell['late_minutes'] as num? ?? 0) > 0)
        'Late ${cell['late_minutes']} min',
      if ('${cell['leave_type'] ?? ''}'.isNotEmpty) '${cell['leave_type']}',
    ].join(' · ');
    final box = Container(
      width: 40,
      height: 40,
      alignment: Alignment.center,
      decoration: BoxDecoration(
        color: colors?.$1,
        border: Border(
          bottom: BorderSide(color: Theme.of(context).dividerColor),
        ),
      ),
      child: Text(
        text,
        style: TextStyle(
          fontSize: 11,
          fontWeight: FontWeight.w700,
          color: colors?.$2,
        ),
      ),
    );
    final tappable = InkWell(onTap: onTap, child: box);
    return tip.isEmpty ? tappable : Tooltip(message: tip, child: tappable);
  }
}
