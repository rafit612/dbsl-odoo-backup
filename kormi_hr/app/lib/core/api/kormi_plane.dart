import 'package:flutter/foundation.dart';

import 'kormi_api.dart';

/// Which access plane the signed-in user is on, and what they may do.
///
/// Detected from the server once per session, never inferred from the login
/// form or from group membership guessed on the client. One login screen
/// serves everyone; this is the thing that answers "and now what?".
enum KormiPlane {
  /// A licensed internal user. Ordinary ORM access — the app's existing
  /// call_kw services work as they always have.
  internal,

  /// An unlicensed portal user. No ACL on HR models at all, so data has to
  /// come through the grant-checked endpoints instead.
  portal,

  /// Not determined yet, or this server has no kormiDotHRM backend installed. Treated
  /// as internal so that a server without the module behaves exactly as the
  /// app did before it existed.
  unknown,
}

/// Session-wide answer to "who is this and what can they do".
///
/// Deliberately static: `callKwWithCompany` is a static method deep in the
/// data layer and has no BuildContext to read a provider from. Detection
/// happens once after login; every later read is free.
class KormiAccess {
  const KormiAccess._();

  static KormiPlane _plane = KormiPlane.unknown;
  static Map<String, Object?> _grant = const {};
  static Map<String, Object?> _config = const {};
  static Map<String, Object?> _access = const {};
  static Map<String, Object?> _features = const {};

  /// Newer Odoo features this server has (see the backend's odoo_features).
  static Map<String, Object?> _odooFeatures = const {};

  /// Odoo 20 with "Take Pictures on Check-In" on: check-ins carry a photo.
  static bool get checkinPhoto => _odooFeatures['checkin_photo'] == true;
  static bool _detected = false;
  static int? _detectedUid;

  static KormiPlane get plane => _plane;
  static bool get detected => _detected;

  /// Detect unless this exact user was already answered for.
  ///
  /// Signing in as someone else without killing the app used to keep the
  /// previous answer: after a portal user with no grant, an administrator was
  /// put on the portal shell ("Team access needed", 2 tabs). The plane now
  /// belongs to a user id, not to the process.
  static Future<void> ensureDetectedFor(int? uid) async {
    if (_detected && _detectedUid == uid) return;
    await detect();
    _detectedUid = uid;
  }

  /// True when data must go through the Kormi endpoints rather than call_kw.
  static bool get usesPortalPlane => _plane == KormiPlane.portal;

  static bool get hasGrant => _grant['present'] == true;

  // ── Permissions, straight from the grant HR configured ─────────────────
  static bool get canViewAttendance => _flag('can_view_attendance');
  static bool get canEditAttendance => _flag('can_edit_attendance');
  static bool get canCheckIn => _flag('can_checkin_mobile');
  static bool get canViewTeam => _flag('can_view_team');
  static bool get canRequestLeave => _flag('can_request_leave');
  static bool get canApproveLeave => _flag('can_approve_leave');
  static bool get canViewPayroll => _flag('can_view_payroll');

  /// An external (portal) manager whose grant shows the team's time off:
  /// they get the manager Time off page, read only.
  static bool get canViewTeamLeave =>
      _plane == KormiPlane.portal && _grant['can_view_leave'] == true;

  /// Time-off statistics on Approvals: a portal manager grant, or an internal
  /// Time Off Officer / Responsible. Needs the Kormi module, so unlike other
  /// flags this is false when nothing answered.
  static bool get canViewLeaveStats => _plane == KormiPlane.portal
      ? _grant['can_view_leave_stats'] == true
      : _access['can_view_leave_stats'] == true;

  /// Other people's attendance. Portal: a manager grant's attendance right,
  /// within its scope. Internal: an attendance officer/manager group.
  static bool get canViewTeamAttendance => _plane == KormiPlane.portal
      ? canViewAttendance && isManager
      : _flag('can_view_team_attendance');

  /// Employee directory and employee create/edit. Odoo opens hr.employee to
  /// HR Officers only; the portal plane never creates employees.
  static bool get canManageEmployees =>
      _plane != KormiPlane.portal && _flag('can_manage_employees');

  /// Recruitment (optional Odoo app): internal users in Odoo's Interviewer,
  /// Officer or Manager groups. Needs the Kormi module — without it there are
  /// no endpoints, so unlike other flags this is false when nothing answered.
  static bool get canViewRecruitment =>
      _plane != KormiPlane.portal && _access['can_view_recruitment'] == true;
  static bool get canManageRecruitment =>
      _plane != KormiPlane.portal && _access['can_manage_recruitment'] == true;

  /// Expenses (Odoo app, Community). Internal users by their expense
  /// groups; portal managers only read, within their grant's scope ("View
  /// Scoped Expenses"). Approving follows Odoo's expense approver groups.
  static bool get canUseExpenses =>
      _plane != KormiPlane.portal && _access['can_use_expenses'] == true;
  static bool get canApproveExpenses =>
      _plane != KormiPlane.portal && _access['can_approve_expenses'] == true;
  static bool get canSeeAllExpenses => _plane == KormiPlane.portal
      ? _grant['can_view_expenses'] == true
      : _access['can_see_all_expenses'] == true;

  /// Only reading: a portal manager's window on the team's expenses.
  static bool get expensesReadOnly =>
      _plane == KormiPlane.portal && _grant['can_view_expenses'] == true;

  /// Any expense screen at all.
  static bool get canOpenExpenses =>
      canUseExpenses || canApproveExpenses || canSeeAllExpenses;

  /// Odoo Approvals (Enterprise app): internal users; portal managers read
  /// their scope's requests ("View Scoped Approval Requests").
  static bool get canUseApprovals =>
      _plane != KormiPlane.portal && _access['can_use_approvals'] == true;
  static bool get approvalsReadOnly =>
      _plane == KormiPlane.portal && _grant['can_view_approvals'] == true;
  static bool get canOpenApprovals => canUseApprovals || approvalsReadOnly;
  static bool get canReviewApprovals =>
      _plane != KormiPlane.portal && _access['can_review_approvals'] == true;
  static bool get isApprovalOfficer =>
      _plane != KormiPlane.portal && _access['is_approval_officer'] == true;

  /// True when the server reported what this internal user's groups allow.
  /// False on a plain Odoo without the Kormi module.
  static bool get hasInternalAccess => _access.isNotEmpty;

  /// 'employee' | 'manager_read' | 'manager_write'
  static String? get role => _grant['role'] as String?;
  static bool get isManager => _plane == KormiPlane.portal
      ? _grant['is_manager'] == true
      : _flag('is_manager');

  static int? get employeeId {
    final value = _grant['employee_id'];
    return value is int ? value : null;
  }

  /// Which payroll this database has, as the server decided it:
  /// 'native' (Odoo's own, Enterprise), 'dotbd' (the attendance suites'
  /// Community payroll) or null for none. Nothing payroll is drawn on null.
  static String? get payrollBackend {
    final value = _features['payroll'];
    return value is String && value.isNotEmpty ? value : null;
  }

  /// Timesheets app installed and allowed by the Kormi settings.
  static bool get hasTimesheets => _features['timesheets'] == true;

  /// Per-leave-type balance cards (allocated / approved / pending / available).
  static bool get hasLeaveBalance => _features['leave_balance'] == true;

  static bool get geofenceEnforced => _config['geofence_enforced'] == true;
  static bool get mobileCheckinEnabled =>
      _config['mobile_checkin_enabled'] == true;

  /// Portal: the grant HR configured. Internal: what the user's own Odoo
  /// groups allow, as `/capabilities` reports it — so an Attendance Officer
  /// gets team attendance and a Time Off Officer gets approvals, and nobody
  /// is shown a tab Odoo would refuse. A server without the Kormi module
  /// reports nothing; then every capability reads true, as before, and
  /// Odoo's ACLs remain the real limit.
  static bool _flag(String key) {
    if (_plane == KormiPlane.portal) return _grant[key] == true;
    if (_access.isEmpty) return true;
    return _access[key] == true;
  }

  /// Ask the server. Call once after a successful login.
  ///
  /// A server without `dotbd_kormi_hr` answers with `endpoint_missing`, and
  /// that is not an error condition — it means "this is a plain Odoo", so the
  /// app falls back to exactly its previous behaviour.
  static Future<KormiPlane> detect() async {
    final result = await KormiApi.capabilities();
    if (!result.ok) {
      _plane = KormiPlane.unknown;
      _grant = const {};
      _config = const {};
      _access = const {};
      _features = const {};
      _detected = true;
      debugPrint(
        'kormi: no backend plane (${result.error}); '
        'using the internal data path',
      );
      return _plane;
    }

    final data = result.data;
    _plane = data['plane'] == 'portal'
        ? KormiPlane.portal
        : KormiPlane.internal;
    final grant = data['grant'];
    _grant = grant is Map ? Map<String, Object?>.from(grant) : const {};
    final config = data['config'];
    _config = config is Map ? Map<String, Object?>.from(config) : const {};
    final access = data['access'];
    _access = access is Map ? Map<String, Object?>.from(access) : const {};
    final features = data['features'];
    _features = features is Map
        ? Map<String, Object?>.from(features)
        : const {};
    final newer = data['odoo_features'];
    _odooFeatures = newer is Map ? Map<String, Object?>.from(newer) : const {};
    _detected = true;

    debugPrint('kormi: plane=${_plane.name} role=$role grant=$hasGrant');
    return _plane;
  }

  /// Forget everything on logout, so the next user is not judged by the
  /// previous one's permissions.
  static void reset() {
    _plane = KormiPlane.unknown;
    _grant = const {};
    _config = const {};
    _access = const {};
    _features = const {};
    _odooFeatures = const {};
    _detected = false;
    _detectedUid = null;
  }
}
