import 'package:intl/intl.dart';
import '../../../../core/utils/late_text.dart';

/// What `/attendance/today` says about the signed-in person's day.
///
/// Times arrive in UTC and are kept as local DateTimes here, so every screen
/// formats them the same way.
class TodayAttendance {
  const TodayAttendance({
    required this.checkedIn,
    required this.firstCheckIn,
    required this.lastCheckOut,
    required this.hoursToday,
    required this.late,
    required this.nextOff,
  });

  final bool checkedIn;
  final DateTime? firstCheckIn;
  final DateTime? lastCheckOut;
  final double hoursToday;
  final LateInfo? late;
  final NextOff? nextOff;

  static final _time = DateFormat('hh:mm a');

  String? get firstCheckInText =>
      firstCheckIn == null ? null : _time.format(firstCheckIn!);
  String? get lastCheckOutText =>
      lastCheckOut == null ? null : _time.format(lastCheckOut!);

  factory TodayAttendance.fromJson(Map<String, Object?> json) {
    final late = json['late'];
    final next = json['next_off'];
    return TodayAttendance(
      checkedIn: json['checked_in'] == true,
      firstCheckIn: _utc(json['first_check_in']),
      lastCheckOut: _utc(json['last_check_out']),
      hoursToday: (json['hours_today'] as num?)?.toDouble() ?? 0,
      late: late is Map
          ? LateInfo.fromJson(Map<String, Object?>.from(late))
          : null,
      nextOff: next is Map
          ? NextOff.fromJson(Map<String, Object?>.from(next))
          : null,
    );
  }

  static DateTime? _utc(Object? value) {
    if (value is! String || value.isEmpty) return null;
    return DateTime.tryParse('${value.replaceFirst(' ', 'T')}Z')?.toLocal();
  }
}

/// Lateness as the server judged it, and by whose rules.
class LateInfo {
  const LateInfo({
    required this.scheduledStart,
    required this.toleranceMinutes,
    required this.lateMinutes,
    required this.countedMinutes,
    required this.isLate,
    required this.checkedIn,
    required this.sourceLabel,
  });

  /// "09:00", already in the employee's own time.
  final String scheduledStart;
  final int toleranceMinutes;

  /// Before tolerance.
  final int lateMinutes;

  /// After tolerance — what counts, and what reports and payroll use.
  final int countedMinutes;
  final bool isLate;
  final bool checkedIn;

  /// "ZKTeco + Hikvision", "ZKTeco", "Hikvision" or "Odoo".
  final String sourceLabel;

  /// "Late 25 min", "On time", or null before the first check-in.
  String? get verdict {
    if (!checkedIn) return null;
    if (!isLate) return 'On time';
    return kormiLateText(lateMinutes, countedMinutes);
  }

  String get rule {
    final tolerance = toleranceMinutes > 0
        ? ' · $toleranceMinutes min grace'
        : '';
    return 'Starts $scheduledStart$tolerance · $sourceLabel rules';
  }

  factory LateInfo.fromJson(Map<String, Object?> json) => LateInfo(
    scheduledStart: '${json['scheduled_start'] ?? ''}',
    toleranceMinutes: (json['tolerance_minutes'] as num?)?.toInt() ?? 0,
    lateMinutes: (json['late_minutes'] as num?)?.toInt() ?? 0,
    countedMinutes: (json['counted_minutes'] as num?)?.toInt() ?? 0,
    isLate: json['is_late'] == true,
    checkedIn: json['checked_in'] == true,
    sourceLabel: '${json['source_label'] ?? 'Odoo'}',
  );
}

/// The nearest day off: a public holiday or the person's own time off.
class NextOff {
  const NextOff({
    required this.kind,
    required this.name,
    required this.dateFrom,
    required this.dateTo,
    required this.daysUntil,
    required this.state,
  });

  /// 'holiday' or 'time_off'.
  final String kind;
  final String name;
  final DateTime dateFrom;
  final DateTime dateTo;
  final int daysUntil;

  /// Odoo leave state for time off; null for a holiday.
  final String? state;

  bool get isHoliday => kind == 'holiday';

  /// "Sep 24", or "Sep 24 – 26" for a span.
  String get dateText {
    final day = DateFormat('MMM d');
    if (dateFrom == dateTo) return day.format(dateFrom);
    if (dateFrom.month == dateTo.month) {
      return '${day.format(dateFrom)} – ${dateTo.day}';
    }
    return '${day.format(dateFrom)} – ${day.format(dateTo)}';
  }

  /// "Public holiday" or "Time off", with "awaiting approval" when the
  /// request is not approved yet — a pending request is not a day off yet.
  String get kindText {
    if (isHoliday) return 'Public holiday';
    return state == 'validate' ? 'Time off' : 'Time off · awaiting approval';
  }

  factory NextOff.fromJson(Map<String, Object?> json) => NextOff(
    kind: '${json['kind']}',
    name: '${json['name'] ?? ''}',
    dateFrom: DateTime.tryParse('${json['date_from']}') ?? DateTime.now(),
    dateTo: DateTime.tryParse('${json['date_to']}') ?? DateTime.now(),
    daysUntil: (json['days_until'] as num?)?.toInt() ?? 0,
    state: json['state'] as String?,
  );
}
