import 'package:material_ui/material_ui.dart';
import 'package:geolocator/geolocator.dart';

/// Gets location ready before an attendance action, asking the person instead
/// of failing: if location is switched off it offers to open the location
/// settings and waits for it to come on, then lets the check-in continue on
/// its own; if the permission is blocked it offers the app settings.
class LocationGate {
  LocationGate._();

  static const _waitForSwitch = Duration(seconds: 60);

  /// True when a location fix can be taken now.
  static Future<bool> ensure(BuildContext context) async {
    if (!await Geolocator.isLocationServiceEnabled()) {
      if (!context.mounted) return false;
      final turnOn = await _ask(
        context,
        icon: Icons.location_off_rounded,
        title: 'Turn on location',
        body:
            'Attendance records where you check in or out. Turn on location '
            'to continue.',
        action: 'Turn on',
      );
      if (!turnOn) return false;
      await Geolocator.openLocationSettings();
      // The settings screen returns without a result, so watch for the
      // switch; the check-in carries on by itself as soon as it is on.
      final until = DateTime.now().add(_waitForSwitch);
      while (DateTime.now().isBefore(until) &&
          !await Geolocator.isLocationServiceEnabled()) {
        await Future<void>.delayed(const Duration(seconds: 1));
      }
      if (!await Geolocator.isLocationServiceEnabled()) return false;
    }

    var permission = await Geolocator.checkPermission();
    if (permission == LocationPermission.denied) {
      permission = await Geolocator.requestPermission();
    }
    if (permission == LocationPermission.deniedForever) {
      if (!context.mounted) return false;
      final open = await _ask(
        context,
        icon: Icons.lock_outline_rounded,
        title: 'Allow location',
        body:
            'Location access is blocked for kormiDotHRM. Allow it in the app '
            'settings to record attendance with your location.',
        action: 'Open settings',
      );
      if (open) await Geolocator.openAppSettings();
      return false;
    }
    return permission == LocationPermission.whileInUse ||
        permission == LocationPermission.always;
  }

  /// For internal users, whose Odoo accepts a check-in without coordinates:
  /// asked only after they declined to turn location on.
  static Future<bool> confirmWithoutLocation(BuildContext context) async {
    if (!context.mounted) return false;
    return _ask(
      context,
      icon: Icons.location_disabled_rounded,
      title: 'Continue without location?',
      body: 'Your attendance will be recorded without a location.',
      action: 'Continue',
    );
  }

  static Future<bool> _ask(
    BuildContext context, {
    required IconData icon,
    required String title,
    required String body,
    required String action,
  }) async {
    final answer = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        icon: Icon(icon),
        title: Text(title),
        content: Text(body),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: const Text('Not now'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(dialogContext).pop(true),
            child: Text(action),
          ),
        ],
      ),
    );
    return answer ?? false;
  }
}
