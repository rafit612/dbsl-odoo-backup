import 'package:intl/intl.dart';

/// How the app prints clock times on screen: 12-hour with AM/PM, because
/// "17:49" is read wrong by staff (owner's decision).
///
/// This is for DISPLAY only. Values sent to Odoo keep the wire format
/// 'yyyy-MM-dd HH:mm:ss' in UTC, and times parsed back from the UI (late
/// detection compares "HH:mm") are not touched here.
///
/// Every formatter falls back to the default locale, because a locale the
/// device has no date symbols for makes DateFormat throw (that once showed
/// "N/A" for every check-in on Attendance Details).
String _fmt(String pattern, DateTime value, String? locale) {
  try {
    return DateFormat(pattern, locale).format(value);
  } catch (_) {
    return DateFormat(pattern).format(value);
  }
}

/// "9:05 PM"
String kormiTime(DateTime local, [String? locale]) =>
    _fmt('h:mm a', local, locale);

/// "11 Sep 2026, 9:05 PM"
String kormiDateTime(DateTime local, [String? locale]) =>
    _fmt('dd MMM yyyy, h:mm a', local, locale);

/// "11/9 9:05 PM" — compact, for map and log lists.
String kormiShortDateTime(DateTime local, [String? locale]) =>
    '${local.day}/${local.month} ${kormiTime(local, locale)}';

/// A clock already in local time as text ("17:50", "9:05", "17:50:00" — the
/// attendance suite's month grid sends these) -> "5:50 PM". Anything else is
/// returned unchanged.
String kormiClockText(Object? value, [String? locale]) {
  final text = '${value ?? ''}'.trim();
  final m = RegExp(r'^(\d{1,2}):(\d{2})(?::\d{2})?$').firstMatch(text);
  if (m == null) return text;
  final h = int.parse(m.group(1)!), min = int.parse(m.group(2)!);
  if (h > 23 || min > 59) return text;
  return kormiTime(DateTime(2000, 1, 1, h, min), locale);
}

/// Odoo sends naive UTC ("2026-09-23 18:00:00"). Returns it in the phone's
/// zone, or null when [raw] is not a datetime (false, a date, a name).
DateTime? kormiParseOdoo(Object? raw) {
  if (raw is DateTime) return raw.toLocal();
  if (raw is! String) return null;
  final text = raw.trim();
  // 'YYYY-MM-DD HH:MM(:SS)' only — a plain date stays a date.
  if (!RegExp(r'^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2})?$').hasMatch(text)) {
    return null;
  }
  final parsed = DateTime.tryParse('${text.replaceFirst(' ', 'T')}Z');
  return parsed?.toLocal();
}

/// Odoo datetime string -> "11 Sep 2026, 9:05 PM" in the phone's zone.
/// Anything that is not a datetime is returned unchanged.
String kormiOdooDateTime(Object? raw, {String? locale}) {
  final local = kormiParseOdoo(raw);
  return local == null ? '$raw' : kormiDateTime(local, locale);
}
