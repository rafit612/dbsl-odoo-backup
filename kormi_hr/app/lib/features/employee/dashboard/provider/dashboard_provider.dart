import '../model/today_attendance.dart';
import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:kormi_hr/core/services/rpc_memo.dart';
import 'package:kormi_hr/core/exceptions/odoo_user_message.dart';
import 'package:kormi_hr/core/events/workday_refresh_bus.dart';
import 'package:kormi_hr/core/services/location_gate.dart';
import '../../../../core/api/kormi_api.dart';
import '../../../../core/api/kormi_plane.dart';
import '../../../../core/services/mobile_attendance_service.dart';
import '../../../../core/services/connectivity_service.dart';
import '../../../../core/services/offline_cache.dart';
import '../../../../core/offline/offline_queue.dart';
import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:hugeicons/hugeicons.dart';
import 'package:kormi_hr/core/services/odoo_session_manager.dart';
import 'package:kormi_hr/features/employee/dashboard/model/model_dashboard_data.dart';
import 'package:kormi_hr/features/employee/dashboard/model/model_hr_leave_dashboard.dart';
import 'package:kormi_hr/features/employee/dashboard/service/administrator_dashboard_service.dart';
import 'package:odoo_rpc/odoo_rpc.dart';

import 'package:shared_preferences/shared_preferences.dart';

import '../../../../widgets/snackbar_widgets.dart';

class DashboardProvider extends ChangeNotifier {
  String? loadError;
  DashboardModel dashboard = DashboardModel.initial();

  bool isDashboardLoading = true;
  bool isDashboardNewDataLoading = false;
  bool _isDisposed = false;
  bool isAttendanceCheckedIn = false;
  bool _initialized = false;
  bool isCheckInOutLoading = false;
  bool isInitialized = false;

  HrLeave? recentLeave;

  int? employeeId;
  int leaveRequestCount = 0;
  int? _lastRecentLeaveId;

  double leaveBalance = 0;
  double yesterdayWorkingHours = 0;

  Uint8List? userImageBytes;

  static const String _attendanceKey = 'is_Attendance_CheckedIn';
  static const String _checkInTimeKey = 'check_in_time';
  static const String _checkOutTimeKey = 'check_out_time';

  String userName = "";
  String greetings = "";
  String? nextLeaveDate;
  String? checkInn;
  String? checkOut;
  String currentTime = "";

  DateTime? checkInDateTime;
  double workedHoursTillNow = 0;

  Timer? _timer;
  Timer? _recentLeaveTimer;

  final today = DateTime.now();

  late final startOfMonth = DateTime(today.year, today.month, 1);
  late final endOfMonth = DateTime(today.year, today.month + 1, 0);

  String formatDate(DateTime d) =>
      "${d.year}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}";

  String getFormattedTime() {
    return DateFormat('hh:mm a').format(DateTime.now());
  }

  void safeNotify() {
    if (!_isDisposed) notifyListeners();
  }

  String formatToMonthDay(String date) {
    return DateFormat('MMM dd').format(DateTime.parse(date));
  }

  Future<dynamic> _callKw(Map<String, dynamic> params) async {
    return await OdooSessionManager.callKwWithCompany(params);
  }

  void startClock() {
    _timer?.cancel();

    currentTime = DateFormat('hh:mm a').format(DateTime.now());

    _timer = Timer.periodic(const Duration(seconds: 1), (_) {
      currentTime = DateFormat('hh:mm a').format(DateTime.now());
      calculateWorkedHoursTillNow();
      safeNotify();
    });
  }

  Future<void> init() async {
    if (_initialized) return;
    await loadCheckInState();
    _initialized = true;
  }

  Future<void> loadDashboardOnce(BuildContext context) async {
    if (isInitialized) return;

    ///prevents reloading

    isInitialized = true;
    isDashboardLoading = true;
    safeNotify();

    /// Load persisted check-in state
    await init();

    final session = await OdooSessionManager.getCurrentSession();
    if (session?.userId == null) {
      isDashboardLoading = false;
      safeNotify();
      return;
    }

    try {
      // The employee record first: My attendance and check-in depend on it,
      // and before this it came fourth — any earlier step failing (a field
      // renamed on a newer Odoo) left it empty for the rest of the session.
      await ensureEmployeeId();

      await fetchUserDetails(session!.userId!);
      setGreetings();

      await fetchNextLeaveDate();
      await fetchLeaveBalance(session.userId!);
      await fetchLeaveRequestCount();
      await fetchYesterdayWorkingHours();
      await fetchRecentLeave();
      await fetchToday();

      buildDashboardModel();
    } catch (error) {
      // Let the next visit try again instead of staying half-loaded until
      // the app is restarted.
      isInitialized = false;
      debugPrint('kormi: dashboard load failed: $error');
    }

    isDashboardLoading = false;
    safeNotify();
    startRecentLeaveWatcher();
  }

  /// Today from the server: first check-in, last check-out, lateness by
  /// this database's own rules, and the next day off. Null until it loads,
  /// or on a server whose Kormi module predates the route.
  TodayAttendance? todayAttendance;

  Future<void> fetchToday() async {
    final result = await KormiApi.attendanceToday();
    if (!result.ok) return;
    todayAttendance = TodayAttendance.fromJson(result.data);
    safeNotify();
  }

  /// This user's employee id, looked up now if nothing has loaded it yet.
  ///
  /// Screens that need it (My attendance) call this rather than trusting
  /// that the My day dashboard ran first: a manager can open My attendance
  /// straight from More, without ever seeing My day.
  Future<int?> ensureEmployeeId() async {
    if (employeeId != null) return employeeId;
    try {
      final session = await OdooSessionManager.getCurrentSession();
      final userId = session?.userId;
      if (userId != null) await fetchEmployeeIdFromUser(userId);
    } catch (error) {
      debugPrint('kormi: employee lookup failed: $error');
    }
    return employeeId;
  }

  void startRecentLeaveWatcher() {
    _recentLeaveTimer?.cancel();

    _recentLeaveTimer = Timer.periodic(const Duration(seconds: 30), (_) async {
      if (employeeId == null) return;
      final latest = await AdministratorDashboardService.fetchLatestLeave(
        employeeId: employeeId,
      );
      if (latest == null) return;
      if (_lastRecentLeaveId != latest.id) {
        recentLeave = latest;
        _lastRecentLeaveId = latest.id;
        buildDashboardModel();
        safeNotify();
      }
    });
  }

  String formatPrettyDateTime(String odooDateTime) {
    final dt = DateTime.parse(odooDateTime).toLocal();
    return DateFormat("MMM d, h:mm a").format(dt);
  }

  /// Greetings
  void setGreetings() {
    final hour = DateTime.now().hour;
    greetings = hour < 12
        ? "Morning"
        : hour < 18
        ? "Afternoon"
        : "Evening";
  }

  String cleanedError(String error) {
    final errorMessage = error
        .toString()
        .split("message:")
        .last
        .split(",")
        .first
        .trim();
    return errorMessage;
  }

  Future<void> getAttendeeState() async {
    try {
      final response = await AdministratorDashboardService()
          .getAttendanceState();

      final state = response['attendance_state'];
      final prefs = await SharedPreferences.getInstance();

      if (state == "checked_in") {
        isAttendanceCheckedIn = true;
        final lastCheckInStr = response['last_check_in'];

        if (lastCheckInStr != null) {
          final lastCheckIn = DateTime.parse("${lastCheckInStr}Z").toLocal();
          checkInDateTime = lastCheckIn;
          checkInn = DateFormat("hh:mm a").format(lastCheckIn);
          currentTime = checkInn!;

          /// Save exact local time
          await prefs.setString(_checkInTimeKey, lastCheckIn.toIso8601String());
          notifyListeners();
        }
        await prefs.setBool(_attendanceKey, true);
      } else if (state == "checked_out") {
        final lastCheckInStr = response['last_check_in'];
        isAttendanceCheckedIn = false;
        await prefs.setBool(_attendanceKey, false);
        if (lastCheckInStr != null) {
          final lastCheckIn = DateTime.parse("${lastCheckInStr}Z").toLocal();
          checkInDateTime = lastCheckIn;
          checkOut = DateFormat("hh:mm a").format(lastCheckIn);
          currentTime = checkOut!;

          /// Save exact local time
          await prefs.setString(
            _checkOutTimeKey,
            lastCheckIn.toIso8601String(),
          );
          notifyListeners();
        }
      }
    } catch (e) {}
  }

  /// Before recording attendance: say so when offline (attendance is never
  /// queued — the server clock is the only one that counts) and reload the
  /// employee record if the dashboard first opened without a connection.
  /// Returns false, with a message shown, when it cannot go ahead.
  Future<bool> _readyToRecord(
    BuildContext context, {
    required bool isOut,
  }) async {
    if (isCheckInOutLoading) return false;
    if (!ConnectivityService.instance.online.value) {
      await _recordOffline(context, isOut: isOut);
      return false;
    }
    if (employeeId == null) {
      try {
        final session = await OdooSessionManager.getCurrentSession();
        if (session != null) await fetchEmployeeIdFromUser(session.userId);
      } catch (_) {}
      if (employeeId == null) {
        if (context.mounted) {
          CustomSnackbar.showError(
            context,
            'Your employee record could not be loaded. Pull down to refresh '
            'and try again.',
          );
        }
        return false;
      }
    }
    return true;
  }

  /// No connection: ask, then keep the punch on this phone with the phone
  /// time and the GPS fix (or why there is none). [OfflineQueue] sends it when
  /// the app is back online; the server stores it marked "Offline" with both
  /// times, so managers can tell it from a live punch.
  Future<void> _recordOffline(
    BuildContext context, {
    required bool isOut,
  }) async {
    final word = isOut ? 'check-out' : 'check-in';
    final agreed = await OfflineQueue.confirm(
      context: context,
      title: 'No internet connection',
      body:
          'Record this $word now? It is saved on this phone with the current '
          'time and your location (if it can be taken), and sent to Odoo as '
          'soon as you are back online. Your manager will see it marked as an '
          'offline $word.',
      action: isOut ? 'Record check-out' : 'Record check-in',
    );
    if (!agreed || !context.mounted) return;
    isCheckInOutLoading = true;
    safeNotify();
    try {
      final at = DateTime.now();
      final fix = await MobileAttendanceService.positionWithStatus();
      final u = at.toUtc();
      String two(int v) => v.toString().padLeft(2, '0');
      final stamp =
          '${u.year}-${two(u.month)}-${two(u.day)} ${two(u.hour)}:${two(u.minute)}:${two(u.second)}';
      final shown = DateFormat('hh:mm a').format(at);
      await OfflineQueue.instance.enqueue('attendance', {
        'action': isOut ? 'check_out' : 'check_in',
        'device_time': stamp,
        'latitude': fix.lat,
        'longitude': fix.lon,
        'gps': fix.gps,
        'is_mocked': fix.mocked,
      }, label: '${isOut ? 'Check-out' : 'Check-in'} at $shown');
      final prefs = await SharedPreferences.getInstance();
      if (isOut) {
        isAttendanceCheckedIn = false;
        checkOut = shown;
        currentTime = shown;
        await prefs.setBool(_attendanceKey, false);
        await prefs.setString(_checkOutTimeKey, at.toIso8601String());
      } else {
        isAttendanceCheckedIn = true;
        checkInDateTime = at;
        checkInn = shown;
        currentTime = shown;
        await prefs.setBool(_attendanceKey, true);
        await prefs.setString(_checkInTimeKey, at.toIso8601String());
        await prefs.remove(_checkOutTimeKey);
      }
      if (context.mounted) {
        CustomSnackbar.showSuccess(
          context,
          '${isOut ? 'Check-out' : 'Check-in'} saved on this phone at $shown — '
          'it will be sent when you are back online.'
          '${fix.gps == 'ok' ? '' : ' No location could be taken.'}',
        );
      }
    } finally {
      isCheckInOutLoading = false;
      safeNotify();
    }
  }

  /// Check In function
  Future<void> performCheckIn({required BuildContext context}) async {
    if (KormiAccess.usesPortalPlane || KormiAccess.hasGrant) {
      await _recordMobileAttendance(context, false);
      return;
    }
    if (!await _readyToRecord(context, isOut: false)) return;
    try {
      isCheckInOutLoading = true;
      safeNotify();
      // Location off → ask to turn it on (the check-in then continues by
      // itself). Internal Odoo accepts a check-in without coordinates, so a
      // person who declines can still go ahead after confirming.
      final located = await LocationGate.ensure(context);
      if (!located && !await LocationGate.confirmWithoutLocation(context)) {
        return;
      }
      final position = located
          ? await MobileAttendanceService.tryPosition()
          : null;
      // The route toggles: if this person is in already (another phone, the
      // web, a device), "check in" would check them OUT. Ask first.
      final state = await AdministratorDashboardService().getAttendanceState();
      if (state is Map && state['attendance_state'] == 'checked_in') {
        await getAttendeeState();
        unawaited(fetchToday());
        WorkdayRefreshBus.notify();
        if (context.mounted) {
          CustomSnackbar.showError(context, 'You are already checked in.');
        }
        return;
      }
      final success = await AdministratorDashboardService.checkIn(
        employeeId!,
        latitude: position?.latitude,
        longitude: position?.longitude,
      );
      if (success) {
        final prefs = await SharedPreferences.getInstance();
        checkInDateTime = DateTime.now();
        isAttendanceCheckedIn = true;
        checkInn = DateFormat("hh:mm a").format(DateTime.now());
        currentTime = checkInn!;
        await prefs.setBool(_attendanceKey, true);
        await prefs.setString(
          _checkInTimeKey,
          checkInDateTime!.toIso8601String(),
        );
        await prefs.remove(_checkOutTimeKey);
        CustomSnackbar.showSuccess(context, "Checked in at $checkInn");
        WorkdayRefreshBus.notify();
        unawaited(fetchToday());
      }
    } catch (e) {
      if (OfflineCache.isNetworkError(e)) {
        // The connection dropped mid-request: offer to keep it for later.
        await _recordOffline(context, isOut: false);
        return;
      }
      String errorMessage = "Something went wrong";
      // The server's own sentence (e.g. a geofence refusal: "You are 2223 m
      // from Head Office (allowed 200 m)…") beats any generic text.
      final serverMessage = odooUserMessage(e);
      if (serverMessage != null) {
        CustomSnackbar.showError(context, serverMessage);
        return;
      }
      if (e is OdooException) {
        final errorString = e.toString();

        ///Permission error
        if (errorString.contains("AccessError")) {
          errorMessage =
              "Permission denied: You don’t have access to perform check-out.";
        }
        /// Employee not linked
        else if (errorString.contains("Expected singleton")) {
          errorMessage =
              "Check-out failed: No employee record linked to your account.";
        } else if (errorString.contains("attendance")) {
          errorMessage = cleanedError(e.toString());
        }
        ///Other server message
        else if (e.message.isNotEmpty) {
          errorMessage = e.message;
        }
      }
      CustomSnackbar.showError(context, cleanedError(errorMessage));
    } finally {
      isCheckInOutLoading = false;
      safeNotify();
    }
  }

  /// CheckInn Status Cehck
  Future<void> loadCheckInState() async {
    final prefs = await SharedPreferences.getInstance();

    isAttendanceCheckedIn = prefs.getBool(_attendanceKey) ?? false;

    final checkInStored = prefs.getString(_checkInTimeKey);
    final checkOutStored = prefs.getString(_checkOutTimeKey);

    if (checkInStored != null) {
      checkInDateTime = DateTime.parse(checkInStored);
      checkInn = DateFormat('hh:mm a').format(checkInDateTime!);
      currentTime = checkInn!;
    }

    if (checkOutStored != null) {
      final outTime = DateTime.parse(checkOutStored);
      checkOut = DateFormat('hh:mm a').format(outTime);
    }

    calculateWorkedHoursTillNow();
    safeNotify();
  }

  void calculateWorkedHoursTillNow() {
    if (!isAttendanceCheckedIn || checkInDateTime == null) {
      workedHoursTillNow = 0;
      return;
    }

    final now = DateTime.now();
    final duration = now.difference(checkInDateTime!);

    workedHoursTillNow = duration.inMinutes / 60;

    /// precise decimal hours

    safeNotify();
  }

  /// Check Out function
  Future<void> performCheckOut({required BuildContext context}) async {
    if (KormiAccess.usesPortalPlane || KormiAccess.hasGrant) {
      await _recordMobileAttendance(context, true);
      return;
    }
    if (!await _readyToRecord(context, isOut: true)) return;

    try {
      isCheckInOutLoading = true;
      safeNotify();

      // Location off → ask to turn it on (the check-in then continues by
      // itself). Internal Odoo accepts a check-in without coordinates, so a
      // person who declines can still go ahead after confirming.
      final located = await LocationGate.ensure(context);
      if (!located && !await LocationGate.confirmWithoutLocation(context)) {
        return;
      }
      final position = located
          ? await MobileAttendanceService.tryPosition()
          : null;
      // Odoo's check-in/out route is a toggle: if something already closed
      // this attendance (Odoo's automatic check-out, a device, another
      // phone), "check out" would check the person back IN. Ask first.
      final state = await AdministratorDashboardService().getAttendanceState();
      if (state is Map && state['attendance_state'] == 'checked_out') {
        await getAttendeeState();
        unawaited(fetchToday());
        WorkdayRefreshBus.notify();
        if (context.mounted) {
          CustomSnackbar.showError(
            context,
            'You are already checked out — your attendance was closed '
            'already (for example by Odoo\'s automatic check-out). '
            'Check in again if you are still working.',
          );
        }
        return;
      }
      final success = await AdministratorDashboardService.checkOut(
        employeeId!,
        latitude: position?.latitude,
        longitude: position?.longitude,
      );
      if (success) {
        final prefs = await SharedPreferences.getInstance();

        isAttendanceCheckedIn = false;
        checkOut = DateFormat("hh:mm a").format(DateTime.now());
        currentTime = checkOut!;

        await prefs.setBool(_attendanceKey, false);
        await prefs.setString(
          _checkOutTimeKey,
          DateTime.now().toIso8601String(),
        );
        await prefs.remove(_checkInTimeKey);
        CustomSnackbar.showSuccess(context, "Checked Out at $checkOut");
        WorkdayRefreshBus.notify();
        unawaited(fetchToday());
      }
    } catch (e) {
      if (OfflineCache.isNetworkError(e)) {
        await _recordOffline(context, isOut: true);
        return;
      }
      String errorMessage = "Something went wrong";
      // The server's own sentence (e.g. a geofence refusal: "You are 2223 m
      // from Head Office (allowed 200 m)…") beats any generic text.
      final serverMessage = odooUserMessage(e);
      if (serverMessage != null) {
        CustomSnackbar.showError(context, serverMessage);
        return;
      }
      if (e is OdooException) {
        final errorString = e.toString();

        ///  Permission error
        if (errorString.contains("AccessError")) {
          errorMessage =
              "Permission denied: You don’t have access to perform check-out.";
        }
        /// Employee not linked
        else if (errorString.contains("Expected singleton")) {
          errorMessage =
              "Check-out failed: No employee record linked to your account.";
        }
        ///  Already checked out
        else if (errorString.contains("attendance")) {
          errorMessage = "You are not currently checked in.";
        }
        ///  Other server message
        else if (e.message.isNotEmpty) {
          errorMessage = e.message;
        }
      }
      CustomSnackbar.showError(context, cleanedError(errorMessage));
    } finally {
      isCheckInOutLoading = false;
      safeNotify();
    }
  }

  /// Fetch user details
  Future<void> fetchUserDetails(int userId) async {
    final List users = await _callKw({
      'model': 'res.users',
      'method': 'search_read',
      'args': [],
      'kwargs': {
        'domain': [
          ['id', '=', userId],
        ],
        'fields': ['name', 'image_1920'],
      },
    });
    if (users.isEmpty) return;
    userName = users.first['name'] ?? "-";
    final img = users.first['image_1920'];
    userImageBytes = (img is String && img.isNotEmpty)
        ? base64Decode(img)
        : null;
    await fetchEmployeeIdFromUser(userId);
    safeNotify();
  }

  /// Odoo format time
  String formatOdooDateTime(DateTime d) {
    return "${d.year}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')} "
        "00:00:00";
  }

  /// Fetch Next Leave Date
  Future<void> fetchNextLeaveDate() async {
    try {
      final now = DateTime.now();
      final fromDate = formatOdooDateTime(now);
      final toDate = formatOdooDateTime(
        DateTime(now.year + 1, now.month, now.day),
      );
      final result = await _callKw({
        'model': 'hr.leave',
        'method': 'get_unusual_days',
        'args': [fromDate, toDate],
        'kwargs': {},
      });
      if (result == null || result is! Map) {
        nextLeaveDate = null;
        safeNotify();
        return;
      }

      final today = DateTime(now.year, now.month, now.day);
      final Map<String, bool> unusualDays = result.map(
        (key, value) => MapEntry(key.toString(), value == true),
      );

      final sortedDates =
          unusualDays.keys
              .map(DateTime.parse)
              .where((d) => d.isAfter(today))
              .toList()
            ..sort();
      nextLeaveDate = null;
      for (final date in sortedDates) {
        final key = formatDate(date);
        if (unusualDays[key] == true) {
          nextLeaveDate = formatToMonthDay(key);
          break;
        }
      }
      safeNotify();
    } catch (e) {
      nextLeaveDate = null;
      safeNotify();
    }
  }

  /// Recent Leave Status
  Future<void> fetchRecentLeave() async {
    try {
      recentLeave = await AdministratorDashboardService.fetchLatestLeave(
        employeeId: employeeId,
      );
      _lastRecentLeaveId = recentLeave?.id;
      safeNotify();
    } catch (e) {
      recentLeave = null;
    }
  }

  Future<void> fetchLeaveRequestCount() async {
    try {
      leaveRequestCount =
          await AdministratorDashboardService.fetchLeaveRequestCount();
      safeNotify();
    } catch (e) {
      leaveRequestCount = 0;
      safeNotify();
    }
  }

  void buildDashboardModel() {
    dashboard = DashboardModel.fromJson({
      'userName': userName,
      'greetings': greetings,
      'userImageBytes': userImageBytes,
      'isCheckedIn': isAttendanceCheckedIn,
      'currentTime': currentTime,
      'isCheckInOutLoading': isCheckInOutLoading,
      'leaveBalance': leaveBalance,
      'leaveRequestCount': leaveRequestCount,
      'yesterdayWorkingHours': yesterdayWorkingHours,
      'nextLeaveDate': nextLeaveDate,
      'recentLeave': recentLeave,
      'isLoading': false,
    });
    isDashboardLoading = false;
  }

  /// Fetch Employee Id
  Future<void> fetchEmployeeIdFromUser(int userId) async {
    final result = await _callKw({
      'model': 'hr.employee',
      'method': 'search_read',
      'args': [],
      'kwargs': {
        'domain': [
          ['user_id', '=', userId],
        ],
        'fields': ['id'],
        'limit': 1,
      },
    });

    if (result is List && result.isNotEmpty) {
      employeeId = result.first['id'];
    } else {
      employeeId = null;
    }
  }

  /// Clear Dashboard
  void clearDashboard() {
    userName = "-";
    userImageBytes = null;
    greetings = "";
    isDashboardNewDataLoading = false;
    notifyListeners();
  }

  /// Fetch Balance Leave
  Future<void> fetchLeaveBalance(int userId) async {
    try {
      final employee =
          await AdministratorDashboardService.fetchEmployeeByUserId(userId);

      if (employee != null) {
        employeeId = employee.id;

        leaveBalance =
            double.tryParse(employee.allocationRemainingDisplay ?? "0") ?? 0;
      } else {
        leaveBalance = 0;
      }

      safeNotify();
    } catch (e) {
      leaveBalance = 0;
      safeNotify();
    }
  }

  /// Refresh Dashboard
  Future<void> refreshDashboard({bool isRefresh = false}) async {
    // Pulling to refresh, or tapping Retry, means "I do not trust what I
    // am looking at" — so nothing held in memory may answer it.
    RpcMemo.invalidate();
    if (KormiAccess.usesPortalPlane) {
      await _refreshPortal();
      return;
    }
    if (isRefresh == false) {
      if (isDashboardNewDataLoading) return;
    }

    isDashboardLoading = true;
    isDashboardNewDataLoading = true;
    dashboard = DashboardModel.initial();
    safeNotify();

    clearDashboard();

    // One failed request used to abort the whole refresh with the loading
    // flags still set, leaving Home a skeleton for good (seen offline). Each
    // part now fails on its own, and the flags always settle.
    try {
      final session = await OdooSessionManager.getCurrentSession();
      if (session?.userId != null) {
        Future<void> part(Future<void> Function() load) async {
          try {
            await load();
          } catch (_) {}
        }

        await part(() => fetchUserDetails(session!.userId!));
        setGreetings();
        safeNotify();
        // Independent of each other once the user is known, so they go out
        // together instead of six round trips in a row.
        await Future.wait<void>([
          part(fetchNextLeaveDate),
          part(() => fetchLeaveBalance(session!.userId!)),
          part(fetchYesterdayWorkingHours),
          part(fetchLeaveRequestCount),
          part(fetchRecentLeave),
          part(getAttendeeState),
          part(fetchToday),
        ]);
        buildDashboardModel();
        startClock();
      }
    } finally {
      isDashboardLoading = false;
      isDashboardNewDataLoading = true;
      safeNotify();
    }
  }

  Future<void> _recordMobileAttendance(
    BuildContext context,
    bool checkOut,
  ) async {
    if (isCheckInOutLoading) return;
    if (!ConnectivityService.instance.online.value) {
      await _recordOffline(context, isOut: checkOut);
      return;
    }
    // Ask to turn location on instead of failing with "location off".
    if (!await LocationGate.ensure(context)) return;
    isCheckInOutLoading = true;
    safeNotify();
    try {
      final result = await MobileAttendanceService.record(checkOut: checkOut);
      if (_isDisposed) return;
      if (context.mounted) {
        if (result.ok) {
          CustomSnackbar.showSuccess(
            context,
            checkOut ? 'Checked out successfully' : 'Checked in successfully',
          );
        } else if (result.error == 'network_error') {
          isCheckInOutLoading = false;
          await _recordOffline(context, isOut: checkOut);
        } else {
          CustomSnackbar.showError(context, result.displayMessage);
        }
      }
      // Refresh on mismatch too; never optimistically reverse server state.
      if (result.ok || result.error == 'state_mismatch') {
        WorkdayRefreshBus.notify();
        unawaited(fetchToday());
        await getAttendeeState();
        calculateWorkedHoursTillNow();
      }
    } finally {
      isCheckInOutLoading = false;
      safeNotify();
    }
  }

  Future<void> _refreshPortal() async {
    isDashboardLoading = true;
    loadError = null;
    safeNotify();
    try {
      final results = await Future.wait([
        KormiApi.profile(),
        KormiApi.leaveDashboard(),
      ]);
      if (_isDisposed) return;
      final profile = results[0];
      if (!profile.ok) {
        loadError = profile.displayMessage;
        return;
      }
      userName = '${profile.data['name'] ?? ''}';
      employeeId = profile.data['employee_id'] as int?;
      setGreetings();
      final balance = results[1];
      if (balance.ok) {
        leaveBalance =
            (balance.data['remaining_days'] as num?)?.toDouble() ?? 0;
        leaveRequestCount =
            (balance.data['pending_requests'] as num?)?.toInt() ?? 0;
        final next = balance.data['next_leave_date'];
        nextLeaveDate = next is String ? next : null;
      } else {
        loadError = balance.displayMessage;
      }
      if (KormiAccess.canViewAttendance) {
        await getAttendeeState();
        await fetchYesterdayWorkingHours();
      }
      buildDashboardModel();
      startClock();
    } finally {
      isDashboardLoading = false;
      isDashboardNewDataLoading = true;
      safeNotify();
    }
  }

  ///Productive Hours
  Future<void> fetchYesterdayWorkingHours() async {
    try {
      final session = await OdooSessionManager.getCurrentSession();
      final emp = await OdooSessionManager.callKwWithCompany({
        'model': 'hr.employee',
        'method': 'search_read',
        'args': [],
        'kwargs': {
          'domain': [
            ['user_id', '=', session!.userId],
          ],
          'fields': ['id', 'name'],
          'limit': 1,
        },
      });
      final attendance =
          await AdministratorDashboardService.fetchEmployeeAttendance(
            emp[0]['id'],
          );

      if (!attendance.hasData) {
        yesterdayWorkingHours = 0;
        safeNotify();
        return;
      }

      final now = DateTime.now();
      final yesterday = DateTime(
        now.year,
        now.month,
        now.day,
      ).subtract(const Duration(days: 1));

      double totalHours = 0;

      for (final record in attendance.records) {
        if (record.checkIn == null) continue;

        final checkInLocal = record.checkIn!.toLocal();

        final recordDate = DateTime(
          checkInLocal.year,
          checkInLocal.month,
          checkInLocal.day,
        );

        if (recordDate == yesterday) {
          totalHours += record.workedHours;
        }
      }

      yesterdayWorkingHours = totalHours;
      notifyListeners();
      safeNotify();
    } catch (e) {
      yesterdayWorkingHours = 0;
      safeNotify();
    }
  }

  /// Icon Handle
  Widget iconHandle({required Color color}) {
    return HugeIcon(
      icon: HugeIcons.strokeRoundedUserCircle02,
      size: 35,
      color: color,
    );
  }

  String getLeaveStatusText(String state) {
    switch (state) {
      case 'validate':
        return 'Approved';
      case 'refuse':
        return 'Rejected';
      case 'confirm':
      case 'validate1':
        return 'Pending';
      default:
        return 'Unknown';
    }
  }

  Color getLeaveStatusColor(String state) {
    switch (state) {
      case 'validate':
        return KormiColors.success;
      case 'refuse':
        return KormiColors.danger;
      case 'confirm':
      case 'validate1':
        return KormiColors.warning;
      default:
        return KormiColors.inkFaint;
    }
  }

  String getWorkedDuration() {
    if (!isAttendanceCheckedIn || checkInDateTime == null) return '';

    final now = DateTime.now();
    final diff = now.difference(checkInDateTime!);

    final hours = diff.inHours;
    final minutes = diff.inMinutes % 60;

    return '${hours.toString().padLeft(2, '0')}h '
        '${minutes.toString().padLeft(2, '0')}m';
  }

  /// Clear while Logout
  Future<void> clearOnLogout() async {
    _timer?.cancel();
    _recentLeaveTimer?.cancel();
    _timer = null;
    _recentLeaveTimer = null;
    employeeId = null;
    dashboard = DashboardModel.initial();

    isDashboardLoading = false;
    isDashboardNewDataLoading = false;
    isAttendanceCheckedIn = false;
    isCheckInOutLoading = false;
    _initialized = true;

    userName = "-";
    greetings = "";
    userImageBytes = null;

    checkInDateTime = null;
    checkInn = null;
    checkOut = null;
    currentTime = "";
    workedHoursTillNow = 0;

    leaveBalance = 0;
    leaveRequestCount = 0;
    yesterdayWorkingHours = 0;
    nextLeaveDate = null;
    recentLeave = null;
    _lastRecentLeaveId = null;
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(_attendanceKey);
    await prefs.remove(_checkInTimeKey);
    await prefs.remove(_checkOutTimeKey);

    safeNotify();
  }

  /// Dispose
  @override
  void dispose() {
    _timer?.cancel();
    _recentLeaveTimer?.cancel();
    _isDisposed = true;
    super.dispose();
  }
}
