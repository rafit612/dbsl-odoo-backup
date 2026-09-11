import '../../workforce/workspaces_page.dart';
import '../../workforce/live_workdays.dart';
import '../../about/about_page.dart';
import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import '../../profile/pages/profile_screen.dart';
import '../../settings/pages/settings_screen.dart';
import '../manager_report/bloc/report_bloc.dart';
import '../manager_report/bloc/report_event.dart';
import '../manager_report/page/report_page.dart';
import '../../../core/api/kormi_plane.dart';
import '../../../core/design/kormi_brand.dart';
import '../../employee/attendance/page/attendance_page.dart';
import '../../employee/dashboard/page/dashboard_page.dart';
import '../../employee/leave/pages/leave_page.dart';
import '../../leave_workspace/portal_leave_page.dart';
import '../../leave_workspace/portal_workspace.dart';

class ManagerMorePage extends StatelessWidget {
  const ManagerMorePage({super.key});
  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.all(20),
    children: [
      const KormiGreeting(
        title: 'Your workspace',
        subtitle: 'The tools and preferences that keep your day running.',
        label: 'KORMI HR',
      ),
      const SizedBox(height: 24),
      Card(
        child: ListTile(
          leading: const Icon(Icons.work_outline),
          title: const Text('HR workspace'),
          subtitle: const Text('Time off, payroll, devices and reports'),
          onTap: () => Navigator.push(
            context,
            MaterialPageRoute(builder: (_) => const WorkspacesPage()),
          ),
        ),
      ),
      if (KormiAccess.canViewTeamAttendance)
        Card(
          child: ListTile(
            leading: const Icon(Icons.timer_outlined),
            title: const Text('Working today'),
            subtitle: const Text(
              'Live timers, overtime, present, absent and late',
            ),
            onTap: () => Navigator.push(
              context,
              MaterialPageRoute(builder: (_) => const LiveWorkdaysPage()),
            ),
          ),
        ),
      // A manager is an employee too. The manager shell only had team
      // screens, so an HR or attendance officer could not check themselves
      // in or ask for their own time off.
      if (_selfService(context).isNotEmpty) ...[
        Card(child: Column(children: _divided(_selfService(context)))),
        const SizedBox(height: 12),
      ],
      // Reports read everyone's attendance; without team-attendance rights
      // Odoo would narrow them to the user's own records.
      if (!KormiAccess.usesPortalPlane && KormiAccess.canViewTeamAttendance)
        Card(
          child: ListTile(
            leading: const Icon(Icons.bar_chart_rounded),
            title: const Text('Attendance reports'),
            subtitle: const Text('Explore working hours and trends'),
            trailing: const Icon(Icons.chevron_right_rounded),
            onTap: () => Navigator.push(
              context,
              MaterialPageRoute(
                builder: (_) => BlocProvider(
                  create: (_) => ReportBloc()..add(InitializeReport()),
                  child: const ReportPage(),
                ),
              ),
            ),
          ),
        ),
      const SizedBox(height: 12),
      Card(
        child: Column(
          children: [
            ListTile(
              leading: const Icon(Icons.person_outline_rounded),
              title: const Text('My profile'),
              subtitle: const Text('Personal details and accounts'),
              trailing: const Icon(Icons.chevron_right_rounded),
              onTap: () => Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => const ProfileScreen()),
              ),
            ),
            const Divider(height: 1, indent: 20, endIndent: 20),
            ListTile(
              leading: const Icon(Icons.tune_rounded),
              title: const Text('Settings'),
              subtitle: const Text('Language, security and support'),
              trailing: const Icon(Icons.chevron_right_rounded),
              onTap: () => Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => const SettingsScreen()),
              ),
            ),
          ],
        ),
      ),
      const SizedBox(height: 12),
      Card(
        child: ListTile(
          leading: const Icon(Icons.info_outline_rounded),
          title: const Text('About Kormi HR'),
          subtitle: const Text('Dot BD Solutions and connected modules'),
          trailing: const Icon(Icons.chevron_right_rounded),
          onTap: () => Navigator.push(
            context,
            MaterialPageRoute(builder: (_) => const AboutPage()),
          ),
        ),
      ),
      const SizedBox(height: 32),
      Center(
        child: Text(
          'Kormi HR · Dot BD Solutions Limited',
          style: Theme.of(context).textTheme.bodySmall,
        ),
      ),
    ],
  );

  List<Widget> _selfService(BuildContext context) {
    final portal = KormiAccess.usesPortalPlane;
    return [
      if (KormiAccess.canCheckIn)
        _tile(
          context,
          Icons.fingerprint_rounded,
          'My day',
          'Check in or out and see today',
          () => const DashboardPage(),
        ),
      if (KormiAccess.canViewAttendance)
        _tile(
          context,
          Icons.history_rounded,
          'My attendance',
          'Your own check-ins and hours',
          () => portal ? const PortalAttendancePage() : AttendancePage(),
        ),
      if (KormiAccess.canRequestLeave)
        _tile(
          context,
          Icons.event_available_outlined,
          'My time off',
          'Balances and your own requests',
          () => portal ? const PortalLeavePage() : LeavePage(),
        ),
    ];
  }

  static Widget _tile(
    BuildContext context,
    IconData icon,
    String title,
    String subtitle,
    Widget Function() page,
  ) => ListTile(
    leading: Icon(icon),
    title: Text(title),
    subtitle: Text(subtitle),
    trailing: const Icon(Icons.chevron_right_rounded),
    onTap: () => Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => Scaffold(
          appBar: AppBar(title: Text(title)),
          body: page(),
        ),
      ),
    ),
  );

  static List<Widget> _divided(List<Widget> tiles) => [
    for (var i = 0; i < tiles.length; i++) ...[
      if (i > 0) const Divider(height: 1, indent: 20, endIndent: 20),
      tiles[i],
    ],
  ];
}
