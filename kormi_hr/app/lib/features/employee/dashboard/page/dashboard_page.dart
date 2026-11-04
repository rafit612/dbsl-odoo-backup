import 'dart:typed_data';

import 'package:material_ui/material_ui.dart';
import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:kormi_hr/core/design/kormi_type.dart';
import 'package:kormi_hr/core/design/kormi_ui.dart';
import 'package:kormi_hr/core/design/kormi_widgets.dart';
import 'package:kormi_hr/widgets/shimmer_widgets/shimmer_dashboard.dart';
import 'package:provider/provider.dart';

import '../../../expenses/work_requests_section.dart';
import '../../../ai/ai_features.dart';
import '../../../workforce/live_workdays.dart';
import '../model/today_attendance.dart';
import '../provider/dashboard_provider.dart';

/// My day: the clock state first, because that is the one thing an employee
/// opens the app to check, then balances and recent activity.
class DashboardPage extends StatefulWidget {
  final bool isTest;
  const DashboardPage({super.key, this.isTest = false});

  @override
  State<DashboardPage> createState() => _DashboardPageState();
}

class _DashboardPageState extends State<DashboardPage> {
  final _requests = GlobalKey<WorkRequestsSectionState>();

  Future<void> _onRefresh() async {
    _requests.currentState?.reload();
    await context.read<DashboardProvider>().refreshDashboard(isRefresh: true);
  }

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      await context.read<DashboardProvider>().refreshDashboard();
    });
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    // A tab in the employee app, but pushed from Overview and More for a
    // manager — and then it needs a way back.
    final pushed = Navigator.of(context).canPop();
    return Scaffold(
      appBar: pushed
          ? AppBar(
              title: const Text('My day'),
              surfaceTintColor: Colors.transparent,
            )
          : null,
      // The HR assistant floats over the home page (not when pushed as
      // "My day" from a manager's screen).
      body: AiFloatingBubble(
        enabled: !pushed,
        child: Consumer<DashboardProvider>(
          builder: (context, provider, _) {
            final isDarkTheme = Theme.of(context).brightness == Brightness.dark;
            if (provider.isDashboardLoading ||
                provider.isDashboardNewDataLoading == false) {
              return Padding(
                padding: const EdgeInsets.symmetric(horizontal: KormiSpace.md),
                child: DashboardShimmer(isDarkTheme: isDarkTheme),
              );
            }
            final data = provider.dashboard;
            final today = provider.todayAttendance;
            final checkedIn =
                today?.checkedIn ?? provider.isAttendanceCheckedIn;
            final wide = MediaQuery.sizeOf(context).width >= 800;

            return RefreshIndicator(
              onRefresh: _onRefresh,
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
                  if (provider.loadError != null) ...[
                    MaterialBanner(
                      content: Text(provider.loadError!),
                      actions: [
                        TextButton(
                          onPressed: _onRefresh,
                          child: const Text('Retry'),
                        ),
                      ],
                    ),
                    const SizedBox(height: KormiSpace.sm),
                  ],
                  KormiHeroPanel(
                    label: 'My day',
                    title: 'Good ${data.greetings}, ${data.userName}',
                    subtitle: 'A clear view of your time, leave and activity.',
                    trailing: _Avatar(bytes: provider.userImageBytes),
                    stats: [
                      KormiHeroStat(
                        value: checkedIn ? 'In' : 'Out',
                        label: checkedIn
                            ? (today?.firstCheckInText ??
                                  provider.checkInn ??
                                  'Checked in')
                            : (today?.lastCheckOutText != null
                                  ? 'Left ${today!.lastCheckOutText}'
                                  : 'Not checked in'),
                        tone: checkedIn
                            ? KormiColors.accent
                            : KormiColors.brandLift,
                      ),
                      KormiHeroStat(
                        value: data.leaveBalance.toStringAsFixed(0),
                        label: 'Leave days',
                      ),
                      KormiHeroStat(
                        value: '${data.leaveRequestCount}',
                        label: 'Requests',
                      ),
                    ],
                  ),
                  const SizedBox(height: KormiSpace.md),
                  _ClockCard(
                    checkedIn: checkedIn,
                    today: today,
                    busy: provider.isCheckInOutLoading,
                    fallbackTime: provider.currentTime,
                    onPressed: () => checkedIn
                        ? provider.performCheckOut(context: context)
                        : provider.performCheckIn(context: context),
                  ),
                  if (!widget.isTest) ...[
                    const SizedBox(height: KormiSpace.sm),
                    const LiveWorkdays(),
                    // The same brief Kormi AI posts in Discuss each morning.
                    const AiDailyBriefCard(),
                  ],
                  const SizedBox(height: KormiSpace.lg),
                  const KormiSectionHeader(title: 'At a glance'),
                  KormiTileGrid(
                    wide: wide,
                    children: [
                      KormiStatTile(
                        icon: Icons.timelapse_rounded,
                        value: data.yesterdayWorkingHours.toStringAsFixed(1),
                        label: 'Hours',
                        caption: 'Worked yesterday',
                        tone: KormiColors.info,
                      ),
                      KormiStatTile(
                        icon: Icons.event_available_rounded,
                        value: data.leaveBalance.toStringAsFixed(0),
                        label: 'Leave left',
                        caption: 'Days in balance',
                        tone: KormiColors.success,
                      ),
                      KormiStatTile(
                        icon: Icons.pending_actions_rounded,
                        value: '${data.leaveRequestCount}',
                        label: 'Requests',
                        caption: 'Yours, this year',
                        tone: KormiColors.warning,
                      ),
                      // A public holiday and a time-off request both used to
                      // read "Next leave · Upcoming time off"; now it says
                      // which, and what it is called.
                      KormiStatTile(
                        icon: today?.nextOff?.isHoliday == true
                            ? Icons.celebration_rounded
                            : Icons.flight_takeoff_rounded,
                        value:
                            today?.nextOff?.dateText ??
                            data.nextLeaveDate ??
                            '—',
                        label: today?.nextOff?.kindText ?? 'Next day off',
                        caption: today?.nextOff != null
                            ? today!.nextOff!.name
                            : (data.nextLeaveDate == null
                                  ? 'Nothing coming up'
                                  : 'Upcoming time off'),
                        tone: today?.nextOff?.isHoliday == true
                            ? KormiColors.accent
                            : KormiColors.brand,
                      ),
                    ],
                  ),
                  if (!widget.isTest)
                    WorkRequestsSection(key: _requests, wide: wide),
                  const SizedBox(height: KormiSpace.lg),
                  const KormiSectionHeader(title: 'Recent activity'),
                  KormiInsightRow(
                    icon: Icons.event_note_rounded,
                    tone: data.hasRecentLeave
                        ? KormiColors.brand
                        : KormiColors.inkMuted,
                    title: data.recentLeaveTitle,
                    subtitle: data.recentLeaveSubtitle,
                    trailing: data.hasRecentLeave
                        ? KormiStatusPill(
                            label: provider.getLeaveStatusText(data.stateText),
                            tone: _leaveTone(data.stateText),
                          )
                        : null,
                  ),
                  const SizedBox(height: KormiSpace.xs),
                  const KormiInsightRow(
                    icon: Icons.receipt_long_rounded,
                    tone: KormiColors.info,
                    title: 'Payslips',
                    subtitle: 'Issued and stored in your Odoo',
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

  /// Odoo's leave states, mapped to the four tones the pill knows.
  KormiTone _leaveTone(String state) => switch (state) {
    'validate' || 'validate1' => KormiTone.success,
    'refuse' => KormiTone.danger,
    'confirm' => KormiTone.warning,
    _ => KormiTone.neutral,
  };
}

class _Avatar extends StatelessWidget {
  const _Avatar({required this.bytes});

  final Uint8List? bytes;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(2),
    decoration: BoxDecoration(
      shape: BoxShape.circle,
      border: Border.all(color: Colors.white.withValues(alpha: 0.24)),
    ),
    child: CircleAvatar(
      radius: 22,
      backgroundColor: Colors.white.withValues(alpha: 0.12),
      foregroundColor: Colors.white,
      backgroundImage: bytes != null && bytes!.isNotEmpty
          ? MemoryImage(bytes!)
          : null,
      child: bytes == null || bytes!.isEmpty
          ? const Icon(Icons.person_outline_rounded)
          : null,
    ),
  );
}

/// Clock state, today's times, lateness and the button that changes it.
///
/// The redesign had turned this into a status line with nothing to press:
/// the check-in button lived only on My attendance, and the times of the day
/// were nowhere.
class _ClockCard extends StatelessWidget {
  const _ClockCard({
    required this.checkedIn,
    required this.today,
    required this.busy,
    required this.fallbackTime,
    required this.onPressed,
  });

  final bool checkedIn;
  final TodayAttendance? today;
  final bool busy;
  final String fallbackTime;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final late = today?.late;
    final verdict = late?.verdict;
    final tone = checkedIn ? KormiColors.success : KormiColors.inkMuted;

    return Container(
      padding: const EdgeInsets.all(KormiSpace.md),
      decoration: BoxDecoration(
        color: scheme.surface,
        borderRadius: KormiRadius.allLg,
        border: Border.all(color: scheme.outlineVariant),
        boxShadow: KormiShadow.subtle,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Container(
                width: 44,
                height: 44,
                decoration: BoxDecoration(
                  color: tone.withValues(alpha: 0.12),
                  borderRadius: KormiRadius.allMd,
                ),
                child: Icon(
                  checkedIn
                      ? Icons.fingerprint_rounded
                      : Icons.schedule_rounded,
                  color: tone,
                ),
              ),
              const SizedBox(width: KormiSpace.sm),
              Expanded(
                child: Text(
                  checkedIn
                      ? 'On the clock'
                      : (today?.lastCheckOutText != null
                            ? 'Done for today'
                            : 'Ready for your day'),
                  style: KormiType.bodyStrong(color: scheme.onSurface),
                ),
              ),
              if (verdict != null)
                KormiStatusPill(
                  label: verdict,
                  tone: late!.isLate ? KormiTone.warning : KormiTone.success,
                ),
            ],
          ),
          const SizedBox(height: KormiSpace.sm),
          Row(
            children: [
              Expanded(
                child: _TimeCell(
                  label: 'Check in',
                  value: today?.firstCheckInText ?? '—',
                ),
              ),
              Expanded(
                child: _TimeCell(
                  label: 'Check out',
                  value:
                      today?.lastCheckOutText ?? (checkedIn ? 'Working' : '—'),
                ),
              ),
              Expanded(
                child: _TimeCell(
                  label: 'Today',
                  value: today == null
                      ? fallbackTime
                      : '${today!.hoursToday.toStringAsFixed(1)} h',
                ),
              ),
            ],
          ),
          if (late != null) ...[
            const SizedBox(height: KormiSpace.xs),
            Text(
              late.rule,
              style: KormiType.caption(color: scheme.onSurfaceVariant),
            ),
          ],
          const SizedBox(height: KormiSpace.sm),
          KormiButton(
            label: checkedIn ? 'Check out' : 'Check in',
            icon: checkedIn ? Icons.logout_rounded : Icons.login_rounded,
            busy: busy,
            onPressed: busy ? null : onPressed,
          ),
        ],
      ),
    );
  }
}

class _TimeCell extends StatelessWidget {
  const _TimeCell({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: KormiType.caption(color: scheme.onSurfaceVariant)),
        const SizedBox(height: 2),
        Text(value, style: KormiType.bodyStrong(color: scheme.onSurface)),
      ],
    );
  }
}
