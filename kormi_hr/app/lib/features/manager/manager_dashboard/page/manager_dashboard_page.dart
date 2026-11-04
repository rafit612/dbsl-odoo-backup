import 'package:kormi_hr/features/workforce/team_status_board.dart';
import 'package:kormi_hr/features/employee/dashboard/model/today_attendance.dart';
import 'package:material_ui/material_ui.dart';
import 'package:kormi_hr/features/employee/dashboard/page/dashboard_page.dart';
import 'package:kormi_hr/core/routing/page_transition.dart';
import 'package:kormi_hr/core/api/kormi_plane.dart';
import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:kormi_hr/core/design/kormi_ui.dart';
import 'package:kormi_hr/core/design/kormi_widgets.dart';
import 'package:kormi_hr/features/manager/manager_dashboard/provider/manager_dashboard_provider.dart';
import 'package:kormi_hr/widgets/managers/widget_shimmer_manager_dashboard.dart';

import 'package:provider/provider.dart';
import 'package:kormi_hr/features/manager/manager_employees/page/manager_employees_page.dart';
import 'package:kormi_hr/features/expenses/work_requests_section.dart';
import 'package:kormi_hr/features/expenses/expense_pages.dart';
import 'package:kormi_hr/features/ai/ai_features.dart';
import '../../../leave_workspace/portal_workspace.dart';

/// Overview: the hero says who and how today looks, four tiles carry the
/// counts, and the reports below are rows rather than a second grid — a
/// screen should have one grid, or the eye has nowhere to rest.
class ManagerDashboardPage extends StatefulWidget {
  final bool isTest;
  const ManagerDashboardPage({super.key, this.isTest = false});

  @override
  State<ManagerDashboardPage> createState() => _ManagerDashboardPageState();
}

class _ManagerDashboardPageState extends State<ManagerDashboardPage> {
  final _requests = GlobalKey<WorkRequestsSectionState>();

  Future<void> _onRefresh() async {
    _requests.currentState?.reload();
    await context.read<ManagerDashboardProvider>().refreshDashboard(
      isRefresh: true,
    );
  }

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      await context.read<ManagerDashboardProvider>().refreshDashboard();
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      // The HR assistant floats over the dashboard; drag it anywhere.
      body: AiFloatingBubble(
        child: Consumer<ManagerDashboardProvider>(
          builder: (context, provider, _) {
            if (provider.isInitialLoading ||
                provider.isManagerDashboardDataLoading == false) {
              return const Padding(
                padding: EdgeInsets.symmetric(horizontal: KormiSpace.md),
                child: WidgetShimmerManagerDashboard(),
              );
            }

            if (provider.loadError != null &&
                provider.dashboard.overview.totalEmployees == 0) {
              return KormiEmpty(
                icon: Icons.cloud_off_rounded,
                title: 'Cannot load your dashboard',
                body: provider.loadError!,
                action: KormiButton(
                  label: 'Try again',
                  fullWidth: false,
                  onPressed: _onRefresh,
                ),
              );
            }

            final overview = provider.dashboard.overview;
            final report = provider.dashboard.todayReport;
            final total = overview.totalEmployees;
            final present = overview.todayAttendance;
            final wide = MediaQuery.sizeOf(context).width >= 800;

            return RefreshIndicator(
              onRefresh: provider.isManagerDashboardLoading
                  ? () async {}
                  : _onRefresh,
              displacement: 60,
              edgeOffset: 0,
              child: ListView(
                physics: const AlwaysScrollableScrollPhysics(),
                padding: const EdgeInsets.fromLTRB(
                  KormiSpace.md,
                  KormiSpace.md,
                  KormiSpace.md,
                  KormiSpace.xxl,
                ),
                children: [
                  KormiHeroPanel(
                    label: 'Team workspace',
                    title:
                        'Good ${provider.dashboard.user.greetings}, '
                        '${provider.dashboard.user.name}',
                    subtitle: _mySubtitle(provider.myToday),
                    trailing: _Avatar(provider: provider),
                    // Today, at a glance. The tiles below carry the totals, so
                    // no number appears twice on one screen.
                    stats: [
                      KormiHeroStat(
                        value: '$present',
                        label: 'Present',
                        tone: KormiColors.accent,
                      ),
                      KormiHeroStat(
                        value: '${overview.todayLeaves}',
                        label: 'On leave',
                      ),
                      KormiHeroStat(
                        value:
                            '${provider.serverLateCount ?? report.lateCheckIns}',
                        label: 'Late',
                        tone:
                            (provider.serverLateCount ?? report.lateCheckIns) >
                                0
                            ? KormiColors.brandLift
                            : null,
                      ),
                    ],
                    // Check-in lives here rather than in a floating button that
                    // covered the tiles; My day owns the real flow (GPS,
                    // geofence, offline), this only opens it.
                    action: KormiAccess.canCheckIn
                        ? SizedBox(
                            width: double.infinity,
                            child: FilledButton.icon(
                              style: FilledButton.styleFrom(
                                backgroundColor: Colors.white,
                                foregroundColor: KormiColors.inkStrong,
                                shape: const StadiumBorder(),
                                minimumSize: const Size.fromHeight(48),
                              ),
                              onPressed: () => Navigator.push(
                                context,
                                dynamicRoute(context, const DashboardPage()),
                              ),
                              icon: const Icon(Icons.fingerprint_rounded),
                              label: const Text('Check in / out'),
                            ),
                          )
                        : null,
                  ),
                  // Who is where right now, after the design the owner chose.
                  // AI: what deserves attention today, and odd attendance.
                  // Both hide themselves when the AI cannot run.
                  if (!widget.isTest) ...[
                    AiInsightsCard(
                      onLink: (link) {
                        if (link == 'expenses') {
                          Navigator.push(
                            context,
                            MaterialPageRoute(
                              builder: (_) =>
                                  const ExpensesPage(tab: 'to_approve'),
                            ),
                          );
                        }
                      },
                    ),
                    const AiAnomaliesCard(),
                  ],
                  const SizedBox(height: KormiSpace.md),
                  const TeamStatusBoard(),
                  if (total > 0) ...[
                    const SizedBox(height: KormiSpace.md),
                    Container(
                      padding: const EdgeInsets.all(KormiSpace.md),
                      decoration: BoxDecoration(
                        color: Theme.of(context).colorScheme.surface,
                        borderRadius: KormiRadius.allLg,
                        border: Border.all(
                          color: Theme.of(context).colorScheme.outlineVariant,
                        ),
                      ),
                      child: KormiMeter(
                        label: 'Attendance today',
                        value: present / total,
                        valueLabel: '$present of $total in',
                      ),
                    ),
                  ],
                  const SizedBox(height: KormiSpace.lg),
                  const KormiSectionHeader(title: 'Team at a glance'),
                  KormiTileGrid(
                    wide: wide,
                    children: [
                      KormiStatTile(
                        icon: Icons.groups_rounded,
                        value: '$total',
                        label: 'Employees',
                        caption: 'Open the team',
                        tone: KormiColors.info,
                        // Team left the bottom bar for Chat; it lives here now.
                        onTap: KormiAccess.usesPortalPlane
                            // External managers: their team, read only.
                            ? () => Navigator.push(
                                context,
                                MaterialPageRoute(
                                  builder: (_) => Scaffold(
                                    appBar: AppBar(title: const Text('Team')),
                                    body: const PortalTeamPage(),
                                  ),
                                ),
                              )
                            : KormiAccess.canManageEmployees
                            ? () => Navigator.push(
                                context,
                                MaterialPageRoute(
                                  builder: (_) => Scaffold(
                                    appBar: AppBar(title: const Text('Team')),
                                    body: ManagerEmployeesPage(),
                                  ),
                                ),
                              )
                            : null,
                      ),
                      KormiStatTile(
                        icon: Icons.fact_check_rounded,
                        value: '${overview.leaveRequests}',
                        label: 'Approvals',
                        caption: KormiAccess.usesPortalPlane
                            ? 'Waiting in your team'
                            : 'Waiting for you',
                        tone: KormiColors.brand,
                      ),
                      KormiStatTile(
                        icon: Icons.mark_email_unread_rounded,
                        value: '${report.newLeaveRequestsForToday}',
                        label: 'New requests',
                        caption: 'Arrived today',
                        tone: KormiColors.warning,
                      ),
                      KormiStatTile(
                        icon: Icons.running_with_errors_rounded,
                        value: '${report.lateCheckIns}',
                        label: 'Late check-ins',
                        caption: 'So far today',
                        tone: KormiColors.danger,
                      ),
                    ],
                  ),
                  // Expenses and Odoo Approvals: what waits for this person,
                  // and the company's numbers for the people Odoo lets see them.
                  if (!widget.isTest)
                    WorkRequestsSection(key: _requests, wide: wide),
                  const SizedBox(height: KormiSpace.lg),
                  const KormiSectionHeader(title: 'From your Odoo'),
                  const KormiInsightRow(
                    icon: Icons.receipt_long_rounded,
                    tone: KormiColors.odoo,
                    title: 'Payroll',
                    subtitle: 'Payslips are issued and kept in Odoo',
                    trailing: KormiOdooTag(),
                  ),
                ],
              ),
            );
          },
        ),
      ),
    );
  }
}

class _Avatar extends StatelessWidget {
  const _Avatar({required this.provider});

  final ManagerDashboardProvider provider;

  @override
  Widget build(BuildContext context) {
    final bytes = provider.userImageBytes;
    return Container(
      padding: const EdgeInsets.all(2),
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        border: Border.all(color: Colors.white.withValues(alpha: 0.24)),
      ),
      child: CircleAvatar(
        radius: 22,
        backgroundColor: Colors.white.withValues(alpha: 0.12),
        foregroundColor: Colors.white,
        backgroundImage: bytes != null && bytes.isNotEmpty
            ? MemoryImage(bytes)
            : null,
        child: bytes == null || bytes.isEmpty
            ? const Icon(Icons.person_outline_rounded)
            : null,
      ),
    );
  }
}

/// The manager's own day in one line under the greeting.
String _mySubtitle(TodayAttendance? me) {
  if (me == null) return 'See how your team is doing. Keep the day moving.';
  final inAt = me.firstCheckInText;
  if (inAt == null) return 'You have not checked in today.';
  final late = me.late?.verdict;
  final lateText = late != null && me.late!.isLate ? ' · $late' : '';
  if (me.checkedIn) return 'You checked in at $inAt$lateText.';
  final outAt = me.lastCheckOutText;
  return outAt == null
      ? 'You checked in at $inAt$lateText.'
      : 'You were in $inAt – $outAt$lateText.';
}
