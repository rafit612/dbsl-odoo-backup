import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/services/odoo_session_manager.dart';
import 'about_data.dart';

/// A soft reminder about the attendance suites (ZKTeco, Hikvision, or both together) for companies that have
/// none of them installed. Only for Odoo administrators and HR managers; never for employees.
///
/// Rhythm: the first time a week after the app was first opened here, then once a week. "Not now" waits a week,
/// "Ignore for 2 weeks" waits two. Kept per server, database and user. Silent whenever the app cannot tell
/// what is installed (offline, no rights to read the module list): unknown is never "missing".
class AttendanceSuiteNudge {
  AttendanceSuiteNudge._();

  static const _suites = [
    'dotbd_hr_zk_attendance_suite',
    'dotbd_hr_hikvision_attendance_suite',
    'dotbd_hr_zkteco_hikvision',
  ];
  static const _week = Duration(days: 7);
  static bool _shownThisRun = false;

  /// Test builds only (`--dart-define=KORMI_NUDGE_TEST=true`): no first-week wait, so the dialog can be checked.
  static const _test = bool.fromEnvironment('KORMI_NUDGE_TEST');

  static Future<void> maybeShow(BuildContext context) async {
    if (_shownThisRun) return;
    try {
      final session = await OdooSessionManager.getCurrentSession();
      if (session == null) return;
      final key =
          'kormi_suite_nudge_next|${session.serverUrl}|${session.database}|${session.userId}';
      final prefs = await SharedPreferences.getInstance();
      final now = DateTime.now();
      final next = prefs.getInt(key);
      if (next == null && !_test) {
        // First time here: give the company a week with the app before the first reminder.
        await prefs.setInt(key, now.add(_week).millisecondsSinceEpoch);
        return;
      }
      if (next != null && now.millisecondsSinceEpoch < next && !_test) return;
      final admin =
          await OdooSessionManager.hasGroup('base.group_system') ||
          await OdooSessionManager.hasGroup('hr.group_hr_manager');
      if (!admin) return;
      for (final id in _suites) {
        final missing = await kormiModuleMissing(id);
        if (missing != true) return; // installed, or cannot tell: no reminder
      }
      if (!context.mounted) return;
      _shownThisRun = true;
      final wait = await showDialog<Duration>(
        context: context,
        builder: (c) => _NudgeDialog(
          onOpen: (url) =>
              launchUrl(Uri.parse(url), mode: LaunchMode.externalApplication),
        ),
      );
      await prefs.setInt(key, now.add(wait ?? _week).millisecondsSinceEpoch);
    } catch (_) {
      // A reminder must never get in the way.
    }
  }
}

class _NudgeDialog extends StatelessWidget {
  const _NudgeDialog({required this.onOpen});
  final void Function(String url) onOpen;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final suites = kormiModules
        .where((m) => AttendanceSuiteNudge._suites.contains(m.id))
        .toList();
    return AlertDialog(
      icon: const Icon(Icons.fingerprint_rounded),
      title: const Text('Attendance devices in kormiDotHRM'),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'Your Odoo has none of our attendance suites yet. With one installed, kormiDotHRM also shows the '
              'attendance dashboard, punch review, Excel reports and the device screens on the phone.',
            ),
            const SizedBox(height: 12),
            for (final m in suites)
              Padding(
                padding: const EdgeInsets.only(bottom: 6),
                child: InkWell(
                  onTap: () => onOpen(m.url),
                  child: Row(
                    children: [
                      Icon(
                        Icons.open_in_new_rounded,
                        size: 16,
                        color: theme.colorScheme.primary,
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          m.name,
                          style: theme.textTheme.bodyMedium?.copyWith(
                            color: theme.colorScheme.primary,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            const SizedBox(height: 4),
            Text(
              'Only admins and HR managers see this reminder, about once a week.',
              style: theme.textTheme.bodySmall,
            ),
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context, const Duration(days: 14)),
          child: const Text('Ignore for 2 weeks'),
        ),
        TextButton(
          onPressed: () => Navigator.pop(context, const Duration(days: 7)),
          child: const Text('Not now'),
        ),
        FilledButton(
          onPressed: () {
            onOpen(
              'https://apps.odoo.com/apps/modules/browse?author=Dot%20BD%20Solutions%20Limited',
            );
            Navigator.pop(context, const Duration(days: 7));
          },
          child: const Text('See the modules'),
        ),
      ],
    );
  }
}
