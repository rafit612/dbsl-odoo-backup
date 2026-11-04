import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_bloc/flutter_bloc.dart';

import '../../core/api/kormi_api.dart';
import '../../core/api/kormi_plane.dart';
import '../../core/services/connectivity_service.dart';
import '../../core/services/odoo_session_manager.dart';
import '../manager/manager_report/bloc/report_bloc.dart';
import '../manager/manager_report/bloc/report_event.dart';
import '../manager/manager_report/page/report_page.dart';
import 'attendance_map_page.dart';
import 'live_workdays.dart';
import 'workspaces_page.dart';

enum ShortcutGroup { attendance, timeOff }

const _attendanceKeys = [
  'suite_dashboard',
  'review',
  'suite_download',
  'devices',
  'device_logs',
  'zk_logs',
  'hikvision_logs',
];
const _timeOffKeys = ['leave', 'allocations', 'public_days', 'mandatory_days'];

/// The HR-workspace tools that belong on this tab, as one scrollable strip at
/// the top (owner's choice: everything on the page it belongs to). Only what
/// this person may use is listed — the server builds the catalog from their
/// Odoo rights or grant — and the strip hides itself when nothing is left.
class WorkspaceShortcuts extends StatefulWidget {
  const WorkspaceShortcuts({super.key, required this.group});

  final ShortcutGroup group;

  @override
  State<WorkspaceShortcuts> createState() => _WorkspaceShortcutsState();
}

class _WorkspaceShortcutsState extends State<WorkspaceShortcuts> {
  // One catalog request shared by both tabs; refetched after a reconnect.
  // Keyed by server, database and user: the app process outlives a sign-out,
  // and the next account must never see the previous account's tools.
  static Future<KormiResult>? _shared;
  static String? _sharedFor;
  late Future<KormiResult> _catalog;
  StreamSubscription<void>? _reconnect;

  static Future<KormiResult> _load({bool fresh = false}) async {
    final s = await OdooSessionManager.getCurrentSession();
    final who = s == null ? '' : '${s.serverUrl}|${s.database}|${s.userId}';
    if (fresh || _shared == null || _sharedFor != who) {
      _sharedFor = who;
      _shared = KormiApi.workspaceCatalog();
    }
    return _shared!;
  }

  @override
  void initState() {
    super.initState();
    _catalog = _load();
    _reconnect = ConnectivityService.instance.onReconnected.listen((_) {
      if (mounted) setState(() => _catalog = _load(fresh: true));
    });
  }

  @override
  void dispose() {
    _reconnect?.cancel();
    super.dispose();
  }

  void _push(Widget page) =>
      Navigator.push(context, MaterialPageRoute(builder: (_) => page));

  @override
  Widget build(BuildContext context) => FutureBuilder<KormiResult>(
    future: _catalog,
    builder: (context, snapshot) {
      final result = snapshot.data;
      final entries = result == null || !result.ok
          ? const <Map<String, dynamic>>[]
          : (result.data['entries'] as List? ?? const [])
                .whereType<Map>()
                .map((e) => Map<String, dynamic>.from(e))
                .toList();
      final keys = widget.group == ShortcutGroup.attendance
          ? _attendanceKeys
          : _timeOffKeys;
      int rank(Map<String, dynamic> e) {
        final key = '${e['key']}';
        final i = keys.indexOf(key);
        return i >= 0 ? i : (key.startsWith('report_') ? keys.length : 999);
      }

      final picked = entries.where((e) {
        final key = '${e['key']}';
        return keys.contains(key) ||
            (widget.group == ShortcutGroup.attendance &&
                key.startsWith('report_'));
      }).toList()..sort((a, b) => rank(a).compareTo(rank(b)));

      final chips = <(IconData, String, VoidCallback)>[
        if (widget.group == ShortcutGroup.attendance) ...[
          if (KormiAccess.canViewTeamAttendance)
            (
              Icons.timer_outlined,
              'Working today',
              () => _push(const LiveWorkdaysPage()),
            ),
          (
            Icons.map_outlined,
            'Attendance map',
            () => _push(const AttendanceMapPage()),
          ),
          // Reports read everyone's attendance: internal team rights only.
          if (!KormiAccess.usesPortalPlane && KormiAccess.canViewTeamAttendance)
            (
              Icons.bar_chart_rounded,
              'Attendance reports',
              () => _push(
                BlocProvider(
                  create: (_) => ReportBloc()..add(InitializeReport()),
                  child: const ReportPage(),
                ),
              ),
            ),
        ],
        for (final e in picked)
          (
            workspaceIcon(e),
            '${e['label']}',
            () => _push(workspaceDestination(e)),
          ),
      ];
      if (chips.isEmpty) return const SizedBox.shrink();
      return SizedBox(
        height: 42,
        child: ListView.separated(
          scrollDirection: Axis.horizontal,
          itemCount: chips.length,
          separatorBuilder: (_, _) => const SizedBox(width: 8),
          itemBuilder: (context, i) => ActionChip(
            avatar: Icon(chips[i].$1, size: 18),
            label: Text(chips[i].$2),
            onPressed: chips[i].$3,
          ),
        ),
      );
    },
  );
}
