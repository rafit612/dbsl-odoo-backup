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

  static Future<bool> _hasAnyGroup(List<String> xmlIds) async {
    for (final xmlId in xmlIds) {
      if (await OdooSessionManager.hasGroup(xmlId)) return true;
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

      final isHrManager = await OdooSessionManager.hasGroup(
        'hr.group_hr_manager',
      );
      final isHrOfficer = await OdooSessionManager.hasGroup('hr.group_hr_user');

      if (isHrManager || isHrOfficer || await _hasAnyGroup(_teamGroups)) {
        return UserRole.administrator;
      }

      return UserRole.officer;
    } catch (e, stack) {
      return UserRole.officer;
    }
  }
}
