/// "Late 33 min · 3 over grace": how late someone came against the schedule,
/// and — when the attendance suite gives a grace period — the minutes past it,
/// which are what its reports and payroll count. Showing only the second made
/// a 10:33 arrival with a 30-minute grace read "Late 3 min".
String kormiLateText(int actual, int counted) {
  String span(int minutes) {
    final h = minutes ~/ 60;
    final m = minutes % 60;
    return h > 0 ? '${h}h ${m}m' : '$m min';
  }

  if (actual <= 0) actual = counted;
  if (counted > 0 && counted < actual) {
    return 'Late ${span(actual)} · ${span(counted)} over grace';
  }
  return 'Late ${span(actual)}';
}
