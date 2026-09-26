import 'package:intl/intl.dart';

/// Which slice of time the attendance list covers.
///
/// "This month" is the default: the list used to open on every attendance
/// ever recorded, grouped, which on a company with years of history made
/// the first screen the slowest one in the app.
enum AttendancePeriod {
  today('Today'),
  thisWeek('This week'),
  thisMonth('This month'),
  lastMonth('Last month'),
  thisYear('This year'),
  lastYear('Last year'),
  all('All time'),
  custom('Custom range');

  const AttendancePeriod(this.label);
  final String label;
}

/// A ready-made filter, as in Odoo's own attendance search view (and the
/// DOT BD suite's). [domain] is Odoo domain syntax; [needsField] hides the
/// filter on a server whose hr.attendance lacks that field.
class AttendanceFilterDef {
  const AttendanceFilterDef({
    required this.key,
    required this.label,
    required this.domain,
    required this.group,
    this.needsField,
    this.portal = false,
  });

  final String key;
  final String label;

  /// Filters in the same group are OR-ed, groups are AND-ed — Odoo's rule,
  /// so "My attendance" + "My team" means either, not both.
  final String group;
  final List<dynamic> Function(int uid, DateTime now) domain;
  final String? needsField;

  /// Whether a portal manager can use it. Their data comes through the Kormi
  /// API, which filters by date and employee only.
  final bool portal;
}

/// A ready-made grouping.
class AttendanceGroupDef {
  const AttendanceGroupDef({
    required this.key,
    required this.label,
    required this.spec,
    this.needsField,
    this.portal = false,
  });

  final String key;
  final String label;

  /// Odoo groupby spec, e.g. `check_in:month` or `department_id`.
  final String spec;
  final String? needsField;
  final bool portal;
}

String _dt(DateTime d) => DateFormat('yyyy-MM-dd HH:mm:ss').format(d.toUtc());

/// The filters offered, after Odoo's own "My Attendances / My Team / At Work
/// / Errors / Automatically Checked-Out / Active / Archived Employees" and the
/// suite's "Missing check-out" and late check-ins.
final List<AttendanceFilterDef> attendanceFilters = [
  AttendanceFilterDef(
    key: 'mine',
    group: 'who',
    label: 'My attendance',
    domain: (uid, _) => [
      ['employee_id.user_id', '=', uid],
    ],
  ),
  AttendanceFilterDef(
    key: 'team',
    group: 'who',
    label: 'My team',
    domain: (uid, _) => [
      ['employee_id.parent_id.user_id', '=', uid],
    ],
  ),
  AttendanceFilterDef(
    key: 'at_work',
    group: 'state',
    label: 'At work now',
    domain: (_, __) => [
      ['check_out', '=', false],
    ],
  ),
  AttendanceFilterDef(
    key: 'missing_out',
    group: 'state',
    label: 'Missing check-out',
    // Still open from an earlier day: someone forgot to check out.
    domain: (_, now) => [
      ['check_out', '=', false],
      ['check_in', '<', _dt(DateTime(now.year, now.month, now.day))],
    ],
  ),
  AttendanceFilterDef(
    key: 'errors',
    group: 'state',
    label: 'Errors',
    // Odoo's own definition: 16 hours or more, or open for over a day.
    domain: (_, now) => [
      '|',
      ['worked_hours', '>=', 16],
      '&',
      ['check_out', '=', false],
      ['check_in', '<=', _dt(now.subtract(const Duration(days: 1)))],
    ],
  ),
  AttendanceFilterDef(
    key: 'late',
    group: 'state',
    label: 'Late check-in',
    // The attendance suite's own verdict, after its grace period.
    domain: (_, __) => [
      ['tolerance_late_time', '>', 0],
    ],
    needsField: 'tolerance_late_time',
  ),
  AttendanceFilterDef(
    key: 'overtime',
    group: 'state',
    label: 'Overtime',
    domain: (_, __) => [
      ['overtime_hours', '>', 0],
    ],
    needsField: 'overtime_hours',
  ),
  AttendanceFilterDef(
    key: 'auto_out',
    group: 'state',
    label: 'Automatically checked out',
    domain: (_, __) => [
      ['out_mode', '=', 'auto_check_out'],
    ],
    needsField: 'out_mode',
  ),
  AttendanceFilterDef(
    key: 'active_emp',
    group: 'employee',
    label: 'Active employees',
    domain: (_, __) => [
      ['employee_id.active', '=', true],
    ],
  ),
  AttendanceFilterDef(
    key: 'archived_emp',
    group: 'employee',
    label: 'Archived employees',
    domain: (_, __) => [
      ['employee_id.active', '=', false],
    ],
  ),
];

/// Groupings, after Odoo's "Employee / Department / Manager / Method / Date".
const List<AttendanceGroupDef> attendanceGroups = [
  AttendanceGroupDef(
    key: 'month',
    label: 'Month',
    spec: 'check_in:month',
    portal: true,
  ),
  AttendanceGroupDef(
    key: 'week',
    label: 'Week',
    spec: 'check_in:week',
    portal: true,
  ),
  AttendanceGroupDef(
    key: 'day',
    label: 'Day',
    spec: 'check_in:day',
    portal: true,
  ),
  AttendanceGroupDef(
    key: 'employee',
    label: 'Employee',
    spec: 'employee_id',
    portal: true,
  ),
  AttendanceGroupDef(
    key: 'department',
    label: 'Department',
    spec: 'department_id',
    needsField: 'department_id',
  ),
  AttendanceGroupDef(
    key: 'manager',
    label: 'Manager',
    spec: 'manager_id',
    needsField: 'manager_id',
  ),
  AttendanceGroupDef(
    key: 'method',
    label: 'Check-in method',
    spec: 'in_mode',
    needsField: 'in_mode',
  ),
];

/// One line of "Add custom filter": a field, an operator and a value, the
/// way Odoo's custom filter editor builds a domain.
class CustomCondition {
  const CustomCondition({
    required this.field,
    required this.fieldLabel,
    required this.operator,
    required this.value,
    required this.valueLabel,
  });

  final String field;
  final String fieldLabel;
  final String operator;
  final Object? value;
  final String valueLabel;

  List<dynamic> get term => [field, operator, value];

  String get label => '$fieldLabel ${_operatorText(operator)} $valueLabel';

  static String _operatorText(String op) => switch (op) {
    '=' => 'is',
    '!=' => 'is not',
    'ilike' => 'contains',
    'not ilike' => 'does not contain',
    '>' => 'after',
    '<' => 'before',
    '>=' => 'at least',
    '<=' => 'at most',
    _ => op,
  };
}

/// Everything the list is currently filtered and grouped by.
class AttendanceQuery {
  AttendanceQuery({
    this.period = AttendancePeriod.thisMonth,
    this.customFrom,
    this.customTo,
    Set<String>? filters,
    List<String>? groups,
    List<CustomCondition>? custom,
    this.search = '',
  }) : filters = filters ?? <String>{},
       // Default: each person, their attendances listed inside. A second
       // level by day was noise (one row per day anyway) — the owner asked
       // for it gone; Day stays available in Group by.
       groups = groups ?? <String>['employee'],
       custom = custom ?? <CustomCondition>[];

  AttendancePeriod period;
  DateTime? customFrom;
  DateTime? customTo;
  final Set<String> filters;

  /// Group keys from [attendanceGroups], or `field:<name>` for a custom
  /// group, in nesting order.
  final List<String> groups;
  final List<CustomCondition> custom;
  String search;

  AttendanceQuery copy() => AttendanceQuery(
    period: period,
    customFrom: customFrom,
    customTo: customTo,
    filters: {...filters},
    groups: [...groups],
    custom: [...custom],
    search: search,
  );

  /// How many things differ from a plain list — for the "3 active" badge.
  int get activeCount =>
      filters.length +
      custom.length +
      groups.length +
      (period == AttendancePeriod.all ? 0 : 1) +
      (search.isEmpty ? 0 : 1);

  /// [start, end) of the period in local time, or null for all time.
  (DateTime, DateTime)? range(DateTime now) {
    final today = DateTime(now.year, now.month, now.day);
    return switch (period) {
      AttendancePeriod.today => (today, today.add(const Duration(days: 1))),
      AttendancePeriod.thisWeek => (
        today.subtract(Duration(days: today.weekday - 1)),
        today.add(Duration(days: 8 - today.weekday)),
      ),
      AttendancePeriod.thisMonth => (
        DateTime(now.year, now.month),
        DateTime(now.year, now.month + 1),
      ),
      AttendancePeriod.lastMonth => (
        DateTime(now.year, now.month - 1),
        DateTime(now.year, now.month),
      ),
      AttendancePeriod.thisYear => (DateTime(now.year), DateTime(now.year + 1)),
      AttendancePeriod.lastYear => (DateTime(now.year - 1), DateTime(now.year)),
      AttendancePeriod.custom =>
        customFrom == null
            ? null
            : (
                DateTime(customFrom!.year, customFrom!.month, customFrom!.day),
                DateTime(
                  (customTo ?? customFrom!).year,
                  (customTo ?? customFrom!).month,
                  (customTo ?? customFrom!).day,
                ).add(const Duration(days: 1)),
              ),
      AttendancePeriod.all => null,
    };
  }

  String get periodLabel {
    if (period != AttendancePeriod.custom || customFrom == null) {
      return period.label;
    }
    final f = DateFormat('d MMM yyyy');
    final to = customTo ?? customFrom!;
    return customFrom == to
        ? f.format(customFrom!)
        : '${f.format(customFrom!)} – ${f.format(to)}';
  }

  /// The Odoo domain for all of the above. Filters from the same list are
  /// AND-ed, like picking filters from different groups in Odoo.
  List<dynamic> domain({required int uid, DateTime? now}) {
    now ??= DateTime.now();
    final terms = <List<dynamic>>[];
    final bounds = range(now);
    if (bounds != null) {
      terms.add(['check_in', '>=', _dt(bounds.$1)]);
      terms.add(['check_in', '<', _dt(bounds.$2)]);
    }
    if (search.trim().isNotEmpty) {
      terms.add(['employee_id', 'ilike', search.trim()]);
    }
    final result = <dynamic>[...terms];
    final byGroup = <String, List<List<dynamic>>>{};
    for (final def in attendanceFilters) {
      if (filters.contains(def.key)) {
        byGroup.putIfAbsent(def.group, () => []).add(def.domain(uid, now));
      }
    }
    for (final chosen in byGroup.values) {
      result.addAll(orDomains(chosen));
    }
    for (final c in custom) {
      result.add(c.term);
    }
    return result;
  }

  /// Odoo groupby specs, in order.
  List<String> groupSpecs() => [
    for (final key in groups)
      if (key.startsWith('field:'))
        key.substring(6)
      else
        attendanceGroups.firstWhere((g) => g.key == key).spec,
  ];

  String groupLabel(String key) {
    if (key.startsWith('field:')) return key.substring(6);
    return attendanceGroups
        .firstWhere(
          (g) => g.key == key,
          orElse: () => AttendanceGroupDef(key: key, label: key, spec: key),
        )
        .label;
  }
}

/// How many whole expressions a prefix-notation domain holds at its top
/// level. `[a, b]` is two (implicitly AND-ed); `['|', a, b]` is one.
int _topLevel(List<dynamic> domain) {
  var count = 0;
  var i = 0;
  // Each operator consumes its operands; walk expressions one by one.
  int skip(int at) {
    final item = domain[at];
    if (item == '&' || item == '|') return skip(skip(at + 1));
    if (item == '!') return skip(at + 1);
    return at + 1;
  }

  while (i < domain.length) {
    i = skip(i);
    count++;
  }
  return count;
}

/// One expression equal to [domain]: its implicit ANDs made explicit.
List<dynamic> _asOne(List<dynamic> domain) {
  final n = _topLevel(domain);
  return [for (var k = 1; k < n; k++) '&', ...domain];
}

/// The OR of several domains, as one prefix-notation domain.
List<dynamic> orDomains(List<List<dynamic>> domains) {
  if (domains.isEmpty) return const [];
  if (domains.length == 1) return domains.first;
  return [
    for (var k = 1; k < domains.length; k++) '|',
    for (final d in domains) ..._asOne(d),
  ];
}
