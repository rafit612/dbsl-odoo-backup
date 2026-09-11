import 'package:kormi_hr/core/offline/offline_queue.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../core/api/kormi_plane.dart';
import '../core/design/kormi_tokens.dart';
import '../features/employee/dashboard/provider/dashboard_provider.dart';

class WidgetCheckInCard extends StatelessWidget {
  const WidgetCheckInCard({
    super.key,
    required this.isDarkTheme,
    required this.text,
    required this.subtext,
    required this.color,
  });
  final bool isDarkTheme;
  final String text, subtext;
  final Color color;
  @override
  Widget build(BuildContext context) => Consumer<DashboardProvider>(
    builder: (context, provider, _) {
      final theme = Theme.of(context);
      final checkedIn = provider.isAttendanceCheckedIn;
      final permitted = KormiAccess.canCheckIn;
      final hours = provider.workedHoursTillNow;
      final minutes = (hours * 60).floor();
      return Card(
        child: Padding(
          padding: const EdgeInsets.all(22),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: theme.colorScheme.secondaryContainer,
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Icon(
                      Icons.schedule_rounded,
                      color: theme.colorScheme.onSecondaryContainer,
                      size: 22,
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          checkedIn
                              ? 'You’re checked in'
                              : 'Ready for your day',
                          style: theme.textTheme.titleMedium,
                        ),
                        Text(
                          checkedIn
                              ? 'Started at ${provider.checkInn ?? subtext}'
                              : 'Check in when you start working',
                          style: theme.textTheme.bodySmall,
                        ),
                      ],
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 22),
              Text(
                checkedIn
                    ? '${(minutes ~/ 60).toString().padLeft(2, '0')} : ${(minutes % 60).toString().padLeft(2, '0')}'
                    : provider.currentTime,
                style: theme.textTheme.headlineLarge?.copyWith(
                  fontSize: 38,
                  fontFeatures: const [FontFeature.tabularFigures()],
                ),
              ),
              const SizedBox(height: 5),
              Text(
                checkedIn ? 'HOURS  :  MINUTES' : 'YOUR LOCAL TIME',
                style: theme.textTheme.bodySmall?.copyWith(
                  fontSize: 10,
                  letterSpacing: 1.5,
                ),
              ),
              // Punches recorded without internet, not yet in Odoo.
              ValueListenableBuilder(
                valueListenable: OfflineQueue.instance.pending,
                builder: (context, _, __) {
                  final waiting = OfflineQueue.instance.pendingPunches;
                  if (waiting == 0) return const SizedBox(height: 22);
                  return Padding(
                    padding: const EdgeInsets.symmetric(vertical: 10),
                    child: Row(
                      children: [
                        const Icon(Icons.cloud_upload_outlined, size: 18, color: KormiColors.warning),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            waiting == 1
                                ? 'Saved offline · waiting to sync'
                                : '$waiting punches saved offline · waiting to sync',
                            style: theme.textTheme.bodySmall?.copyWith(fontWeight: FontWeight.w600),
                          ),
                        ),
                      ],
                    ),
                  );
                },
              ),
              if (!permitted)
                const Text(
                  'Mobile check-in is not enabled for your account. Contact HR for access.',
                )
              else
                SizedBox(
                  width: double.infinity,
                  child: FilledButton.icon(
                    style: FilledButton.styleFrom(
                      backgroundColor: checkedIn
                          ? KormiColors.inkStrong
                          : KormiColors.success,
                      foregroundColor: Colors.white,
                    ),
                    onPressed: provider.isCheckInOutLoading
                        ? null
                        : () => checkedIn
                              ? provider.performCheckOut(context: context)
                              : provider.performCheckIn(context: context),
                    icon: provider.isCheckInOutLoading
                        ? const SizedBox.square(
                            dimension: 18,
                            child: CircularProgressIndicator(
                              strokeWidth: 2,
                              color: Colors.white,
                            ),
                          )
                        : Icon(
                            checkedIn
                                ? Icons.logout_rounded
                                : Icons.login_rounded,
                            size: 20,
                          ),
                    label: Text(
                      provider.isCheckInOutLoading
                          ? 'Updating attendance…'
                          : checkedIn
                          ? 'Check out'
                          : 'Check in',
                    ),
                  ),
                ),
              if (KormiAccess.usesPortalPlane && permitted) ...[
                const SizedBox(height: 12),
                Text(
                  'Location is checked when you record attendance.',
                  style: theme.textTheme.bodySmall,
                ),
              ],
            ],
          ),
        ),
      );
    },
  );
}
