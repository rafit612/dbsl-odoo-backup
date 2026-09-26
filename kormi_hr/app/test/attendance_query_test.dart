import 'package:flutter_test/flutter_test.dart';
import 'package:kormi_hr/features/manager/manager_attendance/query/attendance_query.dart';

void main() {
  final now = DateTime(2026, 9, 23, 15, 30);

  test('opens on this month, grouped by employee only (no day level)', () {
    final q = AttendanceQuery();
    expect(q.period, AttendancePeriod.thisMonth);
    expect(q.groupSpecs(), ['employee_id']);
    final d = q.domain(uid: 2, now: now);
    expect(d.length, 2, reason: 'only the month bounds');
    expect(d[0][0], 'check_in');
    expect(d[0][1], '>=');
    expect(d[1][1], '<');
  });

  test('all time adds no date bounds', () {
    final q = AttendanceQuery(period: AttendancePeriod.all);
    expect(q.domain(uid: 2, now: now), isEmpty);
  });

  test('last month spans the whole previous month', () {
    final q = AttendanceQuery(period: AttendancePeriod.lastMonth);
    final (from, to) = q.range(now)!;
    expect(from, DateTime(2026, 8));
    expect(to, DateTime(2026, 9));
  });

  test('this week runs Monday to Monday', () {
    final (from, to) = AttendanceQuery(
      period: AttendancePeriod.thisWeek,
    ).range(now)!;
    expect(from.weekday, DateTime.monday);
    expect(to.difference(from).inDays, 7);
    expect(from.isBefore(now) && to.isAfter(now), isTrue);
  });

  test('a custom range includes its last day', () {
    final q = AttendanceQuery(
      period: AttendancePeriod.custom,
      customFrom: DateTime(2026, 9, 1),
      customTo: DateTime(2026, 9, 10),
    );
    final (from, to) = q.range(now)!;
    expect(from, DateTime(2026, 9, 1));
    expect(to, DateTime(2026, 9, 11));
  });

  test('filters from one group are OR-ed, like Odoo', () {
    final q = AttendanceQuery(
      period: AttendancePeriod.all,
      filters: {'mine', 'team'},
    );
    expect(q.domain(uid: 7, now: now), [
      '|',
      ['employee_id.user_id', '=', 7],
      ['employee_id.parent_id.user_id', '=', 7],
    ]);
  });

  test('filters from different groups are AND-ed', () {
    final q = AttendanceQuery(
      period: AttendancePeriod.all,
      filters: {'mine', 'at_work'},
    );
    final d = q.domain(uid: 7, now: now);
    expect(d, anyElement(equals(['employee_id.user_id', '=', 7])));
    expect(d, anyElement(equals(['check_out', '=', false])));
    expect(d.where((t) => t == '|'), isEmpty);
  });

  test('OR of a multi-term filter keeps its inner AND', () {
    // "Missing check-out" is two terms; OR-ed with "At work now" it must
    // stay one expression, not leak its second term out of the OR.
    final q = AttendanceQuery(
      period: AttendancePeriod.all,
      filters: {'at_work', 'missing_out'},
    );
    final d = q.domain(uid: 1, now: now);
    expect(d.first, '|');
    expect(d[2], '&');
    expect(d.length, 5);
  });

  test('custom conditions and search become terms', () {
    final q = AttendanceQuery(
      period: AttendancePeriod.all,
      search: 'Rahim',
      custom: [
        const CustomCondition(
          field: 'worked_hours',
          fieldLabel: 'Worked Hours',
          operator: '>=',
          value: 8,
          valueLabel: '8',
        ),
      ],
    );
    expect(q.domain(uid: 1, now: now), [
      ['employee_id', 'ilike', 'Rahim'],
      ['worked_hours', '>=', 8],
    ]);
  });

  test('a custom group is passed straight through', () {
    final q = AttendanceQuery(groups: ['field:department_id', 'day']);
    expect(q.groupSpecs(), ['department_id', 'check_in:day']);
  });
}
