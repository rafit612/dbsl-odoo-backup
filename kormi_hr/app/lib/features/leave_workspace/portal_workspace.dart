import 'package:material_ui/material_ui.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:intl/intl.dart';
import '../../core/api/kormi_api.dart';
import '../../core/api/kormi_plane.dart';
import '../../core/design/kormi_brand.dart';
import '../../core/design/kormi_widgets.dart';
import '../workforce/workspace_shortcuts.dart';
import '../manager/manager_attendance_form/bloc/attendance_form_bloc.dart';
import '../manager/manager_attendance_form/page/attendance_form_page.dart';

class PortalAttendancePage extends StatefulWidget {
  const PortalAttendancePage({super.key, this.manager = false});
  final bool manager;
  @override
  State<PortalAttendancePage> createState() => _PortalAttendancePageState();
}

class _PortalAttendancePageState extends State<PortalAttendancePage> {
  DateTimeRange? _range;
  late Future<KormiResult> _result;
  int _offset = 0;
  @override
  void initState() {
    super.initState();
    _result = _fetch();
  }

  Future<KormiResult> _fetch() => KormiApi.attendanceList(
    employeeId: widget.manager ? null : KormiAccess.employeeId,
    dateFrom: _range == null
        ? null
        : DateFormat('yyyy-MM-dd').format(_range!.start),
    dateTo: _range == null
        ? null
        : DateFormat('yyyy-MM-dd').format(_range!.end),
    offset: _offset,
    limit: 40,
  );
  Future<void> _reload() async {
    setState(() => _result = _fetch());
    await _result;
  }

  @override
  Widget build(BuildContext context) {
    if (!KormiAccess.canViewAttendance)
      return const KormiEmpty(
        icon: Icons.lock_outline_rounded,
        title: 'Attendance access needed',
        body: 'Your HR team can enable attendance history for your account.',
      );
    return Column(
      children: [
        // Same shortcut strip internal managers get: the server's catalog
        // already limits it to what this grant may open.
        const Padding(
          padding: EdgeInsets.fromLTRB(20, 12, 20, 0),
          child: WorkspaceShortcuts(group: ShortcutGroup.attendance),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(20, 12, 20, 16),
          child: Row(
            children: [
              Expanded(
                child: OutlinedButton.icon(
                  icon: const Icon(Icons.date_range_rounded),
                  label: Text(
                    _range == null
                        ? 'All dates'
                        : '${DateFormat('d MMM').format(_range!.start)} – ${DateFormat('d MMM').format(_range!.end)}',
                  ),
                  onPressed: () async {
                    final dates = await showDateRangePicker(
                      context: context,
                      firstDate: DateTime(2000),
                      lastDate: DateTime.now().add(const Duration(days: 366)),
                      initialDateRange: _range,
                    );
                    if (dates != null && mounted) {
                      _range = dates;
                      _offset = 0;
                      _reload();
                    }
                  },
                ),
              ),
              if (_range != null)
                IconButton(
                  tooltip: 'Clear dates',
                  onPressed: () {
                    _range = null;
                    _offset = 0;
                    _reload();
                  },
                  icon: const Icon(Icons.close_rounded),
                ),
            ],
          ),
        ),
        Expanded(
          child: FutureBuilder<KormiResult>(
            future: _result,
            builder: (context, snapshot) {
              if (snapshot.connectionState != ConnectionState.done)
                return const Center(child: CircularProgressIndicator());
              final result = snapshot.data!;
              if (!result.ok)
                return KormiEmpty(
                  icon: Icons.cloud_off_rounded,
                  title: 'Could not load attendance',
                  body: result.displayMessage,
                  action: OutlinedButton(
                    onPressed: _reload,
                    child: const Text('Retry'),
                  ),
                );
              final rows = result.records;
              final count =
                  (result.data['total'] as num?)?.toInt() ?? rows.length;
              return RefreshIndicator(
                onRefresh: _reload,
                child: ListView(
                  padding: const EdgeInsets.fromLTRB(20, 0, 20, 24),
                  physics: const AlwaysScrollableScrollPhysics(),
                  children: [
                    if (rows.isEmpty)
                      const KormiEmpty(
                        icon: Icons.schedule_rounded,
                        title: 'No attendance yet',
                        body:
                            'Attendance records will appear here after check-in.',
                      ),
                    ...rows.map(
                      (row) => Padding(
                        padding: const EdgeInsets.only(bottom: 12),
                        child: KormiCard(
                          onTap: () async {
                            await Navigator.push(
                              context,
                              MaterialPageRoute(
                                builder: (_) => BlocProvider(
                                  create: (_) => AttendanceFormBloc(),
                                  child: AttendanceFormPage(
                                    attendanceId: row['id'] as int,
                                    workingHours: _hours(row['worked_hours']),
                                  ),
                                ),
                              ),
                            );
                            if (mounted) await _reload();
                          },
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                children: [
                                  Expanded(
                                    child: Text(
                                      widget.manager
                                          ? '${row['employee_name']}'
                                          : _date(row['check_in']),
                                      style: Theme.of(
                                        context,
                                      ).textTheme.titleMedium,
                                    ),
                                  ),
                                  const Icon(Icons.chevron_right_rounded),
                                ],
                              ),
                              if (widget.manager)
                                Text(
                                  _date(row['check_in']),
                                  style: Theme.of(context).textTheme.bodySmall,
                                ),
                              const SizedBox(height: 16),
                              Wrap(
                                spacing: 24,
                                runSpacing: 12,
                                children: [
                                  _metric(
                                    context,
                                    'CHECK IN',
                                    _time(row['check_in']),
                                  ),
                                  _metric(
                                    context,
                                    'CHECK OUT',
                                    row['check_out'] == null ||
                                            row['check_out'] == false
                                        ? 'Working'
                                        : _time(row['check_out']),
                                  ),
                                  _metric(
                                    context,
                                    'HOURS',
                                    _hours(row['worked_hours']),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 12),
                              Text(
                                _source(row['source']),
                                style: Theme.of(context).textTheme.bodySmall,
                              ),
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
                                  _reload();
                                }
                              : null,
                          icon: const Icon(Icons.chevron_left_rounded),
                        ),
                        Text(
                          rows.isEmpty
                              ? '0 records'
                              : '${_offset + 1}–${_offset + rows.length} of $count',
                        ),
                        IconButton(
                          tooltip: 'Next page',
                          onPressed: _offset + rows.length < count
                              ? () {
                                  _offset += 40;
                                  _reload();
                                }
                              : null,
                          icon: const Icon(Icons.chevron_right_rounded),
                        ),
                      ],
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

  DateTime? _parsed(Object? value) => value is String
      ? DateTime.tryParse('${value.replaceFirst(' ', 'T')}Z')?.toLocal()
      : null;
  String _date(Object? value) {
    final d = _parsed(value);
    return d == null ? 'Attendance' : DateFormat('EEE, d MMM yyyy').format(d);
  }

  /// Worked hours as people say them: "7h 30m", not "7.5" or "0.0".
  String _hours(Object? value) {
    final minutes = ((value as num?)?.toDouble() ?? 0) * 60;
    final h = minutes ~/ 60, m = (minutes % 60).round();
    if (h == 0) return '${m}m';
    return m == 0 ? '${h}h' : '${h}h ${m}m';
  }

  /// Server source codes are identifiers, not copy.
  String _source(Object? value) => switch (value) {
    'mobile' => 'Recorded in the app',
    'portal_edit' => 'Corrected in the app',
    _ => 'Recorded in Odoo',
  };

  String _time(Object? value) {
    final d = _parsed(value);
    return d == null ? '—' : DateFormat('h:mm a').format(d);
  }

  Widget _metric(BuildContext context, String label, String value) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Text(
        label,
        style: Theme.of(
          context,
        ).textTheme.bodySmall?.copyWith(fontSize: 10, letterSpacing: 1),
      ),
      const SizedBox(height: 5),
      Text(value, style: Theme.of(context).textTheme.titleMedium),
    ],
  );
}

class PortalTeamPage extends StatefulWidget {
  const PortalTeamPage({super.key, this.overview = false});
  final bool overview;
  @override
  State<PortalTeamPage> createState() => _PortalTeamPageState();
}

class _PortalTeamPageState extends State<PortalTeamPage> {
  late Future<KormiResult> _result;
  String _search = '';
  @override
  void initState() {
    super.initState();
    _result = KormiApi.team();
  }

  Future<void> _reload() async {
    setState(() => _result = KormiApi.team());
    await _result;
  }

  @override
  Widget build(BuildContext context) {
    if (!KormiAccess.canViewTeam)
      return const KormiEmpty(
        icon: Icons.people_outline_rounded,
        title: 'Team access needed',
        body: 'Your HR team can enable the team directory for your account.',
      );
    return FutureBuilder<KormiResult>(
      future: _result,
      builder: (context, snapshot) {
        if (!snapshot.hasData)
          return const Center(child: CircularProgressIndicator());
        final result = snapshot.data!;
        if (!result.ok)
          return KormiEmpty(
            icon: Icons.cloud_off_rounded,
            title: 'Could not load your team',
            body: result.displayMessage,
            action: OutlinedButton(
              onPressed: _reload,
              child: const Text('Retry'),
            ),
          );
        final all = (result.data['employees'] as List? ?? [])
            .whereType<Map>()
            .toList();
        final rows = all
            .where(
              (r) => '${r['name']} ${r['department'] ?? ''}'
                  .toLowerCase()
                  .contains(_search.toLowerCase()),
            )
            .toList();
        return RefreshIndicator(
          onRefresh: _reload,
          child: ListView(
            padding: const EdgeInsets.all(20),
            physics: const AlwaysScrollableScrollPhysics(),
            children: [
              if (widget.overview) ...[
                const KormiGreeting(
                  title: 'A good day, together.',
                  subtitle: 'A live view of the people in your team.',
                  label: 'TEAM WORKSPACE',
                ),
                const SizedBox(height: 20),
                Wrap(
                  spacing: 12,
                  runSpacing: 12,
                  children: [
                    Chip(
                      label: Text(
                        '${all.length} team ${all.length == 1 ? 'member' : 'members'}',
                      ),
                    ),
                    Chip(
                      label: Text(
                        '${all.where((r) => r['checked_in'] == true).length} checked in',
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 16),
              ],
              TextField(
                decoration: const InputDecoration(
                  hintText: 'Search people or departments',
                  prefixIcon: Icon(Icons.search_rounded),
                ),
                onChanged: (value) => setState(() => _search = value),
              ),
              const SizedBox(height: 20),
              if (rows.isEmpty)
                const KormiEmpty(
                  icon: Icons.search_off_rounded,
                  title: 'No people found',
                  body: 'Try a different name or department.',
                ),
              ...rows.map(
                (row) => Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: KormiCard(
                    child: Row(
                      children: [
                        KormiAvatar(name: '${row['name']}'),
                        const SizedBox(width: 14),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                '${row['name']}',
                                style: Theme.of(context).textTheme.titleMedium,
                              ),
                              if (row['job_title'] != null)
                                Text(
                                  '${row['job_title']}',
                                  style: Theme.of(context).textTheme.bodySmall,
                                ),
                              if (row['department'] != null)
                                Text(
                                  '${row['department']}',
                                  style: Theme.of(context).textTheme.bodySmall,
                                ),
                              const SizedBox(height: 8),
                              KormiStatusPill(
                                label: row['checked_in'] == true
                                    ? 'Checked in'
                                    : 'Checked out',
                                tone: row['checked_in'] == true
                                    ? KormiTone.success
                                    : KormiTone.neutral,
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ],
          ),
        );
      },
    );
  }
}
