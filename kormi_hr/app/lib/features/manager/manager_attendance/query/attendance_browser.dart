import 'package:flutter/foundation.dart';
import 'package:intl/intl.dart';

import '../../../../core/api/kormi_plane.dart';
import '../../../../core/const/pagination.dart';
import '../../../../core/services/odoo_session_manager.dart';
import 'attendance_query.dart';

/// One attendance row, as the list shows it.
class AttendanceRow {
  AttendanceRow({
    required this.id,
    required this.employeeName,
    required this.checkIn,
    required this.checkOut,
    required this.workedHours,
    required this.lateMinutes,
    this.lateActualMinutes,
  });

  final int id;
  final String employeeName;
  final DateTime? checkIn;
  final DateTime? checkOut;
  final double workedHours;

  /// After the suite's grace period; null where no suite is installed.
  final int? lateMinutes;

  /// From the schedule's start, before the grace period.
  final int? lateActualMinutes;

  static DateTime? _utc(Object? v) => v is String && v.isNotEmpty
      ? DateTime.tryParse('${v.replaceFirst(' ', 'T')}Z')?.toLocal()
      : null;

  factory AttendanceRow.fromJson(Map<String, dynamic> j) {
    final emp = j['employee_id'];
    return AttendanceRow(
      id: (j['id'] as num?)?.toInt() ?? 0,
      employeeName: emp is List && emp.length > 1 ? '${emp[1]}' : '',
      checkIn: _utc(j['check_in']),
      checkOut: _utc(j['check_out']),
      workedHours: (j['worked_hours'] as num?)?.toDouble() ?? 0,
      lateMinutes: (j['tolerance_late_time'] as num?)?.toInt(),
      lateActualMinutes: (j['late_check_in'] as num?)?.toInt(),
    );
  }
}

/// A group in the tree: its label and count, and — once opened — either the
/// groups one level down or the attendance rows themselves.
class AttendanceGroupNode {
  AttendanceGroupNode({
    required this.label,
    required this.count,
    required this.domain,
    required this.level,
    this.employeeId,
  });

  final String label;
  final int count;

  /// Set on employee groups: the header shows the person's photo.
  final int? employeeId;

  /// The full domain of everything under this group.
  final List<dynamic> domain;
  final int level;

  bool expanded = false;
  bool loading = false;
  List<AttendanceGroupNode>? children;
  final List<AttendanceRow> rows = [];
  bool hasMoreRows = false;
  bool loadingMoreRows = false;
}

/// The attendance list behind the Attendance tab: a query (period, filters,
/// custom conditions, groupings), a lazily opened group tree, and paged rows.
///
/// Built fresh instead of on the old provider, which only knew "month then
/// employee" and cached by those two by name. Here any grouping Odoo can
/// group by works the same way, one level at a time, so opening a month does
/// not load its thousand rows until a leaf is opened.
class AttendanceBrowser extends ChangeNotifier {
  AttendanceBrowser({AttendanceQuery? initial})
    : query = initial ?? AttendanceQuery();

  static const _model = 'hr.attendance';

  AttendanceQuery query;

  /// hr.attendance fields this server has, with their type, label, whether
  /// they can be grouped, and selection values. Drives which ready-made
  /// filters show and what custom filters/groups can be built from.
  Map<String, Map<String, dynamic>> fields = {};

  bool get portal => KormiAccess.usesPortalPlane;

  bool loading = false;
  String? error;
  int total = 0;

  /// Top-level groups, or null when the list is not grouped.
  List<AttendanceGroupNode>? groups;

  /// The rows when the list is not grouped.
  final List<AttendanceRow> rows = [];
  bool hasMoreRows = false;
  bool loadingMoreRows = false;

  int _uid = 0;
  int _generation = 0;

  bool has(String field) => fields.containsKey(field);

  List<AttendanceFilterDef> get availableFilters => [
    for (final f in attendanceFilters)
      if ((f.needsField == null || has(f.needsField!)) && (!portal || f.portal))
        f,
  ];

  List<AttendanceGroupDef> get availableGroups => [
    for (final g in attendanceGroups)
      if ((g.needsField == null || has(g.needsField!)) &&
          (!portal || g.portal) &&
          // Week buckets from the portal API are weeks of the month, which
          // no date range can be rebuilt from.
          !(portal && g.key == 'week'))
        g,
  ];

  /// Fields that can be offered in "Add custom filter".
  List<MapEntry<String, Map<String, dynamic>>> get filterableFields {
    const types = {
      'char',
      'many2one',
      'selection',
      'float',
      'integer',
      'monetary',
      'date',
      'datetime',
      'boolean',
    };
    final list = fields.entries
        .where(
          (e) =>
              types.contains(e.value['type']) &&
              e.value['searchable'] != false &&
              !e.key.startsWith('__') &&
              e.key != 'id',
        )
        .toList();
    list.sort(
      (a, b) => '${a.value['string']}'.compareTo('${b.value['string']}'),
    );
    return list;
  }

  /// Fields that can be offered in "Add custom group".
  List<MapEntry<String, Map<String, dynamic>>> get groupableFields {
    const types = {
      'char',
      'many2one',
      'selection',
      'date',
      'datetime',
      'boolean',
    };
    final list = fields.entries
        .where(
          (e) =>
              types.contains(e.value['type']) &&
              e.value['store'] == true &&
              e.value['groupable'] != false &&
              !e.key.startsWith('__'),
        )
        .toList();
    list.sort(
      (a, b) => '${a.value['string']}'.compareTo('${b.value['string']}'),
    );
    return list;
  }

  String fieldLabel(String name) => '${fields[name]?['string'] ?? name}';

  Future<void> start() async {
    final session = await OdooSessionManager.getCurrentSession();
    _uid = session?.userId ?? 0;
    if (!portal) {
      try {
        final raw = await OdooSessionManager.safeCallKw({
          'model': _model,
          'method': 'fields_get',
          'args': [],
          'kwargs': {
            'attributes': [
              'string',
              'type',
              'store',
              'searchable',
              'groupable',
              'selection',
              'relation',
            ],
          },
        });
        if (raw is Map) {
          fields = raw.map(
            (k, v) => MapEntry('$k', Map<String, dynamic>.from(v as Map)),
          );
        }
      } catch (_) {
        // Without field info the ready-made filters that need a field are
        // hidden; the rest still work.
      }
    }
    await reload();
  }

  /// Apply a new query: everything below is reloaded from the top.
  Future<void> apply(AttendanceQuery next) async {
    query = next;
    await reload();
  }

  Future<void> setSearch(String text) async {
    if (text.trim() == query.search) return;
    query = query.copy()..search = text.trim();
    await reload();
  }

  Future<void> reload() async {
    final generation = ++_generation;
    loading = true;
    error = null;
    groups = null;
    rows.clear();
    notifyListeners();
    try {
      final domain = query.domain(uid: _uid);
      final specs = query.groupSpecs();
      if (specs.isEmpty) {
        final page = await _fetchRows(domain, 0);
        if (generation != _generation) return;
        rows.addAll(page);
        hasMoreRows = page.length >= KormiPaging.pageSize;
        total = await _count(domain);
      } else {
        final level0 = await _fetchGroups(domain, specs, 0);
        if (generation != _generation) return;
        groups = level0;
        total = level0.fold(0, (sum, g) => sum + g.count);
      }
    } catch (e) {
      if (generation != _generation) return;
      error = 'Could not load attendance.';
      if (kDebugMode) debugPrint('attendance browser: $e');
    }
    if (generation != _generation) return;
    loading = false;
    notifyListeners();
  }

  Future<void> toggle(AttendanceGroupNode node) async {
    if (node.expanded) {
      node.expanded = false;
      notifyListeners();
      return;
    }
    node.expanded = true;
    if (node.children != null || node.rows.isNotEmpty) {
      notifyListeners();
      return;
    }
    node.loading = true;
    notifyListeners();
    try {
      final specs = query.groupSpecs();
      if (node.level + 1 < specs.length) {
        node.children = await _fetchGroups(node.domain, specs, node.level + 1);
      } else {
        final page = await _fetchRows(node.domain, 0);
        node.rows.addAll(page);
        node.hasMoreRows = page.length >= KormiPaging.pageSize;
      }
    } catch (e) {
      if (kDebugMode) debugPrint('attendance browser group: $e');
    }
    node.loading = false;
    notifyListeners();
  }

  Future<void> loadMoreRows([AttendanceGroupNode? node]) async {
    final target = node;
    if (target == null) {
      if (loadingMoreRows || !hasMoreRows) return;
      loadingMoreRows = true;
      notifyListeners();
      final page = await _fetchRows(query.domain(uid: _uid), rows.length);
      rows.addAll(page);
      hasMoreRows = page.length >= KormiPaging.pageSize;
      loadingMoreRows = false;
    } else {
      if (target.loadingMoreRows || !target.hasMoreRows) return;
      target.loadingMoreRows = true;
      notifyListeners();
      final page = await _fetchRows(target.domain, target.rows.length);
      target.rows.addAll(page);
      target.hasMoreRows = page.length >= KormiPaging.pageSize;
      target.loadingMoreRows = false;
    }
    notifyListeners();
  }

  // ── Odoo ─────────────────────────────────────────────────────────────────

  Future<int> _count(List<dynamic> domain) async {
    final raw = await OdooSessionManager.safeCallKw({
      'model': _model,
      'method': 'search_count',
      'args': [domain],
      'kwargs': {},
    });
    return raw is num ? raw.toInt() : 0;
  }

  Future<List<AttendanceRow>> _fetchRows(
    List<dynamic> domain,
    int offset,
  ) async {
    final raw = await OdooSessionManager.safeCallKw({
      'model': _model,
      'method': 'search_read',
      'args': [],
      'kwargs': {
        'domain': domain,
        'fields': [
          'employee_id',
          'check_in',
          'check_out',
          'worked_hours',
          if (has('tolerance_late_time')) 'tolerance_late_time',
          if (has('late_check_in')) 'late_check_in',
        ],
        'order': 'check_in desc',
        'limit': KormiPaging.pageSize,
        'offset': offset,
      },
    });
    if (raw is! List) return const [];
    return raw
        .whereType<Map>()
        .map((e) => AttendanceRow.fromJson(Map<String, dynamic>.from(e)))
        .toList();
  }

  Future<List<AttendanceGroupNode>> _fetchGroups(
    List<dynamic> parent,
    List<String> specs,
    int level,
  ) async {
    final spec = specs[level];
    final raw = await OdooSessionManager.groupRead(
      model: _model,
      domain: parent,
      groupby: [spec],
    );
    final list = raw is List ? raw : const [];
    final field = spec.split(':').first;
    final nodes = <AttendanceGroupNode>[];
    for (final item in list.whereType<Map>()) {
      final row = Map<String, dynamic>.from(item);
      final value = row.containsKey(spec) ? row[spec] : row[field];
      final count =
          (row['__count'] ?? row['${field}_count'] ?? row['${spec}_count'])
              as num?;
      nodes.add(
        AttendanceGroupNode(
          label: _label(field, spec, value),
          count: count?.toInt() ?? 0,
          domain: _subDomain(parent, row, field, spec, value),
          level: level,
          employeeId:
              field == 'employee_id' && value is List && value.isNotEmpty
              ? (value.first as num?)?.toInt()
              : null,
        ),
      );
    }
    return nodes;
  }

  String _label(String field, String spec, Object? value) {
    if (value == null || value == false) return 'None';
    if (value is List && value.length > 1) return '${value[1]}';
    final type = fields[field]?['type'];
    if (type == 'selection') {
      final options = fields[field]?['selection'];
      if (options is List) {
        for (final o in options) {
          if (o is List && o.length > 1 && o[0] == value) return '${o[1]}';
        }
      }
    }
    if (type == 'boolean') return value == true ? 'Yes' : 'No';
    // The portal API labels months "2026-09" and days "2026-09-23".
    final text = '$value';
    if (spec.endsWith(':month')) {
      final d = DateTime.tryParse('$text-01');
      if (d != null) return DateFormat('MMMM yyyy').format(d);
    }
    if (spec.endsWith(':day')) {
      final d = DateTime.tryParse(text);
      if (d != null) return DateFormat('EEE d MMM yyyy').format(d);
    }
    return text;
  }

  /// The domain of everything in one group. Odoo up to 19.0 gives it whole
  /// (`__domain`); 19.5+ gives only the group's own condition
  /// (`__extra_domain`) to add to the parent's. The portal API gives
  /// neither, so it is rebuilt from the value.
  List<dynamic> _subDomain(
    List<dynamic> parent,
    Map<String, dynamic> row,
    String field,
    String spec,
    Object? value,
  ) {
    final full = row['__domain'];
    if (full is List) return full;
    final extra = row['__extra_domain'];
    if (extra is List) return [...parent, ...extra];

    if (value is List && value.isNotEmpty) {
      return [
        ...parent,
        [field, '=', value.first],
      ];
    }
    if (value == null || value == false) {
      return [
        ...parent,
        [field, '=', false],
      ];
    }
    final text = '$value';
    DateTime? from;
    DateTime? to;
    if (spec.endsWith(':month')) {
      from = DateTime.tryParse('$text-01');
      if (from != null) to = DateTime(from.year, from.month + 1);
    } else if (spec.endsWith(':day')) {
      from = DateTime.tryParse(text);
      if (from != null) to = from.add(const Duration(days: 1));
    } else if (spec.endsWith(':year')) {
      final y = int.tryParse(text);
      if (y != null) {
        from = DateTime(y);
        to = DateTime(y + 1);
      }
    }
    if (from != null && to != null) {
      final f = DateFormat('yyyy-MM-dd HH:mm:ss');
      return [
        ...parent,
        [field, '>=', f.format(from)],
        [field, '<', f.format(to)],
      ];
    }
    return [
      ...parent,
      [field, '=', value],
    ];
  }
}
