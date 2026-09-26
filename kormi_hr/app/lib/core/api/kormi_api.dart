import '../services/offline_cache.dart';
import 'package:flutter/foundation.dart';
import '../services/odoo_session_manager.dart';

/// Thin wrapper over the `dotbd_kormi_hr` endpoints.
///
/// This deliberately owns no HTTP client, no cookie jar and no base URL: it
/// goes through [OdooSessionManager.safeCallRPC], which is the same client and
/// the same session the rest of the app already uses. That is what makes one
/// login work for both kinds of user — a portal user signs in on the normal
/// login screen at `/web/session/authenticate` (verified: they can), and the
/// session that produces reaches these routes unchanged. There is no second
/// login, and no token to hand out.
///
/// The envelope is `{success, data}` or `{success: false, error, message}`.
/// `error` is a stable code to branch on; `message` is for humans.
class KormiApi {
  const KormiApi._();

  static const _base = '/kormi/api/v1';

  /// Any kormi endpoint by path, for feature modules with their own wrapper
  /// (chat lives in features/chat/data/chat_api.dart).
  static Future<KormiResult> call(
    String path, [
    Map<String, Object?>? params,
  ]) => _call(path, params);

  static Future<KormiResult> _call(
    String path, [
    Map<String, Object?>? params,
  ]) async {
    try {
      final raw = await OdooSessionManager.safeCallRPC(
        '$_base$path',
        'call',
        params == null
            ? const <String, Object?>{}
            : Map<String, dynamic>.from(params),
      );
      if (raw is! Map) {
        return KormiResult.failure(
          'bad_response',
          'The server reply had no result payload.',
        );
      }
      final envelope = Map<String, Object?>.from(raw);
      if (envelope['success'] == true) {
        final data = envelope['data'];
        return KormiResult.success(
          data is Map ? Map<String, Object?>.from(data) : <String, Object?>{},
          message: envelope['message'] as String?,
        );
      }
      return KormiResult.failure(
        (envelope['error'] as String?) ?? 'unknown_error',
        envelope['message'] as String?,
        extra: envelope,
      );
    } catch (error) {
      // A 404 here means the backend module is absent or out of date, which is
      // a deployment fact worth saying plainly rather than a generic failure.
      final text = error.toString();
      if (text.contains('404')) {
        return KormiResult.failure(
          'endpoint_missing',
          'This server does not provide $path. Is dotbd_kormi_hr installed '
              'and up to date?',
        );
      }
      // Never put a server traceback on screen (the HR workspace once showed
      // a full Python stack). Details go to the debug log only.
      if (kDebugMode) debugPrint('kormi: $path failed: $text');
      if (OfflineCache.isNetworkError(error)) {
        return KormiResult.failure(
          'network_error',
          'No connection to the server. Check your internet and try again.',
        );
      }
      if (text.contains('AccessError')) {
        return KormiResult.failure(
          'access_denied',
          'You do not have access to this.',
        );
      }
      return KormiResult.failure(
        'server_error',
        'The server could not complete this request. Please try again.',
      );
    }
  }

  /// This company's Firebase values, so the app can start Firebase with the
  /// project that will be sending its notifications. Never carries the
  /// service account: the phone receives messages, it never sends them.
  static Future<KormiResult> pushConfig() => _call('/push/config');

  /// Tell the server which device to send notifications to. An empty [token]
  /// clears it, which is what logout does.
  static Future<KormiResult> pushRegister({required String token}) =>
      _call('/push/register', {'token': token});

  /// Reachability + version probe. Works without authentication.
  static Future<KormiResult> info() => _call('/info');

  /// Which plane this session is on, what the grant allows, and what the
  /// backend can serve. The app builds its behaviour from this rather than
  /// guessing from group membership.
  static Future<KormiResult> capabilities() => _call('/capabilities');

  static Future<KormiResult> liveWorkdays({
    bool team = false,
    int offset = 0,
  }) => _call('/workforce/live', {'team': team, 'offset': offset});

  /// Fences and check-in/out points for the map, scoped by the server.
  static Future<KormiResult> geoOverview({
    required String from,
    required String to,
    bool team = false,
  }) =>
      _call('/geo/overview', {'date_from': from, 'date_to': to, 'team': team});

  /// Punches the attendance suite flagged for HR, by state.
  static Future<KormiResult> reviewList({
    String state = 'pending',
    int offset = 0,
  }) => _call('/review/list', {'state': state, 'offset': offset});

  /// Approve a flagged punch as recorded, or correct its times (UTC,
  /// "YYYY-MM-DD HH:MM:SS"). The server re-checks scope and permission.
  static Future<KormiResult> reviewAct(
    int attendanceId,
    String action, {
    String? checkIn,
    String? checkOut,
  }) => _call('/review/act', {
    'attendance_id': attendanceId,
    'action': action,
    if (checkIn != null) 'check_in': checkIn,
    if (checkOut != null) 'check_out': checkOut,
  });

  /// Leave events for this user plus upcoming holiday / mandatory-day
  /// reminders with the moments to fire (see KormiNotificationService).
  /// [tab] (`general`, `leave`, `overtime`) narrows the list to one tab of
  /// the notifications page; `unread_by_tab` always covers all three.
  static Future<KormiResult> notificationsFeed({
    int limit = 30,
    int offset = 0,
    String? tab,
  }) => _call('/notifications/feed', {
    'limit': limit,
    'offset': offset,
    if (tab != null) 'tab': tab,
  });

  /// With [all], marks everything read — or only one tab's, given [tab].
  /// [ids]: Kormi rows by number, Odoo inbox items as `m<id>`.
  static Future<KormiResult> notificationsRead({
    List<Object> ids = const [],
    bool all = false,
    String? tab,
  }) => _call('/notifications/read', {
    'ids': ids,
    'all': all,
    if (tab != null) 'tab': tab,
  });

  /// Approve or refuse the leave behind a notification. Internal users only;
  /// the server uses the caller's own Odoo rights.
  static Future<KormiResult> notificationsAct(int id, {bool refuse = false}) =>
      _call('/notifications/act', {
        'notification_id': id,
        'action': refuse ? 'refuse' : 'approve',
      });

  /// Punches kept on the phone while offline (see OfflineQueue).
  static Future<KormiResult> offlineSync(List<Map<String, Object?>> punches) =>
      _call('/attendance/offline_sync', {'punches': punches});

  static Future<KormiResult> downloadSuiteReport(
    String from,
    String to,
    String type,
  ) => _call('/workspaces/report/download', {
    'date_from': from,
    'date_to': to,
    'report_type': type,
  });

  // ── Recruitment (internal users; the caller's own Odoo rights) ─────────
  static Future<KormiResult> recruitmentJobs() => _call('/recruitment/jobs');

  static Future<KormiResult> recruitmentApplications({
    int? jobId,
    int? stageId,
    String? search,
    int offset = 0,
  }) => _call('/recruitment/applications', {
    if (jobId != null) 'job_id': jobId,
    if (stageId != null) 'stage_id': stageId,
    if (search != null && search.trim().isNotEmpty) 'search': search.trim(),
    'offset': offset,
  });

  static Future<KormiResult> recruitmentApplicant(int applicantId) =>
      _call('/recruitment/applicant', {'applicant_id': applicantId});

  static Future<KormiResult> recruitmentMove(int applicantId, int stageId) =>
      _call('/recruitment/move', {
        'applicant_id': applicantId,
        'stage_id': stageId,
      });

  static Future<KormiResult> recruitmentPriority(
    int applicantId,
    int priority,
  ) => _call('/recruitment/priority', {
    'applicant_id': applicantId,
    'priority': priority,
  });

  static Future<KormiResult> recruitmentNote(int applicantId, String body) =>
      _call('/recruitment/note', {'applicant_id': applicantId, 'body': body});

  /// A CV or other file on an application, base64 in `content`.
  static Future<KormiResult> recruitmentAttachment(int attachmentId) =>
      _call('/recruitment/attachment', {'attachment_id': attachmentId});

  // ── Expenses (internal users; the caller's own Odoo rights) ──────────
  // Odoo 20 flow everywhere: one expense, submitted and approved on its own
  // (on Odoo 18 the server makes a one-expense report behind the scenes).
  static Future<KormiResult> expensesMeta() => _call('/expenses/meta');

  static Future<KormiResult> expensesSummary() => _call('/expenses/summary');

  /// [scope] 'mine' | 'to_approve' | 'all';
  /// [state] 'draft' | 'submitted' | 'to_pay' | 'open' | 'done'.
  /// [search] carries Odoo's search view choices (`search`, `search_in`,
  /// `filters`); with [groupBy] alone the reply is `groups`, with
  /// [groupValue] too it is that group's rows.
  static Future<KormiResult> expensesList({
    String scope = 'mine',
    String? state,
    int offset = 0,
    Map<String, Object?> search = const {},
    String? groupBy,
    Object? groupValue,
    bool openGroup = false,
  }) => _call('/expenses/list', {
    'scope': scope,
    if (state != null) 'state': state,
    'offset': offset,
    ...search,
    if (groupBy != null) 'group_by': groupBy,
    if (openGroup) 'group_value': groupValue ?? false,
  });

  static Future<KormiResult> expense(int id) =>
      _call('/expenses/get', {'expense_id': id});

  /// Create (no [id]) or edit a draft; [receipts] are {name, data (base64),
  /// mimetype}. With [submit] it goes for approval in the same call.
  static Future<KormiResult> expenseSave({
    int? id,
    required Map<String, Object?> data,
    List<Map<String, Object?>> receipts = const [],
    bool submit = false,
  }) => _call('/expenses/save', {
    if (id != null) 'expense_id': id,
    'data': data,
    'receipts': receipts,
    'submit': submit,
  });

  /// [action] submit | delete | approve | refuse | reset | cap.
  static Future<KormiResult> expenseAct(
    int id,
    String action, {
    String? reason,
    bool confirmDuplicates = false,
  }) => _call('/expenses/$action', {
    'expense_id': id,
    if (reason != null) 'reason': reason,
    if (confirmDuplicates) 'confirm_duplicates': true,
  });

  // ── Approvals (Odoo Enterprise app; internal users) ───────────────────
  static Future<KormiResult> approvalsMeta() => _call('/approvals/meta');

  static Future<KormiResult> approvalsSummary() => _call('/approvals/summary');

  /// [scope] 'mine' | 'to_review' | 'all' (Approval Officers).
  static Future<KormiResult> approvalsList({
    String scope = 'mine',
    String? status,
    int offset = 0,
    Map<String, Object?> search = const {},
    String? groupBy,
    Object? groupValue,
    bool openGroup = false,
  }) => _call('/approvals/list', {
    'scope': scope,
    if (status != null) 'status': status,
    'offset': offset,
    ...search,
    if (groupBy != null) 'group_by': groupBy,
    if (openGroup) 'group_value': groupValue ?? false,
  });

  static Future<KormiResult> approval(int id) =>
      _call('/approvals/get', {'request_id': id});

  static Future<KormiResult> approvalSave({
    int? id,
    required Map<String, Object?> data,
    List<Map<String, Object?>> files = const [],
    bool submit = false,
  }) => _call('/approvals/save', {
    if (id != null) 'request_id': id,
    'data': data,
    'files': files,
    'submit': submit,
  });

  /// [action] submit | approve | refuse | withdraw | cancel | draft | delete.
  static Future<KormiResult> approvalAct(
    int id,
    String action, {
    String? reason,
  }) => _call('/approvals/act', {
    'request_id': id,
    'action': action,
    if (reason != null) 'reason': reason,
  });

  // ── Payroll (Odoo's own or Dot BD — the server picks) ─────────────────
  static Future<KormiResult> payrollOverview() => _call('/payroll/overview');

  static Future<KormiResult> payrollPayslips({
    int offset = 0,
    int limit = 40,
    int? employeeId,
    String? state,
  }) => _call('/payroll/payslips', {
    'offset': offset,
    'limit': limit,
    if (employeeId != null) 'employee_id': employeeId,
    if (state != null) 'state': state,
  });

  static Future<KormiResult> payrollPayslip(int payslipId) =>
      _call('/payroll/payslip', {'payslip_id': payslipId});

  static Future<KormiResult> payrollBatches({int offset = 0}) =>
      _call('/payroll/batches', {'offset': offset});

  // ── Timesheets ─────────────────────────────────────────────────────────
  static Future<KormiResult> timesheets({
    String? dateFrom,
    String? dateTo,
    int offset = 0,
  }) => _call('/timesheets', {
    if (dateFrom != null) 'date_from': dateFrom,
    if (dateTo != null) 'date_to': dateTo,
    'offset': offset,
  });

  static Future<KormiResult> timesheetProjects({String? query}) =>
      _call('/timesheets/projects', {if (query != null) 'query': query});

  static Future<KormiResult> timesheetRecord({
    required int projectId,
    int? taskId,
    required double hours,
    String? description,
    String? date,
  }) => _call('/timesheets/record', {
    'project_id': projectId,
    if (taskId != null) 'task_id': taskId,
    'hours': hours,
    if (description != null && description.trim().isNotEmpty)
      'description': description.trim(),
    if (date != null) 'entry_date': date,
  });

  // ── Time-off balance cards ─────────────────────────────────────────────
  /// Managers only (portal or internal): their team's cards, one row each.
  static Future<KormiResult> leaveBalanceTeam({int offset = 0}) =>
      _call('/leave/balance/team', {'offset': offset});

  static Future<KormiResult> leaveBalance({int? employeeId}) => _call(
    '/leave/balance',
    {if (employeeId != null) 'employee_id': employeeId},
  );

  static Future<KormiResult> workspaceCatalog() => _call('/workspaces/catalog');
  static Future<KormiResult> workspaceRecords(
    String key, {
    int offset = 0,
    int? recordId,
  }) => _call('/workspaces/records', {
    'key': key,
    'offset': offset,
    if (recordId != null) 'record_id': recordId,
  });

  static Future<KormiResult> profile() => _call('/portal/profile');

  /// Today for the signed-in person: first check-in, last check-out, whether
  /// they were late under this database's own rules, and the next day off.
  static Future<KormiResult> attendanceToday() => _call('/attendance/today');

  /// How many of the people this user can see were late today, judged by
  /// the attendance suite's rules when one is installed.
  static Future<KormiResult> lateToday() => _call('/workforce/late_today');

  /// The Overview status board: who has not come in, is in, on a break, back,
  /// gone home, on leave or on overtime — plus monthly trends and this week's
  /// hours.
  static Future<KormiResult> workforceBoard() => _call('/workforce/board');

  /// The Team tab's summary: people per department, employment status and
  /// gender tallies.
  static Future<KormiResult> teamOverview() => _call('/team/overview');

  /// The employee form's smart buttons for this database (only the ones
  /// whose module is installed and that the caller may read) and the PDF
  /// reports its Print menu offers.
  static Future<KormiResult> employeeSummary(int employeeId) =>
      _call('/employee/summary', {'employee_id': employeeId});

  /// One of those reports as a PDF: `{filename, content}` in base64.
  static Future<KormiResult> employeeReport(int employeeId, int reportId) =>
      _call('/employee/report', {
        'employee_id': employeeId,
        'report_id': reportId,
      });

  /// The records behind one employee smart button (time off, contracts,
  /// skills, expenses …), a page at a time.
  static Future<KormiResult> employeeRecords(
    int employeeId,
    String kind, {
    int offset = 0,
    int limit = 20,
  }) => _call('/employee/records', {
    'employee_id': employeeId,
    'kind': kind,
    'offset': offset,
    'limit': limit,
  });

  static Future<KormiResult> attendanceStatus() =>
      _call('/portal/attendance/status');

  static Future<KormiResult> attendanceList({
    String? dateFrom,
    String? dateTo,
    int? employeeId,
    int limit = 100,
    int offset = 0,
  }) => _call('/portal/attendance/list', {
    if (dateFrom != null) 'date_from': dateFrom,
    if (dateTo != null) 'date_to': dateTo,
    if (employeeId != null) 'employee_id': employeeId,
    'limit': limit,
    'offset': offset,
  });

  static Future<KormiResult> attendanceDetail(int attendanceId) =>
      _call('/portal/attendance/detail', {'attendance_id': attendanceId});

  static Future<KormiResult> attendanceSummary({
    String? dateFrom,
    String? dateTo,
  }) => _call('/portal/attendance/summary', {
    if (dateFrom != null) 'date_from': dateFrom,
    if (dateTo != null) 'date_to': dateTo,
  });

  /// Check in, or check out when already in — the server decides which, from
  /// the database. Sends no timestamp on purpose: attendance feeds payroll, so
  /// the server clock is the only clock that counts.
  static Future<KormiResult> toggleAttendance({
    double? latitude,
    double? longitude,
    double? accuracy,
    bool isMocked = false,
    int? deviceId,
    String? note,
    String? expect,
    String? checkInImage,
  }) => _call('/portal/attendance/toggle', {
    if (checkInImage != null) 'check_in_image': checkInImage,
    if (latitude != null) 'latitude': latitude,
    if (longitude != null) 'longitude': longitude,
    if (accuracy != null) 'accuracy': accuracy,
    'is_mocked': isMocked,
    if (deviceId != null) 'device_id': deviceId,
    if (note != null) 'note': note,
    if (expect != null) 'action': expect,
  });

  static Future<KormiResult> editAttendance({
    required int attendanceId,
    String? checkIn,
    String? checkOut,
    String? reason,
  }) => _call('/portal/attendance/edit', {
    'attendance_id': attendanceId,
    if (checkIn != null) 'check_in': checkIn,
    if (checkOut != null) 'check_out': checkOut,
    if (reason != null) 'reason': reason,
  });

  static Future<KormiResult> leaveList({
    int? employeeId,
    String? state,
    int limit = 40,
    int offset = 0,
  }) => _call('/portal/leave/list', {
    if (employeeId != null) 'employee_id': employeeId,
    if (state != null) 'state': state,
    'limit': limit,
    'offset': offset,
  });
  static Future<KormiResult> leaveTypes() => _call('/portal/leave/types');
  static Future<KormiResult> leaveDashboard() =>
      _call('/portal/leave/dashboard');
  static Future<KormiResult> requestLeave({
    required int typeId,
    required String from,
    required String to,
    String? description,
  }) => _call('/portal/leave/request', {
    'leave_type_id': typeId,
    'date_from': from,
    'date_to': to,
    if (description != null) 'description': description,
  });
  static Future<KormiResult> approveLeave(int id, {bool refuse = false}) =>
      _call('/portal/leave/approve', {
        'leave_id': id,
        'action': refuse ? 'refuse' : 'approve',
      });

  /// Time-off statistics for Approvals, scoped by the server to the caller's
  /// grant or Time Off rights; the id filters only narrow that scope.
  /// [sort]: approved_days, requests, pending or refused. [groupBy]:
  /// leave_type, department, employee, month or state. [withOptions] also
  /// returns the leave types, departments and employees that may be picked.
  static Future<KormiResult> leaveStats({
    required String from,
    required String to,
    String sort = 'approved_days',
    int limit = 10,
    String groupBy = 'leave_type',
    List<int> leaveTypeIds = const [],
    List<int> departmentIds = const [],
    List<int> employeeIds = const [],
    bool withOptions = false,
  }) => _call('/leave/stats', {
    'date_from': from,
    'date_to': to,
    'sort': sort,
    'limit': limit,
    'group_by': groupBy,
    if (leaveTypeIds.isNotEmpty) 'leave_type_ids': leaveTypeIds,
    if (departmentIds.isNotEmpty) 'department_ids': departmentIds,
    if (employeeIds.isNotEmpty) 'employee_ids': employeeIds,
    'with_options': withOptions,
  });

  static Future<KormiResult> team() => _call('/portal/team');

  /// Change the caller's OWN contact details (phone, address, email). The
  /// server refuses any other partner and any field outside its whitelist.
  static Future<KormiResult> updateOwnContact(
    Map<String, Object?> values, {
    int? partnerId,
  }) => _call('/portal/profile/update', {
    'values': values,
    if (partnerId != null) 'partner_id': partnerId,
  });
}

/// The outcome of one API call: either data, or a stable error code.
///
/// Returned rather than thrown, because nearly every failure here is an
/// expected, meaningful answer the UI should render ("you have no grant", "you
/// are outside the geofence"), not an exception to be caught far away.
class KormiResult {
  const KormiResult._({
    required this.ok,
    this.data = const <String, Object?>{},
    this.error,
    this.message,
    this.extra = const <String, Object?>{},
  });

  factory KormiResult.success(Map<String, Object?> data, {String? message}) =>
      KormiResult._(ok: true, data: data, message: message);

  factory KormiResult.failure(
    String error,
    String? message, {
    Map<String, Object?> extra = const <String, Object?>{},
  }) => KormiResult._(ok: false, error: error, message: message, extra: extra);

  final bool ok;
  final Map<String, Object?> data;
  final String? error;
  final String? message;

  /// The whole failure envelope, for errors carrying structured detail —
  /// `outside_geofence` ships the nearest site, its radius and the measured
  /// distance so the UI can say how far off the user is.
  final Map<String, Object?> extra;

  Map<String, Object?> get geofence {
    final value = extra['geofence'];
    return value is Map ? Map<String, Object?>.from(value) : const {};
  }

  List<Map<String, Object?>> get records {
    final value = data['records'];
    return value is List
        ? value
              .whereType<Map>()
              .map((e) => Map<String, Object?>.from(e))
              .toList()
        : const [];
  }

  /// Wording safe to show a user. Falls back to the code so a new server-side
  /// error never renders as an empty dialog.
  String get displayMessage {
    if (message != null && message!.isNotEmpty) return message!;
    switch (error) {
      case 'no_grant':
        return 'Your account has no mobile access yet. Ask HR to set up a '
            'Mobile Access Grant for you.';
      case 'capability_denied':
        return 'You do not have permission for that.';
      case 'out_of_scope':
        return 'That record belongs to someone outside your access.';
      case 'rate_limited':
        return 'Too many attempts. Wait a moment and try again.';
      case 'outside_geofence':
        return 'You are outside the allowed area for check-in.';
      case 'mock_location':
        return 'Your device is reporting a simulated location.';
      case 'checkin_disabled':
        return 'Mobile check-in is switched off for your company.';
      case 'state_mismatch':
        return 'Your check-in state changed. Pull to refresh.';
      default:
        return error ?? 'Something went wrong.';
    }
  }
}
