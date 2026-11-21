import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:kormi_hr/core/notifications/kormi_notification_center.dart';
import 'dart:async';
import 'package:kormi_hr/core/services/connectivity_service.dart';
import 'package:kormi_hr/features/employee/dashboard/provider/dashboard_provider.dart';
import 'package:kormi_hr/features/employee/leave/provider/leave_page_provider.dart';
import '../../leave_workspace/portal_workspace.dart';
import '../../../core/api/kormi_plane.dart';
import '../../leave_workspace/portal_leave_page.dart';
import '../../../core/design/kormi_navigation.dart';
import 'package:material_ui/material_ui.dart';
import 'package:hugeicons/hugeicons.dart';
import 'package:kormi_hr/features/chat/data/chat_store.dart';
import 'package:kormi_hr/features/chat/pages/chat_home_page.dart';
import 'package:kormi_hr/core/routing/page_transition.dart';
import 'package:kormi_hr/widgets/snackbar_widgets.dart';
import 'package:kormi_hr/features/employee/leave/pages/leave_page.dart';
import 'package:kormi_hr/features/company/providers/company_provider.dart';
import 'package:kormi_hr/features/company/widgets/company_selector_widget.dart';
import 'package:kormi_hr/features/employee/attendance/page/attendance_page.dart';
import 'package:kormi_hr/features/employee/bottom_navigation_bar/bottom_navigation_bar_provider.dart';
import 'package:kormi_hr/features/employee/dashboard/page/dashboard_page.dart';
import 'package:kormi_hr/features/profile/pages/profile_screen.dart';
import 'package:kormi_hr/features/profile/providers/profile_provider.dart';

import 'package:provider/provider.dart';
import 'package:shimmer/shimmer.dart';

import '../../../core/const/all_design.dart';
import '../../../shared/providers/clear_provider.dart';

class BottonnavbarPage extends StatefulWidget {
  final int initialIndex;
  final int? activityTabIndex;
  final int? vehicleId;
  final bool isTest;

  const BottonnavbarPage({
    super.key,
    this.initialIndex = 0,
    this.vehicleId,
    this.activityTabIndex,
    this.isTest = false,
  });

  @override
  State<BottonnavbarPage> createState() => _BottonnavbarPageState();
}

class _BottonnavbarPageState extends State<BottonnavbarPage> {
  late int _currentIndex;
  int? _vehicleId;
  int? _activityTabIndex;

  static const List<String> appBarTitles = [
    'Home',
    'Attendance',
    'Leave',
    'Chat',
    'Me',
  ];

  @override
  void initState() {
    super.initState();
    // Tell the notification host that home is on screen, after this first
    // frame so a pop-up is never drawn over the hand-over from splash.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) KormiNotificationCenter.homeReady.value = true;
    });
    _currentIndex = widget.initialIndex;
    _vehicleId = widget.vehicleId;
    _activityTabIndex = widget.activityTabIndex;
    if (widget.isTest) return;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      context.read<ProfileProvider>().fetchUserProfile();
    });
    _reconnectSub = ConnectivityService.instance.onReconnected.listen(
      (_) => _refreshAfterReconnect(),
    );
  }

  StreamSubscription<void>? _reconnectSub;

  /// Back online: what was shown came from the offline cache, so fetch it
  /// again. Permissions first — an offline start may not have had them.
  Future<void> _refreshAfterReconnect() async {
    if (!mounted) return;
    await KormiAccess.detect();
    if (!mounted) return;
    context.read<ProfileProvider>().fetchUserProfile(forceRefresh: true);
    if (!KormiAccess.usesPortalPlane) {
      context.read<CompanyProvider>().refreshCompaniesList();
    }
    context.read<DashboardProvider>().refreshDashboard(isRefresh: true);
    if (!KormiAccess.usesPortalPlane) {
      context.read<LeavePageProvider>().refreshMyTimeOff();
    }
  }

  @override
  void dispose() {
    KormiNotificationCenter.homeReady.value = false;
    _reconnectSub?.cancel();
    super.dispose();
  }

  List<Widget> get screens => [
    DashboardPage(),
    KormiAccess.usesPortalPlane
        ? const PortalAttendancePage()
        : AttendancePage(),
    KormiAccess.usesPortalPlane ? const PortalLeavePage() : LeavePage(),
    const ChatHomePage(),
    const ProfileScreen(),
  ];

  /// "Me" draws its own header, so it has no app bar.
  static const _meIndex = 4;

  void _onItemTapped(int index) {
    setState(() {
      if (index != _meIndex) {
        _vehicleId = null;
        _activityTabIndex = null;
      }
      _currentIndex = index;
    });
  }

  @override
  Widget build(BuildContext context) {
    final scaffold = Theme.of(context).scaffoldBackgroundColor;
    final bool isDarkTheme = Theme.of(context).brightness == Brightness.dark;
    return Scaffold(
      appBar: _currentIndex == _meIndex
          ? null
          : AppBar(
              surfaceTintColor: Colors.transparent,
              backgroundColor: scaffold,
              automaticallyImplyLeading: false,
              elevation: 0,
              title: Text(
                appBarTitles[_currentIndex],
                style: TextStyle(
                  fontSize: 21,
                  fontWeight: FontWeight.w600,
                  color: isDarkTheme
                      ? AppColors.whiteColor
                      : AppColors.blackColor,
                  letterSpacing: 0,
                ),
              ),
              actions: _buildProfileActions(context),
            ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 1200),
          child: screens[_currentIndex],
        ),
      ),
      bottomNavigationBar: ValueListenableBuilder<int>(
        valueListenable: ChatStore.instance.unreadTotal,
        builder: (_, unread, _) => KormiNavigation(
          index: _currentIndex,
          onChanged: _onItemTapped,
          labels: const ['Home', 'Attendance', 'Leave', 'Chat', 'Me'],
          icons: const [
            Icons.grid_view_rounded,
            Icons.schedule_rounded,
            Icons.event_available_outlined,
            Icons.chat_bubble_outline_rounded,
            Icons.person_outline_rounded,
          ],
          badges: [0, 0, 0, unread, 0],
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
            await context.read<ProfileProvider>().fetchUserProfile(
              forceRefresh: true,
            );

            ClearProviders.clearAllProviders(context);
            await context.read<BottomNavProvider>().refreshAll(context);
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
