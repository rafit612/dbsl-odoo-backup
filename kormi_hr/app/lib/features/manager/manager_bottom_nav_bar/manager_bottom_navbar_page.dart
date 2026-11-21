import '../../about/attendance_suite_nudge.dart';
import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:kormi_hr/core/notifications/kormi_notification_center.dart';
import 'dart:async';
import 'package:kormi_hr/core/services/connectivity_service.dart';
import 'package:kormi_hr/features/manager/manager_dashboard/provider/manager_dashboard_provider.dart';
import 'package:kormi_hr/features/manager/manager_attendance/provider/manager_attendance_provider.dart';
import 'package:kormi_hr/features/manager/manager_employees/provider/manager_employees_provider.dart';
import 'package:kormi_hr/features/manager/manager_approvals/providers/manager_approvals_provider.dart';
import '../../leave_workspace/portal_workspace.dart';
import '../../leave_workspace/portal_leave_page.dart';
import '../../employee/dashboard/page/dashboard_page.dart';
import 'manager_more_page.dart';
import '../../../core/api/kormi_plane.dart';
import '../../../core/design/kormi_navigation.dart';
import 'package:material_ui/material_ui.dart';
import 'package:kormi_hr/features/chat/data/chat_store.dart';
import 'package:kormi_hr/features/chat/pages/chat_home_page.dart';
import 'package:hugeicons/hugeicons.dart';
import 'package:kormi_hr/core/routing/page_transition.dart';
import 'package:kormi_hr/features/company/providers/company_provider.dart';
import 'package:kormi_hr/features/company/widgets/company_selector_widget.dart';
import 'package:kormi_hr/features/employee/bottom_navigation_bar/bottom_navigation_bar_provider.dart';
import 'package:kormi_hr/features/manager/manager_approvals/pages/manager_approvals_page.dart';
import 'package:kormi_hr/features/manager/manager_attendance/page/manager_attendance_page.dart';
import 'package:kormi_hr/features/manager/manager_dashboard/page/manager_dashboard_page.dart';
import 'package:kormi_hr/features/manager/manager_employees/page/manager_employees_page.dart';
import 'package:kormi_hr/features/manager/manager_report/bloc/report_bloc.dart';
import 'package:kormi_hr/features/manager/manager_report/bloc/report_event.dart';
import 'package:kormi_hr/features/manager/manager_report/page/report_page.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:kormi_hr/features/profile/pages/profile_screen.dart';
import 'package:kormi_hr/features/profile/providers/profile_provider.dart';
import 'package:provider/provider.dart';
import 'package:shimmer/shimmer.dart';
import '../../../widgets/snackbar_widgets.dart';
import '../../../shared/providers/clear_provider.dart';
import '../../ai/ai_features.dart';

class ManagerBottomNavbarPage extends StatefulWidget {
  final int initialIndex;
  final int? activityTabIndex;
  final int? vehicleId;
  const ManagerBottomNavbarPage({
    super.key,
    this.initialIndex = 0,
    this.vehicleId,
    this.activityTabIndex,
  });

  @override
  State<ManagerBottomNavbarPage> createState() =>
      _ManagerBottomNavbarPageState();
}

class _ManagerBottomNavbarPageState extends State<ManagerBottomNavbarPage> {
  late int _currentIndex;
  int? _vehicleId;
  int? _activityTabIndex;

  @override
  void initState() {
    super.initState();
    // Tell the notification host that home is on screen, after this first
    // frame so a pop-up is never drawn over the hand-over from splash.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) KormiNotificationCenter.homeReady.value = true;
      // The weekly attendance-suite reminder (admins / HR managers, only when none is installed).
      Future.delayed(const Duration(seconds: 4), () {
        if (mounted) AttendanceSuiteNudge.maybeShow(context);
      });
    });
    _currentIndex = widget.initialIndex.clamp(0, _tabs.length - 1);
    _vehicleId = widget.vehicleId;
    _activityTabIndex = widget.activityTabIndex;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      context.read<ProfileProvider>().fetchUserProfile();
    });
    _reconnectSub = ConnectivityService.instance.onReconnected.listen(
      (_) => _refreshAfterReconnect(),
    );
  }

  StreamSubscription<void>? _reconnectSub;

  /// Back online: refetch what the offline cache stood in for — only the
  /// screens this person may use, so no refresh runs into an access error.
  Future<void> _refreshAfterReconnect() async {
    if (!mounted) return;
    await KormiAccess.detect();
    if (!mounted) return;
    context.read<ProfileProvider>().fetchUserProfile(forceRefresh: true);
    if (!KormiAccess.usesPortalPlane) {
      context.read<CompanyProvider>().refreshCompaniesList();
    }
    context.read<ManagerDashboardProvider>().refreshDashboard(isRefresh: true);
    if (KormiAccess.usesPortalPlane) return;
    // The Attendance tab owns its list and reloads it when opened; the old
    // provider this used to refresh would fetch every record in the
    // background for a screen that no longer shows them.
    if (KormiAccess.canManageEmployees) {
      context.read<ManagerEmployeesProvider>().refreshEmployees();
    }
    if (KormiAccess.canApproveLeave) {
      context.read<ManagerApprovalsProvider>().refreshAll();
    }
  }

  @override
  void dispose() {
    KormiNotificationCenter.homeReady.value = false;
    _reconnectSub?.cancel();
    super.dispose();
  }

  /// Only the tabs this person may use. A tab that Odoo (internal users) or
  /// the grant (portal users) would refuse is not drawn: an Attendance
  /// Officer gets team attendance without Approvals, a Time Off Officer the
  /// reverse, and only HR Officers get the employee directory.
  late final List<_ManagerTab> _tabs = [
    _ManagerTab(
      'Overview',
      Icons.grid_view_rounded,
      // External (portal) managers get the same dashboard, read only: its
      // numbers come from the server over their grant's people.
      ManagerDashboardPage(),
    ),
    if (KormiAccess.canViewTeamAttendance)
      _ManagerTab(
        'Attendance',
        Icons.schedule_rounded,
        // Portal managers get the same page, read only (no create or edit).
        ManagerAttendancePage(),
      ),
    // Chat took Team's place in the bar. Team opens from the Employees card
    // on Overview; the portal Overview already is the team page.
    const _ManagerTab(
      'Chat',
      Icons.chat_bubble_outline_rounded,
      ChatHomePage(),
    ),
    if (KormiAccess.usesPortalPlane
        ? KormiAccess.canViewTeamLeave ||
              KormiAccess.canApproveLeave ||
              KormiAccess.canRequestLeave
        : KormiAccess.canApproveLeave)
      _ManagerTab(
        'Approvals',
        Icons.task_alt_rounded,
        // Portal managers who may see the team's time off get the manager
        // page read only; their own requests stay under More › My time off.
        KormiAccess.usesPortalPlane && !KormiAccess.canViewTeamLeave
            ? const PortalLeavePage(manager: true)
            : ManagerApprovalsPage(),
      ),
    const _ManagerTab('More', Icons.more_horiz_rounded, ManagerMorePage()),
  ];

  void _onItemTapped(int index) {
    setState(() {
      if (_tabs[index].label != 'Approvals') {
        _vehicleId = null;
        _activityTabIndex = null;
      }
      _currentIndex = index;
    });
  }

  @override
  Widget build(BuildContext context) {
    final scaffold = Theme.of(context).scaffoldBackgroundColor;
    return Scaffold(
      appBar: AppBar(
        surfaceTintColor: Colors.transparent,
        backgroundColor: scaffold,
        automaticallyImplyLeading: false,
        elevation: 0,
        title: Text(
          _tabs[_currentIndex].label,
          style: Theme.of(context).textTheme.titleLarge,
        ),
        actions: _buildProfileActions(context),
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 1200),
          child: _tabs[_currentIndex].page,
        ),
      ),
      // Internal users had no check-in button outside More > My day; put it
      // on Overview, where people look first. My day owns the real check-in
      // (GPS, geofence, offline), so this only opens it.
      floatingActionButton:
          (_currentIndex == 0 &&
              KormiAccess.canCheckIn &&
              // Internal users check in from the Overview hero instead.
              KormiAccess.usesPortalPlane)
          ? FloatingActionButton.extended(
              onPressed: () => Navigator.push(
                context,
                dynamicRoute(context, const DashboardPage()),
              ),
              icon: const Icon(Icons.schedule_rounded),
              label: const Text('Check in / out'),
            )
          : null,
      bottomNavigationBar: ValueListenableBuilder<int>(
        valueListenable: ChatStore.instance.unreadTotal,
        builder: (_, unread, _) => KormiNavigation(
          index: _currentIndex,
          onChanged: _onItemTapped,
          labels: [for (final tab in _tabs) tab.label],
          icons: [for (final tab in _tabs) tab.icon],
          badges: [for (final tab in _tabs) tab.label == 'Chat' ? unread : 0],
        ),
      ),
    );
  }

  List<Widget> _buildProfileActions(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;

    return [
      // Every notification, with the unread count; the pop-ups only ever
      // show one at a time and point here when there are more.
      const KormiNotificationBell(),
      if (!KormiAccess.usesPortalPlane)
        CompanySelectorWidget(
          onCompanyChanged: () async {
            if (!mounted) return;
            final provider = context.read<CompanyProvider>();

            final companyName =
                provider.selectedCompany?['name']?.toString() ?? 'company';

            ClearProviders.clearAllProviders(context);
            await context.read<ProfileProvider>().fetchUserProfile(
              forceRefresh: true,
            );

            CustomSnackbar.showSuccess(context, 'Switched to $companyName');
          },
        ),
      Container(
        margin: const EdgeInsets.only(right: 8),
        child: Consumer<ProfileProvider>(
          builder: (context, profileProvider, child) {
            final userAvatar = profileProvider.userAvatar;
            final isLoading = profileProvider.isLoading && userAvatar == null;

            return IconButton(
              icon: AnimatedSwitcher(
                duration: const Duration(milliseconds: 200),
                child: isLoading
                    ? SizedBox(
                        key: const ValueKey('avatar_loading'),
                        width: 32,
                        height: 32,
                        child: Shimmer.fromColors(
                          baseColor: isDark
                              ? KormiColors.inkBodyLight
                              : KormiColors.border,
                          highlightColor: isDark
                              ? KormiColors.inkMutedLight
                              : KormiColors.border,
                          child: Container(
                            decoration: BoxDecoration(
                              color: Theme.of(context).colorScheme.surface,
                              shape: BoxShape.circle,
                            ),
                          ),
                        ),
                      )
                    : CircleAvatar(
                        key: ValueKey(
                          userAvatar != null
                              ? 'avatar_with_image'
                              : 'avatar_placeholder',
                        ),
                        radius: 16,
                        backgroundColor: isDark
                            ? KormiColors.surfaceRaisedDark
                            : KormiColors.border,
                        child: userAvatar != null
                            ? ClipOval(
                                child: Image.memory(
                                  userAvatar,
                                  width: 32,
                                  height: 32,
                                  fit: BoxFit.cover,
                                  errorBuilder: (context, error, stackTrace) {
                                    return HugeIcon(
                                      icon: HugeIcons.strokeRoundedUserCircle,
                                      color: isDark
                                          ? Colors.white70
                                          : Colors.black54,
                                      size: 18,
                                    );
                                  },
                                ),
                              )
                            : CircleAvatar(
                                key: const ValueKey('avatar_placeholder'),
                                radius: 16,
                                backgroundColor: isDark
                                    ? KormiColors.surfaceRaisedDark
                                    : KormiColors.border,
                                child: ClipOval(
                                  child: HugeIcon(
                                    icon: HugeIcons.strokeRoundedUserCircle,
                                    color: isDark
                                        ? Colors.white70
                                        : Colors.black54,
                                    size: 18,
                                  ),
                                ),
                              ),
                      ),
              ),
              onPressed: () {
                Navigator.push(
                  context,
                  dynamicRoute(context, const ProfileScreen()),
                ).then((_) {
                  if (mounted) {
                    context.read<ProfileProvider>().fetchUserProfile(
                      forceRefresh: true,
                    );
                  }
                });
              },
            );
          },
        ),
      ),
    ];
  }
}

class _ManagerTab {
  const _ManagerTab(this.label, this.icon, this.page);

  final String label;
  final IconData icon;
  final Widget page;
}
