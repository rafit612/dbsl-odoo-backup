import '../../core/design/kormi_tokens.dart';
import '../../core/design/kormi_ui.dart';
import 'device_manager_page.dart';
import '../recruitment/recruitment_pages.dart';
import 'suite_dashboard_page.dart';
import 'review_page.dart';
import 'attendance_map_page.dart';
import '../../core/api/kormi_plane.dart';
import '../../core/utils/kormi_time.dart';
import 'dart:async';
import '../../core/services/connectivity_service.dart';
import 'suite_report_page.dart';
import 'package:material_ui/material_ui.dart';

import '../payroll/payroll_pages.dart';
import '../timesheets/timesheets_page.dart';
import '../../core/api/kormi_api.dart';
import '../../core/design/kormi_widgets.dart';
import 'odoo_workspace_page.dart';
import 'live_workdays.dart';

class WorkspacesPage extends StatefulWidget {
  const WorkspacesPage({super.key});
  @override
  State<WorkspacesPage> createState() => _WorkspacesPageState();
}

class _WorkspacesPageState extends State<WorkspacesPage> {
  late Future<KormiResult> _catalog;
  StreamSubscription<void>? _reconnect;
  @override
  void initState() {
    super.initState();
    _catalog = KormiApi.workspaceCatalog();
    _reconnect = ConnectivityService.instance.onReconnected.listen((_) {
      if (mounted) setState(() => _catalog = KormiApi.workspaceCatalog());
    });
  }

  @override
  void dispose() {
    _reconnect?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text('HR workspace'),
      actions: [
        IconButton(
          icon: const Icon(Icons.refresh),
          onPressed: () =>
              setState(() => _catalog = KormiApi.workspaceCatalog()),
        ),
      ],
    ),
    body: FutureBuilder<KormiResult>(
      future: _catalog,
      builder: (context, snapshot) {
        if (!snapshot.hasData) {
          return const Center(child: CircularProgressIndicator());
        }
        final result = snapshot.data!;
        if (!result.ok) {
          return Center(
            child: Padding(
              padding: const EdgeInsets.all(24),
              child: Text(result.message ?? 'Unable to load your workspace.'),
            ),
          );
        }
        final entries = (result.data['entries'] as List? ?? [])
            .whereType<Map>()
            .map((e) => Map<String, dynamic>.from(e))
            .toList();
        // Only what this person may use is ever listed (the server builds
        // the catalog from their Odoo rights or grant); modules that are
        // not installed simply do not appear — About explains them.
        final sections = <String, List<Map<String, dynamic>>>{};
        for (final item in entries) {
          sections.putIfAbsent(_meta(item).section, () => []).add(item);
        }
        final teamBoard = KormiAccess.canViewTeamAttendance;
        final toolCount = entries.length + (teamBoard ? 2 : 1);
        return ListView(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
          children: [
            KormiHeroPanel(
              label: 'HR workspace',
              title: 'Every HR tool you can use',
              subtitle:
                  'Built from your own Odoo rights — nothing you cannot open.',
              stats: [
                KormiHeroStat(value: '$toolCount', label: 'Tools'),
                KormiHeroStat(value: '${sections.length + 1}', label: 'Areas'),
              ],
            ),
            _WorkspaceSection(
              title: 'Today',
              tiles: [
                if (teamBoard)
                  _WorkspaceTile(
                    tone: KormiColors.success,
                    icon: Icons.timer_outlined,
                    title: 'Working today',
                    subtitle: 'Live timers, present, absent and late',
                    onTap: () => Navigator.push(
                      context,
                      MaterialPageRoute(
                        builder: (_) => const LiveWorkdaysPage(),
                      ),
                    ),
                  ),
                // Everyone sees their own check-in locations; the team view
                // appears inside the map for people with team rights.
                _WorkspaceTile(
                  tone: KormiColors.success,
                  icon: Icons.map_outlined,
                  title: 'Attendance map',
                  subtitle: teamBoard
                      ? 'Check-in locations for you and your team'
                      : 'Where you checked in and out',
                  onTap: () => Navigator.push(
                    context,
                    MaterialPageRoute(
                      builder: (_) => const AttendanceMapPage(),
                    ),
                  ),
                ),
              ],
            ),
            for (final name in _sectionOrder)
              if (sections[name] != null)
                _WorkspaceSection(
                  title: name,
                  tiles: [
                    for (final item in sections[name]!)
                      _WorkspaceTile(
                        tone: _toneFor(name),
                        icon: _meta(item).icon,
                        title: '${item['label']}',
                        subtitle: _meta(item).description,
                        readOnly: item['internal'] != true,
                        onTap: () => Navigator.push(
                          context,
                          MaterialPageRoute(
                            builder: (_) => workspaceDestination(item),
                          ),
                        ),
                      ),
                  ],
                ),
          ],
        );
      },
    ),
  );
}

class WorkspaceRecordsPage extends StatefulWidget {
  const WorkspaceRecordsPage({super.key, required this.entry});
  final Map<String, dynamic> entry;
  @override
  State<WorkspaceRecordsPage> createState() => _WorkspaceRecordsPageState();
}

class _WorkspaceRecordsPageState extends State<WorkspaceRecordsPage> {
  List<dynamic> _rows = [];
  Map<String, dynamic> _fields = {};
  bool _loading = false;
  String? _error;
  int _total = 0;
  StreamSubscription<void>? _reconnect;
  @override
  void initState() {
    super.initState();
    _load();
    _reconnect = ConnectivityService.instance.onReconnected.listen(
      (_) => _load(),
    );
  }

  @override
  void dispose() {
    _reconnect?.cancel();
    super.dispose();
  }

  Future<void> _load({bool more = false}) async {
    if (_loading) return;
    setState(() => _loading = true);
    final response = await KormiApi.workspaceRecords(
      widget.entry['key'],
      offset: more ? _rows.length : 0,
    );
    if (!mounted) return;
    setState(() {
      _loading = false;
      _error = response.ok
          ? null
          : response.message ?? 'Unable to load records.';
      if (response.error == 'access_denied' || response.error == 'no_grant') {
        _rows = [];
        _total = 0;
      }
      if (response.ok) {
        _rows = more
            ? [..._rows, ...response.data['records'] as List]
            : response.data['records'] as List;
        _fields = Map<String, dynamic>.from(response.data['fields'] as Map);
        _total = (response.data['total'] as num).toInt();
      }
    });
  }

  String _label(String key) => key.replaceAll('_', ' ');

  /// A row's heading.
  ///
  /// A model with no name field — the device punch logs, for one — has
  /// Odoo hand back "zk.machine.attendance,12052" as its display_name, which
  /// tells the reader nothing. Where that happens, say who punched and when
  /// instead.
  static final RegExp _refName = RegExp(r'^[a-z_]+(\.[a-z_]+)+,\d+$');

  String _title(Map<String, dynamic> row) {
    final shown = row['display_name'] ?? row['name'];
    if (shown is String && shown.isNotEmpty && !_refName.hasMatch(shown)) {
      return _value(shown);
    }
    final who = _value(row['employee_id']);
    final when = row['punching_time'] ?? row['date_from'] ?? row['create_date'];
    if (when != null && when != false) {
      return who == '—' ? _value(when) : '$who · ${_value(when)}';
    }
    return who;
  }

  String _value(dynamic value) {
    if (value == false || value == null) return '—';
    if (value is Map)
      return value.entries
          .where((e) => e.key != 'id')
          .map((e) => '${_label(e.key.toString())}: ${_value(e.value)}')
          .join('\n');
    if (value is List) {
      if (value.length == 2 && value.first is int) return '${value.last}';
      return value.map(_value).join('\n\n');
    }
    // Odoo datetimes arrive as naive UTC ("2026-09-23 18:00:00"), which read
    // as the wrong day and a 24-hour clock. Show them local, 12-hour.
    return kormiOdooDateTime(value);
  }

  Future<void> _detail(Map<String, dynamic> row) async {
    final result = await KormiApi.workspaceRecords(
      widget.entry['key'],
      recordId: row['id'],
    );
    if (!mounted) return;
    if (!result.ok) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(result.message ?? 'Access unavailable.')),
      );
      return;
    }
    final records = result.data['records'] as List;
    if (records.isEmpty) return;
    final record = Map<String, dynamic>.from(records.first);
    await showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      builder: (context) => DraggableScrollableSheet(
        expand: false,
        initialChildSize: .75,
        builder: (_, controller) => ListView(
          controller: controller,
          padding: const EdgeInsets.all(24),
          children: [
            Text(
              widget.entry['label'],
              style: Theme.of(context).textTheme.headlineSmall,
            ),
            for (final field in record.entries.where((e) => e.key != 'id'))
              ListTile(
                contentPadding: EdgeInsets.zero,
                title: Text(_fields[field.key]?['string'] ?? _label(field.key)),
                subtitle: SelectableText(_value(field.value)),
              ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(widget.entry['label'])),
    body: RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.all(20),
        children: [
          if (widget.entry['internal'] == true)
            OutlinedButton.icon(
              onPressed: () => Navigator.push(
                context,
                MaterialPageRoute(
                  builder: (_) => OdooWorkspacePage(entry: widget.entry),
                ),
              ),
              icon: const Icon(Icons.edit_outlined),
              label: const Text('Open full Odoo workspace'),
            ),
          if (_loading) const LinearProgressIndicator(),
          if (_error != null) Text(_error!),
          for (final row in _rows)
            Padding(
              padding: const EdgeInsets.only(bottom: 12),
              child: KormiCard(
                padding: const EdgeInsets.symmetric(
                  horizontal: KormiSpace.md,
                  vertical: KormiSpace.xs,
                ),
                onTap: () => _detail(Map<String, dynamic>.from(row)),
                child: ListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(_title(Map<String, dynamic>.from(row))),
                  // The date says when; the state goes in a pill on the
                  // right in words ("Approved"), not Odoo's raw key
                  // ("validate") in the subtitle.
                  subtitle: (row['date_from'] ?? row['start_date']) == null
                      ? null
                      : Text(_value(row['date_from'] ?? row['start_date'])),
                  trailing: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      if (row['state'] is String) _statePill('${row['state']}'),
                      const Icon(Icons.chevron_right_rounded),
                    ],
                  ),
                ),
              ),
            ),
          if (!_loading && _rows.isEmpty && _error == null)
            const Text('No records in your access scope.'),
          if (_rows.length < _total)
            TextButton(
              onPressed: _loading ? null : () => _load(more: true),
              child: const Text('Load more'),
            ),
        ],
      ),
    ),
  );
}

/// Where a catalog entry opens. Shared with the Attendance and Approvals tab
/// shortcut strips, so a tool opens the same way wherever it is tapped.
Widget workspaceDestination(Map<String, dynamic> item) =>
    item['key'] == 'devices'
    ? DeviceManagerPage(entry: item)
    : item['key'] == 'suite_dashboard'
    ? const SuiteDashboardPage()
    : item['key'] == 'review'
    ? const ReviewPage()
    : item['key'] == 'recruitment'
    ? const RecruitmentJobsPage()
    : item['key'] == 'payroll'
    ? const PayrollPage()
    : item['key'] == 'my_timesheets'
    ? const TimesheetsPage()
    : item['key'] == 'suite_download'
    ? const SuiteReportPage()
    : item['internal'] == true && '${item['key']}'.startsWith('report_')
    ? OdooWorkspacePage(entry: item)
    : WorkspaceRecordsPage(entry: item);

/// The icon an entry uses in the workspace and in the tab strips.
IconData workspaceIcon(Map<String, dynamic> item) => _meta(item).icon;

const _sectionOrder = [
  'Insights',
  'Time off',
  'Recruitment',
  'Attendance & devices',
  'Reports',
  'Payroll',
  'Timesheets',
  'More',
];

typedef _EntryMeta = ({String section, IconData icon, String description});

/// Where an entry belongs, its icon and one line that says what it is for.
_EntryMeta _meta(Map<String, dynamic> item) {
  final key = '${item['key']}';
  if (key.startsWith('report_')) {
    return (
      section: 'Reports',
      icon: Icons.description_outlined,
      description: 'Opens the attendance suite report',
    );
  }
  return switch (key) {
    'leave' => (
      section: 'Time off',
      icon: Icons.event_note_outlined,
      description: 'Requests, approvals and who approved',
    ),
    'allocations' => (
      section: 'Time off',
      icon: Icons.savings_outlined,
      description: 'Balances and accrual plans',
    ),
    'public_days' => (
      section: 'Time off',
      icon: Icons.celebration_outlined,
      description: 'Company and public holidays',
    ),
    'mandatory_days' => (
      section: 'Time off',
      icon: Icons.event_busy_outlined,
      description: 'Days when time off is not allowed',
    ),
    'recruitment' => (
      section: 'Recruitment',
      icon: Icons.person_search_outlined,
      description: 'Job positions, applications, stages and CVs',
    ),
    'devices' => (
      section: 'Attendance & devices',
      icon: Icons.fingerprint_rounded,
      description: 'Status, enrolled users and records',
    ),
    'device_logs' => (
      section: 'Attendance & devices',
      icon: Icons.receipt_long_outlined,
      description: 'Download and sync history',
    ),
    'zk_logs' => (
      section: 'Attendance & devices',
      icon: Icons.sensors_outlined,
      description: 'Punches received from ZKTeco devices',
    ),
    'hikvision_logs' => (
      section: 'Attendance & devices',
      icon: Icons.face_outlined,
      description: 'Events received from Hikvision devices',
    ),
    'suite_dashboard' => (
      section: 'Insights',
      icon: Icons.insights_outlined,
      description: 'KPIs, roster, charts and the month grid',
    ),
    'review' => (
      section: 'Attendance & devices',
      icon: Icons.fact_check_outlined,
      description: 'Flagged punches to approve or correct',
    ),
    'suite_download' => (
      section: 'Reports',
      icon: Icons.file_download_outlined,
      description: 'Excel export for the people you manage',
    ),
    'payroll' => (
      section: 'Payroll',
      icon: Icons.payments_outlined,
      description: item['backend'] == 'native'
          ? 'Odoo payslips, earnings and deductions'
          : 'Dot BD payslips, earnings and deductions',
    ),
    'dotbd_payslips' => (
      section: 'Payroll',
      icon: Icons.receipt_outlined,
      description: 'Every Dot BD payslip as a list',
    ),
    'dotbd_batches' => (
      section: 'Payroll',
      icon: Icons.inventory_2_outlined,
      description: 'Payslip batches by month',
    ),
    'dotbd_templates' => (
      section: 'Payroll',
      icon: Icons.tune_outlined,
      description: 'Salary templates and their rules',
    ),
    'my_timesheets' => (
      section: 'Timesheets',
      icon: Icons.timer_outlined,
      description: 'Your logged hours, this week and recent',
    ),
    'timesheets' => (
      section: 'Timesheets',
      icon: Icons.table_chart_outlined,
      description: 'Timesheet entries you can see',
    ),
    'payslips' => (
      section: 'Payroll',
      icon: Icons.receipt_outlined,
      description: 'Payslips and net pay',
    ),
    'batches' => (
      section: 'Payroll',
      icon: Icons.inventory_2_outlined,
      description: 'Payslip batches',
    ),
    'structures' => (
      section: 'Payroll',
      icon: Icons.account_tree_outlined,
      description: 'Salary structures',
    ),
    'rules' => (
      section: 'Payroll',
      icon: Icons.rule_outlined,
      description: 'Salary rules and deductions',
    ),
    'contracts' || 'versions' => (
      section: 'Payroll',
      icon: Icons.assignment_outlined,
      description: 'Employee contracts',
    ),
    _ => (section: 'More', icon: Icons.folder_open_outlined, description: ''),
  };
}

/// One colour per catalog area, so sections read apart at a glance instead
/// of every icon being brand red.
Color _toneFor(String section) => switch (section) {
  'Time off' => KormiColors.warning,
  'Recruitment' => KormiColors.info,
  'Payroll' => KormiColors.odoo,
  'Insights' => KormiColors.info,
  'Attendance & devices' => KormiColors.brand,
  _ => KormiColors.success,
};

/// Odoo state keys in words, with a tone. Unknown keys fall back to the key
/// itself, capitalised, in a neutral pill — never hidden.
Widget _statePill(String state) {
  final (label, tone) = switch (state) {
    'draft' => ('Draft', KormiTone.neutral),
    'confirm' => ('To approve', KormiTone.warning),
    'validate1' => ('Second approval', KormiTone.warning),
    'validate' => ('Approved', KormiTone.success),
    'refuse' => ('Refused', KormiTone.danger),
    'cancel' => ('Cancelled', KormiTone.neutral),
    'done' => ('Done', KormiTone.success),
    'open' => ('Open', KormiTone.info),
    'close' || 'closed' => ('Closed', KormiTone.neutral),
    _ => (
      state.isEmpty ? '—' : state[0].toUpperCase() + state.substring(1),
      KormiTone.neutral,
    ),
  };
  return Padding(
    padding: const EdgeInsets.only(right: KormiSpace.xxs),
    child: KormiStatusPill(label: label, tone: tone),
  );
}

class _WorkspaceSection extends StatelessWidget {
  const _WorkspaceSection({required this.title, required this.tiles});

  final String title;
  final List<Widget> tiles;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.only(top: 16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.only(left: 4, bottom: 8),
            child: Text(
              title.toUpperCase(),
              style: theme.textTheme.labelMedium?.copyWith(
                color: theme.colorScheme.onSurfaceVariant,
                letterSpacing: 0.8,
                fontWeight: FontWeight.w700,
              ),
            ),
          ),
          Card(
            margin: EdgeInsets.zero,
            clipBehavior: Clip.antiAlias,
            child: Column(
              children: [
                for (var i = 0; i < tiles.length; i++) ...[
                  if (i > 0) const Divider(height: 1, indent: 64),
                  tiles[i],
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _WorkspaceTile extends StatelessWidget {
  const _WorkspaceTile({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.onTap,
    this.readOnly = false,
    this.tone,
  });

  /// Section colour for the icon square; brand red when not given.
  final Color? tone;
  final IconData icon;
  final String title;
  final String subtitle;
  final VoidCallback onTap;
  final bool readOnly;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final accent = tone ?? scheme.primary;
    return ListTile(
      onTap: onTap,
      leading: Container(
        width: 40,
        height: 40,
        decoration: BoxDecoration(
          color: accent.withValues(alpha: 0.12),
          borderRadius: BorderRadius.circular(12),
        ),
        child: Icon(icon, color: accent, size: 22),
      ),
      title: Text(title),
      subtitle: subtitle.isEmpty ? null : Text(subtitle),
      trailing: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (readOnly)
            const KormiStatusPill(label: 'Read only', tone: KormiTone.neutral),
          const Icon(Icons.chevron_right_rounded),
        ],
      ),
    );
  }
}
