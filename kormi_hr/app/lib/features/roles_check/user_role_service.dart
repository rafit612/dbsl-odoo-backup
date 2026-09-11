import 'package:kormi_hr/core/services/odoo_session_manager.dart';
import 'package:kormi_hr/features/roles_check/role_check_provider.dart';

class UserRoleService {
  /// Used only on a server without the Kormi module (the module reports the
  /// same thing in `/capabilities`). Attendance and Time Off officers manage a
  /// team too; before, only HR Officers reached the manager screens.
  static const _teamGroups = [
    'hr_attendance.group_hr_attendance_officer',
    'hr_attendance.group_hr_attendance_user',
    'hr_attendance.group_hr_attendance_manager',
    'hr_holidays.group_hr_holidays_responsible',
    'hr_holidays.group_hr_holidays_user',
    'hr_holidays.group_hr_holidays_manager',
  ];

  static Future<bool> _hasAnyGroup(int uid, List<String> xmlIds) async {
    for (final xmlId in xmlIds) {
      try {
        final has = await OdooSessionManager.callKwWithCompany({
          'model': 'res.users',
          'method': 'has_group',
          'args': [uid, xmlId],
          'kwargs': {},
        });
        if (has == true) return true;
      } catch (_) {
        // A group missing on this Odoo version is simply "not a member".
      }
    }
    return false;
  }

  ///fetching the user Role from odoo
  static Future<UserRole> getUserRole() async {
    try {
      final session = await OdooSessionManager.getCurrentSession();

      if (session?.userId == null) {
        return UserRole.officer;
      }

      final uid = session!.userId;
      final client = await OdooSessionManager.getClient();
      final String serverVersionString = client!.sessionId!.serverVersion;
      final int majorVersion = int.parse(serverVersionString.split('.').first);

      if (majorVersion >= 18) {
        final isHrManager = await OdooSessionManager.callKwWithCompany({
          'model': 'res.users',
          'method': 'has_group',
          'args': [uid, 'hr.group_hr_manager'],
          'kwargs': {},
        });

        final isHrOfficer = await OdooSessionManager.callKwWithCompany({
          'model': 'res.users',
          'method': 'has_group',
          'args': [uid, 'hr.group_hr_user'],
          'kwargs': {},
        });

        if (isHrManager == true ||
            isHrOfficer == true ||
            await _hasAnyGroup(uid, _teamGroups)) {
          return UserRole.administrator;
        }

        return UserRole.officer;
      } else {
        final isHrManager = await OdooSessionManager.callKwWithCompany({
          'model': 'res.users',
          'method': 'has_group',
          'args': ['hr.group_hr_manager'],
          'kwargs': {},
        });

        final isHrOfficer = await OdooSessionManager.callKwWithCompany({
          'model': 'res.users',
          'method': 'has_group',
          'args': ['hr.group_hr_user'],
          'kwargs': {},
        });
        if (isHrManager || isHrOfficer) {
          return UserRole.administrator;
        }
        return UserRole.officer;
      }
    } catch (e, stack) {
      return UserRole.officer;
    }
  }
}
