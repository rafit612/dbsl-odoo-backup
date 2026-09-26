import 'package:flutter_test/flutter_test.dart';
import 'package:kormi_hr/core/utils/late_text.dart';

void main() {
  test('shows the real lateness and the minutes past the grace', () {
    // 10:33 against 10:00 with a 30-minute grace.
    expect(kormiLateText(33, 3), 'Late 33 min · 3 min over grace');
  });
  test('no grace: one number', () {
    expect(kormiLateText(12, 12), 'Late 12 min');
  });
  test('only the counted minutes known', () {
    expect(kormiLateText(0, 5), 'Late 5 min');
  });
  test('hours', () {
    expect(kormiLateText(214, 184), 'Late 3h 34m · 3h 4m over grace');
  });
}
