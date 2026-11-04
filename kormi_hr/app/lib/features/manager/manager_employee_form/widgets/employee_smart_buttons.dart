import 'dart:convert';

import 'package:file_picker/file_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../../../../core/api/kormi_api.dart';
import '../../../../core/const/pagination.dart';
import '../../../payroll/payroll_pages.dart' show PayslipTile, PayslipPage;
import '../../manager_attendance/query/attendance_browser.dart'
    show AttendanceBrowser;
import '../../manager_attendance/query/attendance_browser_view.dart';
import '../../manager_attendance/query/attendance_query.dart';

/// The row of counters Odoo shows on top of an employee form — attendance
/// hours, late check-ins, time off, payslips, contracts, timesheets and so
/// on — plus its Print menu, as far as this database has them.
///
/// The server decides which exist: a button appears only when its module is
/// installed and the signed-in user may read it, exactly as in Odoo.
class EmployeeSmartButtons extends StatefulWidget {
  const EmployeeSmartButtons({
    super.key,
    required this.employeeId,
    required this.employeeName,
  });

  final int employeeId;
  final String employeeName;

  @override
  State<EmployeeSmartButtons> createState() => _EmployeeSmartButtonsState();
}

class _EmployeeSmartButtonsState extends State<EmployeeSmartButtons> {
  List<Map<String, Object?>> _buttons = const [];
  List<Map<String, Object?>> _reports = const [];
  bool _loading = true;
  int? _printing;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final result = await KormiApi.employeeSummary(widget.employeeId);
    if (!mounted) return;
    List<Map<String, Object?>> list(Object? raw) => (raw as List? ?? const [])
        .whereType<Map>()
        .map((e) => Map<String, Object?>.from(e))
        .toList();
    setState(() {
      _loading = false;
      if (result.ok) {
        _buttons = list(result.data['buttons']);
        _reports = list(result.data['reports']);
      }
    });
  }

  static IconData _icon(Object? name) => switch (name) {
    'attendance' => Icons.schedule_rounded,
    'late' => Icons.alarm_rounded,
    'time_off' => Icons.beach_access_rounded,
    'payslips' => Icons.receipt_long_rounded,
    'contracts' => Icons.description_rounded,
    'timesheets' => Icons.timer_rounded,
    'expenses' => Icons.payments_rounded,
    'equipment' => Icons.devices_other_rounded,
    'appraisals' => Icons.star_outline_rounded,
    'skills' => Icons.psychology_rounded,
    'team' => Icons.groups_rounded,
    _ => Icons.info_outline_rounded,
  };

  void _open(Map<String, Object?> button) {
    final action = '${button['action'] ?? button['key']}';
    final title = '${button['label']} · ${widget.employeeName}';
    if (action == 'payslips') {
      Navigator.push(
        context,
        MaterialPageRoute(
          builder: (_) => _EmployeeRecordsPage(
            title: title,
            employeeId: widget.employeeId,
            kind: 'payslips',
          ),
        ),
      );
      return;
    }
    if (action != 'attendance' && action != 'late') {
      Navigator.push(
        context,
        MaterialPageRoute(
          builder: (_) => _EmployeeRecordsPage(
            title: title,
            employeeId: widget.employeeId,
            kind: action,
          ),
        ),
      );
      return;
    }
    final query = AttendanceQuery(
      period: AttendancePeriod.thisMonth,
      groups: [],
      filters: {if (action == 'late') 'late'},
      custom: [
        CustomCondition(
          field: 'employee_id',
          fieldLabel: 'Employee',
          operator: '=',
          value: widget.employeeId,
          valueLabel: widget.employeeName,
        ),
      ],
    );
    Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => _EmployeeAttendancePage(
          title: action == 'late'
              ? 'Late check-ins · ${widget.employeeName}'
              : 'Attendance · ${widget.employeeName}',
          query: query,
        ),
      ),
    );
  }

  Future<void> _print(Map<String, Object?> report) async {
    final id = (report['id'] as num?)?.toInt();
    if (id == null || _printing != null) return;
    setState(() => _printing = id);
    final result = await KormiApi.employeeReport(widget.employeeId, id);
    if (!mounted) return;
    setState(() => _printing = null);
    final messenger = ScaffoldMessenger.of(context);
    if (!result.ok) {
      messenger.showSnackBar(SnackBar(content: Text(result.displayMessage)));
      return;
    }
    final saved = await FilePicker.saveFile(
      dialogTitle: 'Save ${report['name']}',
      fileName: '${result.data['filename']}',
      bytes: base64Decode('${result.data['content']}'),
    );
    if (saved != null) {
      messenger.showSnackBar(
        SnackBar(content: Text('Saved ${result.data['filename']}')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    if (_loading) {
      return const Padding(
        padding: EdgeInsets.symmetric(vertical: 16),
        child: Center(child: CircularProgressIndicator()),
      );
    }
    if (_buttons.isEmpty && _reports.isEmpty) return const SizedBox.shrink();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (_buttons.isNotEmpty)
          GridView.count(
            crossAxisCount: 3,
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            mainAxisSpacing: 8,
            crossAxisSpacing: 8,
            childAspectRatio: 1.05,
            children: [
              for (final b in _buttons)
                Material(
                  color: theme.colorScheme.surface,
                  borderRadius: BorderRadius.circular(14),
                  child: InkWell(
                    borderRadius: BorderRadius.circular(14),
                    onTap: () => _open(b),
                    child: Container(
                      padding: const EdgeInsets.all(10),
                      decoration: BoxDecoration(
                        borderRadius: BorderRadius.circular(14),
                        border: Border.all(
                          color: theme.colorScheme.outlineVariant,
                        ),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Row(
                            children: [
                              Icon(
                                _icon(b['icon']),
                                size: 20,
                                color: theme.colorScheme.primary,
                              ),
                              const Spacer(),
                              Icon(
                                Icons.chevron_right_rounded,
                                size: 18,
                                color: theme.colorScheme.onSurfaceVariant,
                              ),
                            ],
                          ),
                          Text(
                            '${b['value']}',
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: theme.textTheme.titleMedium?.copyWith(
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                          Text(
                            '${b['label']}',
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: theme.textTheme.labelMedium,
                          ),
                          Text(
                            '${b['caption']}',
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: theme.textTheme.labelSmall?.copyWith(
                              color: theme.colorScheme.onSurfaceVariant,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
            ],
          ),
        if (_reports.isNotEmpty) ...[
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final r in _reports)
                OutlinedButton.icon(
                  onPressed: _printing == null ? () => _print(r) : null,
                  icon: _printing == (r['id'] as num?)?.toInt()
                      ? const SizedBox(
                          width: 16,
                          height: 16,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : const Icon(Icons.download_rounded, size: 18),
                  label: Text('${r['name']}'),
                ),
            ],
          ),
        ],
      ],
    );
  }
}

/// One employee's attendance, opened from their Attendance or Late button.
class _EmployeeAttendancePage extends StatefulWidget {
  const _EmployeeAttendancePage({required this.title, required this.query});
  final String title;
  final AttendanceQuery query;

  @override
  State<_EmployeeAttendancePage> createState() =>
      _EmployeeAttendancePageState();
}

class _EmployeeAttendancePageState extends State<_EmployeeAttendancePage> {
  late final _browser = AttendanceBrowser(initial: widget.query);

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _browser.start());
  }

  @override
  void dispose() {
    _browser.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(widget.title)),
    body: Padding(
      padding: const EdgeInsets.all(16),
      child: AttendanceBrowserView(browser: _browser),
    ),
  );
}

/// The records behind one smart button, twenty at a time. Payslips come from
/// the payroll routes (and open the payslip itself); everything else from
/// /employee/records, which shapes each kind into title, detail, status.
class _EmployeeRecordsPage extends StatefulWidget {
  const _EmployeeRecordsPage({
    required this.title,
    required this.employeeId,
    required this.kind,
  });

  final String title;
  final int employeeId;
  final String kind;

  @override
  State<_EmployeeRecordsPage> createState() => _EmployeeRecordsPageState();
}

class _EmployeeRecordsPageState extends State<_EmployeeRecordsPage> {
  final List<Map<String, dynamic>> _rows = [];
  bool _loading = true;
  bool _loadingMore = false;
  bool _hasMore = true;
  String? _error;

  bool get _payslips => widget.kind == 'payslips';

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<KormiResult> _fetch(int offset) => _payslips
      ? KormiApi.payrollPayslips(
          offset: offset,
          limit: KormiPaging.pageSize,
          employeeId: widget.employeeId,
        )
      : KormiApi.employeeRecords(
          widget.employeeId,
          widget.kind,
          offset: offset,
          limit: KormiPaging.pageSize,
        );

  List<Map<String, dynamic>> _rowsOf(KormiResult r) {
    final raw =
        r.data[_payslips ? 'payslips' : 'records'] ??
        r.data['records'] ??
        const [];
    return (raw as List)
        .whereType<Map>()
        .map((e) => Map<String, dynamic>.from(e))
        .toList();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    final result = await _fetch(0);
    if (!mounted) return;
    final rows = result.ok ? _rowsOf(result) : <Map<String, dynamic>>[];
    setState(() {
      _loading = false;
      _error = result.ok ? null : result.displayMessage;
      _rows
        ..clear()
        ..addAll(rows);
      _hasMore = rows.length >= KormiPaging.pageSize;
    });
  }

  Future<void> _more() async {
    if (_loadingMore || !_hasMore) return;
    setState(() => _loadingMore = true);
    final result = await _fetch(_rows.length);
    if (!mounted) return;
    final rows = result.ok ? _rowsOf(result) : <Map<String, dynamic>>[];
    setState(() {
      _rows.addAll(rows);
      _hasMore = result.ok && rows.length >= KormiPaging.pageSize;
      _loadingMore = false;
    });
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    Widget body;
    if (_loading) {
      body = const Center(child: CircularProgressIndicator());
    } else if (_error != null) {
      body = Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Text(_error!, textAlign: TextAlign.center),
        ),
      );
    } else if (_rows.isEmpty) {
      body = const Center(child: Text('Nothing here yet'));
    } else {
      body = ListView.separated(
        padding: const EdgeInsets.all(16),
        itemCount: _rows.length + (_hasMore ? 1 : 0),
        separatorBuilder: (_, __) => const SizedBox(height: 8),
        itemBuilder: (context, i) {
          if (_hasMore && KormiPaging.shouldLoadMore(i, _rows.length)) {
            Future.microtask(_more);
          }
          if (i >= _rows.length) {
            return const Padding(
              padding: EdgeInsets.all(12),
              child: Center(
                child: SizedBox(
                  width: 20,
                  height: 20,
                  child: CircularProgressIndicator(strokeWidth: 2),
                ),
              ),
            );
          }
          final row = _rows[i];
          if (_payslips) {
            return PayslipTile(
              row: row,
              onTap: () => Navigator.push(
                context,
                MaterialPageRoute(
                  builder: (_) => PayslipPage(
                    payslipId: (row['id'] as num).toInt(),
                    title: '${row['name'] ?? 'Payslip'}',
                  ),
                ),
              ),
            );
          }
          return Container(
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(
              color: theme.colorScheme.surface,
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: theme.colorScheme.outlineVariant),
            ),
            child: Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '${row['title']}',
                        style: theme.textTheme.bodyLarge?.copyWith(
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      if ('${row['subtitle']}'.isNotEmpty) ...[
                        const SizedBox(height: 2),
                        Text(
                          '${row['subtitle']}',
                          style: theme.textTheme.bodySmall,
                        ),
                      ],
                    ],
                  ),
                ),
                Column(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    if ('${row['trailing']}'.isNotEmpty)
                      Text(
                        '${row['trailing']}',
                        style: theme.textTheme.titleSmall,
                      ),
                    if ('${row['status']}'.isNotEmpty)
                      Container(
                        margin: const EdgeInsets.only(top: 4),
                        padding: const EdgeInsets.symmetric(
                          horizontal: 8,
                          vertical: 2,
                        ),
                        decoration: BoxDecoration(
                          color: theme.colorScheme.primary.withValues(
                            alpha: 0.10,
                          ),
                          borderRadius: BorderRadius.circular(10),
                        ),
                        child: Text(
                          '${row['status']}',
                          style: theme.textTheme.labelSmall?.copyWith(
                            color: theme.colorScheme.primary,
                          ),
                        ),
                      ),
                  ],
                ),
              ],
            ),
          );
        },
      );
    }
    return Scaffold(
      appBar: AppBar(title: Text(widget.title)),
      body: RefreshIndicator(onRefresh: _load, child: body),
    );
  }
}
