import 'package:flutter_test/flutter_test.dart';
import 'package:kormi_hr/core/utils/kormi_time.dart';

void main() {
  group('clock display is 12-hour', () {
    test('kormiTime prints AM/PM, never 17:49', () {
      expect(kormiTime(DateTime(2026, 9, 11, 17, 49)), '5:49 PM');
      expect(kormiTime(DateTime(2026, 9, 11, 8, 5)), '8:05 AM');
      expect(kormiTime(DateTime(2026, 9, 11, 0, 30)), '12:30 AM');
      expect(kormiTime(DateTime(2026, 9, 11, 12, 0)), '12:00 PM');
    });

    test('kormiDateTime keeps the date and adds AM/PM', () {
      expect(
        kormiDateTime(DateTime(2026, 9, 1, 17, 50)),
        '01 Sep 2026, 5:50 PM',
      );
    });

    test('kormiClockText turns grid "HH:mm" text into 12-hour', () {
      expect(kormiClockText('17:50'), '5:50 PM');
      expect(kormiClockText('09:48'), '9:48 AM');
      expect(kormiClockText('17:50:00'), '5:50 PM');
      expect(kormiClockText('—'), '—');
      expect(kormiClockText('25:00'), '25:00');
    });

    test('an unknown locale falls back instead of throwing', () {
      expect(kormiTime(DateTime(2026, 9, 11, 17, 49), 'zz'), '5:49 PM');
    });
  });

  group('Odoo datetimes', () {
    test('naive UTC is read as UTC and shown in the phone zone', () {
      final local = kormiParseOdoo('2026-09-23 18:00:00');
      expect(local, isNotNull);
      expect(local!.isUtc, isFalse);
      expect(
        local.toUtc(),
        DateTime.utc(2026, 9, 23, 18),
      );
    });

    test('a plain date, false or a name is not a datetime', () {
      expect(kormiParseOdoo('2026-09-23'), isNull);
      expect(kormiParseOdoo(false), isNull);
      expect(kormiParseOdoo('Christmas Day'), isNull);
      expect(kormiOdooDateTime('Christmas Day'), 'Christmas Day');
    });

    test('kormiOdooDateTime formats what it can parse', () {
      final shown = kormiOdooDateTime('2026-09-23 18:00:00');
      expect(shown, contains('2026'));
      expect(shown, anyOf(contains('AM'), contains('PM')));
    });
  });
}
