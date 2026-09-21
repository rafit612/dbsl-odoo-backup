import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:kormi_hr/core/design/kormi_type.dart';
import 'package:kormi_hr/core/design/kormi_ui.dart';
import 'package:kormi_hr/core/design/kormi_widgets.dart';
import 'package:kormi_hr/widgets/shimmer_widgets/shimmer_dashboard.dart';
import 'package:provider/provider.dart';

import '../../../review/services/review_service.dart';
import '../../../workforce/live_workdays.dart';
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
  Future<void> _onRefresh() async {
    await context.read<DashboardProvider>().refreshDashboard(isRefresh: true);
  }

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      await context.read<DashboardProvider>().refreshDashboard();
    });
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      await ReviewService().checkAndShowRating(context);
    });
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Scaffold(
      body: Consumer<DashboardProvider>(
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
          final checkedIn = provider.isAttendanceCheckedIn;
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
                          ? (provider.checkInn ?? 'Checked in')
                          : 'Not checked in',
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
                Container(
                  padding: const EdgeInsets.all(KormiSpace.md),
                  decoration: BoxDecoration(
                    color: scheme.surface,
                    borderRadius: KormiRadius.allLg,
                    border: Border.all(color: scheme.outlineVariant),
                    boxShadow: KormiShadow.subtle,
                  ),
                  child: Row(
                    children: [
                      Container(
                        width: 44,
                        height: 44,
                        decoration: BoxDecoration(
                          color:
                              (checkedIn
                                      ? KormiColors.success
                                      : KormiColors.inkMuted)
                                  .withValues(alpha: 0.12),
                          borderRadius: KormiRadius.allMd,
                        ),
                        child: Icon(
                          checkedIn
                              ? Icons.fingerprint_rounded
                              : Icons.schedule_rounded,
                          color: checkedIn
                              ? KormiColors.success
                              : KormiColors.inkMuted,
                        ),
                      ),
                      const SizedBox(width: KormiSpace.sm),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Text(
                              checkedIn ? 'Checked in' : 'Ready for your day',
                              style: KormiType.bodyStrong(
                                color: scheme.onSurface,
                              ),
                            ),
                            Text(
                              checkedIn
                                  ? 'Since ${provider.checkInn ?? ''}'
                                  : provider.currentTime,
                              style: KormiType.caption(
                                color: scheme.onSurfaceVariant,
                              ),
                            ),
                          ],
                        ),
                      ),
                      KormiStatusPill(
                        label: checkedIn ? 'On the clock' : 'Off the clock',
                        tone: checkedIn ? KormiTone.success : KormiTone.neutral,
                      ),
                    ],
                  ),
                ),
                if (!widget.isTest) ...[
                  const SizedBox(height: KormiSpace.sm),
                  const LiveWorkdays(),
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
                    KormiStatTile(
                      icon: Icons.flight_takeoff_rounded,
                      value: data.nextLeaveDate ?? '—',
                      label: 'Next leave',
                      caption: data.nextLeaveDate == null
                          ? 'Nothing booked'
                          : 'Upcoming time off',
                      tone: KormiColors.brand,
                    ),
                  ],
                ),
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
