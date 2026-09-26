import 'package:flutter/foundation.dart';

import 'kormi_api.dart';
import 'kormi_plane.dart';

/// Makes the app's existing screens work for a portal user without changing
/// them.
///
/// Every data call in this app funnels through
/// `OdooSessionManager.callKwWithCompany`, and for a portal user a plain
/// `call_kw` on `hr.attendance` or `hr.employee` is refused outright — there
/// is no ACL for them, by design, because granting one would promote them to a
/// billable internal user. So rather than build a parallel set of screens, the
/// data layer answers the same question from a different source: this bridge
/// sits at that one choke point, recognises the calls the Kormi endpoints can
/// serve, and returns results **in the shape `call_kw` would have returned**.
///
/// Two rules keep this honest:
///
/// * **Internal users are never touched.** [handle] returns null for them
///   immediately, so the existing path is bit-for-bit unchanged.
/// * **An unmapped call fails loudly.** Silently returning an empty list would
///   look like "this employee has no attendance" — a wrong answer that looks
///   like a real one. Anything not covered throws, so it shows up as a bug
///   instead of as bad data.
class KormiCallKwBridge {
  const KormiCallKwBridge._();

  /// Returns a [_Handled] wrapper when this call was served through the Kormi
  /// plane, or null when the caller should proceed with a normal `call_kw`.
  static Future<_Handled?> handle(Map<String, dynamic> payload) async {
    if (!KormiAccess.usesPortalPlane) return null;

    final model = payload['model'] as String?;
    final method = payload['method'] as String?;
    if (model == null || method == null) return null;

    // Models a portal user has no rights on, and which the Kormi endpoints
    // cover. Anything else (res.company, res.users, ir.module.module …) a
    // portal user can legitimately read, so let it through untouched.
    // A portal user may READ their own res.partner, so reads pass through, but
    // Odoo refuses the WRITE. Without this the profile screen's save failed and
    // its offline queue then showed the edit locally as if it had been saved.
    if (model == 'res.partner' && method == 'write') {
      return _Handled(await _ownContactWrite(payload));
    }

    // The manager screens' other reads (time off, allocations, the leave
    // calendar, public employee cards, labels) go to the server's read-only
    // window, which answers exactly as call_kw would — scoped to the grant's
    // people. Anything that writes is refused there ("view only").
    const proxied = {
      'hr.leave',
      'hr.leave.allocation',
      'hr.leave.report.calendar',
      'hr.employee.public',
      'hr.leave.type',
      'hr.work.entry.type',
      'hr.department',
    };
    const reads = {
      'search_read',
      'search_count',
      'read',
      'read_group',
      'formatted_read_group',
      'fields_get',
    };
    if (proxied.contains(model) ||
        (model == 'hr.attendance' &&
            (KormiAccess.isManager
                ? reads.contains(method)
                : const {'fields_get', 'read'}.contains(method)))) {
      return _Handled(await _proxy(model, method, payload));
    }

    const bridged = {'hr.attendance', 'hr.employee'};
    if (!bridged.contains(model)) return null;

    switch ('$model.$method') {
      case 'hr.attendance.search_read':
        return _Handled(await _attendanceSearchRead(payload));
      case 'hr.attendance.search_count':
        return _Handled((await _attendanceRows(payload)).length);
      case 'hr.attendance.read_group':
        return _Handled(await _attendanceReadGroup(payload));
      case 'hr.attendance.write':
        return _Handled(await _attendanceWrite(payload));
      case 'hr.employee.search_read':
      case 'hr.employee.read':
        return _Handled(await _employeeSearchRead(payload));
      case 'hr.employee.search_count':
        return _Handled((await _employeeRows()).length);
      default:
        throw KormiBridgeUnsupported(model, method);
    }
  }

  static Future<Object?> _proxy(
    String model,
    String method,
    Map<String, dynamic> payload,
  ) async {
    final kwargs = Map<String, dynamic>.from(
      (payload['kwargs'] as Map?) ?? const {},
    )..remove('context');
    final r = await KormiApi.call('/portal/orm', {
      'model': model,
      'method': method,
      'args': payload['args'] ?? const [],
      'kwargs': kwargs,
    });
    if (!r.ok) throw KormiBridgeRefused(r);
    return r.data['result'];
  }

  // ── hr.attendance ───────────────────────────────────────────────────────

  static Future<List<Map<String, Object?>>> _attendanceRows(
    Map<String, dynamic> payload,
  ) async {
    final kwargs = _kwargs(payload);
    final domain = _domain(payload);
    final id = _intEquals(domain, 'id');
    if (id != null) {
      final detail = await KormiApi.attendanceDetail(id);
      if (!detail.ok) throw KormiBridgeRefused(detail);
      return [detail.data];
    }

    final result = await KormiApi.attendanceList(
      dateFrom: _dateBound(domain, 'check_in', ['>=', '>']),
      dateTo: _dateBound(domain, 'check_in', ['<=', '<']),
      employeeId: _intEquals(domain, 'employee_id'),
      limit: (kwargs['limit'] as int?) ?? 200,
      offset: (kwargs['offset'] as int?) ?? 0,
    );
    if (!result.ok) throw KormiBridgeRefused(result);
    return result.records;
  }

  static Future<List<Map<String, Object?>>> _attendanceSearchRead(
    Map<String, dynamic> payload,
  ) async {
    final rows = await _attendanceRows(payload);
    final fields = _fields(payload);
    return rows.map((row) => _reshapeAttendance(row, fields)).toList();
  }

  /// The endpoint returns `employee_id: 37` plus `employee_name`, while
  /// `call_kw` returns the Many2one as `[37, 'Name']`. The screens were
  /// written against the second shape, so convert — getting this wrong is how
  /// a widget ends up rendering "37" as somebody's name.
  static Map<String, Object?> _reshapeAttendance(
    Map<String, Object?> row,
    List<String> fields,
  ) {
    final employeeId = row['employee_id'];
    final full = <String, Object?>{
      'id': row['id'],
      'employee_id': employeeId is int
          ? [employeeId, row['employee_name'] ?? '']
          : false,
      'check_in': row['check_in'] ?? false,
      'check_out': row['check_out'] ?? false,
      'worked_hours': row['worked_hours'] ?? 0.0,
      'in_latitude': row['check_in_lat'],
      'in_longitude': row['check_in_lng'],
      'out_latitude': row['check_out_lat'],
      'out_longitude': row['check_out_lng'],
      'kormi_source': row['source'],
    };
    if (fields.isEmpty) return full;
    // Honour the requested field list, and always keep id — call_kw does.
    return {
      for (final key in {'id', ...fields})
        if (full.containsKey(key)) key: full[key],
    };
  }

  /// `read_group` done client-side over the rows the grant already allows.
  ///
  /// The manager attendance screen is built on grouped aggregates (that is how
  /// it fills the per-employee rows and the "0-0/0" pager), so without this the
  /// screen renders empty for a portal manager. Aggregating in Dart is
  /// acceptable *here specifically* because the portal plane's row set is
  /// already bounded by the grant — one employee, or one team — rather than a
  /// whole company's history. It would be the wrong approach for an internal
  /// user, and internal users never reach this code.
  static Future<List<Map<String, Object?>>> _attendanceReadGroup(
    Map<String, dynamic> payload,
  ) async {
    final kwargs = _kwargs(payload);
    final args = payload['args'];

    List<String> listArg(Object? value) =>
        value is List ? value.map((e) => '$e').toList() : const <String>[];

    // Odoo accepts read_group positionally (domain, fields, groupby) or by
    // keyword, and the app's services use both spellings.
    var fields = listArg(kwargs['fields']);
    var groupby = listArg(kwargs['groupby']);
    if (args is List) {
      if (fields.isEmpty && args.length > 1) fields = listArg(args[1]);
      if (groupby.isEmpty && args.length > 2) groupby = listArg(args[2]);
    }

    // Aggregate over everything in scope, not one page of it — a count that
    // only counted the current page would be worse than no count.
    final rows = await _attendanceRows({
      ...payload,
      'kwargs': {...kwargs, 'limit': 1000, 'offset': 0},
    });

    if (groupby.isEmpty) {
      return [_aggregate(rows, fields, const {})];
    }

    // Only the first groupby level is honoured. Nested grouping is not
    // something these screens ask for, and guessing at it would produce
    // plausible-looking but wrong subtotals.
    final key = groupby.first;
    final buckets = <String, List<Map<String, Object?>>>{};
    final labels = <String, Object?>{};

    for (final row in rows) {
      final (bucket, label) = _groupKey(row, key);
      buckets.putIfAbsent(bucket, () => []).add(row);
      labels[bucket] = label;
    }

    return buckets.entries
        .map((e) => _aggregate(e.value, fields, {key: labels[e.key]}))
        .toList();
  }

  /// Resolve one row's bucket for a groupby spec, including Odoo's
  /// `field:granularity` date syntax.
  static (String, Object?) _groupKey(Map<String, Object?> row, String spec) {
    final parts = spec.split(':');
    final field = parts.first;
    final granularity = parts.length > 1 ? parts[1] : null;

    if (field == 'employee_id') {
      final id = row['employee_id'];
      final name = row['employee_name'] ?? '';
      return ('$id', id is int ? [id, name] : false);
    }

    final raw = row[field] ?? row['check_in'];
    final text = raw is String ? raw : '';
    if (text.isEmpty) return ('false', false);

    final date = DateTime.tryParse(text);
    if (date == null) return (text, text);

    switch (granularity) {
      case 'month':
        final label = '${date.year}-${date.month.toString().padLeft(2, '0')}';
        return (label, label);
      case 'week':
        final week = ((date.day - 1) ~/ 7) + 1;
        final label = 'W$week ${date.year}';
        return (label, label);
      case 'year':
        return ('${date.year}', '${date.year}');
      default:
        final label = text.split(' ').first;
        return (label, label);
    }
  }

  /// Build one read_group result row: the group value, the count under every
  /// name Odoo has used for it, and each requested aggregate.
  static Map<String, Object?> _aggregate(
    List<Map<String, Object?>> rows,
    List<String> fields,
    Map<String, Object?> groupValues,
  ) {
    final out = <String, Object?>{...groupValues};
    out['__count'] = rows.length;
    for (final key in groupValues.keys) {
      // Odoo <17 returned the count as `<groupby>_count`; newer versions use
      // `__count`. Emit both so either reader finds it.
      out['${key}_count'] = rows.length;
    }

    for (final spec in fields) {
      final parts = spec.split(':');
      final field = parts.first;
      final func = parts.length > 1 ? parts[1] : 'sum';
      if (groupValues.containsKey(field)) continue;

      if (func == 'count') {
        out[spec] = rows.length;
        continue;
      }
      final values = rows
          .map((r) => r[field])
          .whereType<num>()
          .map((n) => n.toDouble())
          .toList();
      if (values.isEmpty) {
        out[field] = 0;
        continue;
      }
      out[field] = switch (func) {
        'avg' => values.reduce((a, b) => a + b) / values.length,
        'max' => values.reduce((a, b) => a > b ? a : b),
        'min' => values.reduce((a, b) => a < b ? a : b),
        _ => values.reduce((a, b) => a + b),
      };
    }
    return out;
  }

  static Future<bool> _attendanceWrite(Map<String, dynamic> payload) async {
    if (!KormiAccess.canEditAttendance) {
      throw KormiBridgeRefused(
        KormiResult.failure(
          'capability_denied',
          'Your access is view-only. Ask HR for edit permission.',
        ),
      );
    }
    final args = payload['args'];
    if (args is! List || args.length < 2) {
      throw KormiBridgeUnsupported('hr.attendance', 'write (bad args)');
    }
    final ids = args[0];
    final values = args[1];
    if (ids is! List || ids.isEmpty || values is! Map) {
      throw KormiBridgeUnsupported('hr.attendance', 'write (bad args)');
    }

    // The endpoint edits one record at a time on purpose: each edit is audited
    // individually with its own before/after, and a silent multi-write would
    // lose that.
    for (final id in ids) {
      final result = await KormiApi.editAttendance(
        attendanceId: id as int,
        checkIn: values['check_in'] as String?,
        checkOut: values['check_out'] as String?,
        reason: values['kormi_reason'] as String?,
      );
      if (!result.ok) throw KormiBridgeRefused(result);
    }
    return true;
  }

  // ── hr.employee ─────────────────────────────────────────────────────────

  static Future<List<Map<String, Object?>>> _employeeRows() async {
    // A grant with team scope can see colleagues; a self-scoped one cannot, and
    // /portal/team would rightly refuse. Ask for the team only when allowed,
    // and fall back to just this person.
    if (KormiAccess.canViewTeam) {
      final team = await KormiApi.team();
      if (team.ok) {
        final employees = team.data['employees'];
        if (employees is List) {
          return employees
              .whereType<Map>()
              .map((e) => Map<String, Object?>.from(e))
              .toList();
        }
      }
    }
    final profile = await KormiApi.profile();
    if (!profile.ok) throw KormiBridgeRefused(profile);
    final d = profile.data;
    return [
      {
        'id': d['employee_id'],
        'name': d['name'],
        'job_title': d['job_title'],
        'department': d['department'],
        'work_email': d['work_email'],
        'work_phone': d['work_phone'],
        'manager': d['manager'],
        'company': d['company'],
      },
    ];
  }

  static Future<List<Map<String, Object?>>> _employeeSearchRead(
    Map<String, dynamic> payload,
  ) async {
    final rows = await _employeeRows();
    final fields = _fields(payload);
    return rows.map((row) {
      final full = <String, Object?>{
        'id': row['id'],
        'name': row['name'] ?? '',
        'job_title': row['job_title'] ?? false,
        'work_email': row['work_email'] ?? false,
        'work_phone': row['work_phone'] ?? false,
        // Departments and managers come back as plain names here, so present
        // them as Many2one pairs with a 0 id: the screens read [1] for the
        // label, and a fake id is safer than a wrong one.
        'department_id': row['department'] is String
            ? [0, row['department']]
            : false,
        'parent_id': row['manager'] is String ? [0, row['manager']] : false,
        'company_id': row['company'] is String ? [0, row['company']] : false,
      };
      if (fields.isEmpty) return full;
      return {
        for (final key in {'id', ...fields})
          if (full.containsKey(key)) key: full[key],
      };
    }).toList();
  }

  // ── res.partner (own contact only) ──────────────────────────────────────

  static Future<bool> _ownContactWrite(Map<String, dynamic> payload) async {
    final args = payload['args'];
    if (args is! List ||
        args.length < 2 ||
        args[0] is! List ||
        args[1] is! Map) {
      throw KormiBridgeUnsupported('res.partner', 'write (bad args)');
    }
    final ids = (args[0] as List).whereType<int>().toList();
    // The profile screen only ever edits one record — the user's own. A
    // multi-record write from a portal session is not something to guess at.
    if (ids.length != 1) {
      throw KormiBridgeUnsupported('res.partner', 'write (multiple records)');
    }
    final result = await KormiApi.updateOwnContact(
      Map<String, Object?>.from(args[1] as Map),
      partnerId: ids.first,
    );
    if (!result.ok) throw KormiBridgeRefused(result);
    return true;
  }

  // ── domain / kwargs helpers ─────────────────────────────────────────────

  static Map<String, Object?> _kwargs(Map<String, dynamic> payload) {
    final raw = payload['kwargs'];
    return raw is Map ? Map<String, Object?>.from(raw) : const {};
  }

  static List<String> _fields(Map<String, dynamic> payload) {
    final fromKwargs = _kwargs(payload)['fields'];
    if (fromKwargs is List) return fromKwargs.map((e) => '$e').toList();
    final args = payload['args'];
    if (args is List && args.length > 1 && args[1] is List) {
      return (args[1] as List).map((e) => '$e').toList();
    }
    return const [];
  }

  static List<Object?> _domain(Map<String, dynamic> payload) {
    final args = payload['args'];
    if (args is List && args.isNotEmpty && args.first is List) {
      return args.first as List<Object?>;
    }
    final fromKwargs = _kwargs(payload)['domain'];
    return fromKwargs is List ? fromKwargs : const [];
  }

  /// Pull a date bound out of a domain leaf like `['check_in', '>=', '2026-09-01']`.
  static String? _dateBound(
    List<Object?> domain,
    String field,
    List<String> operators,
  ) {
    for (final leaf in domain) {
      if (leaf is List && leaf.length == 3 && leaf[0] == field) {
        if (operators.contains(leaf[1])) return '${leaf[2]}';
      }
    }
    return null;
  }

  static int? _intEquals(List<Object?> domain, String field) {
    for (final leaf in domain) {
      if (leaf is List && leaf.length == 3 && leaf[0] == field) {
        if (leaf[1] == '=' && leaf[2] is int) return leaf[2] as int;
      }
    }
    return null;
  }
}

/// Wrapper so a legitimately-null result can be told apart from "not handled".
class _Handled {
  const _Handled(this.value);

  final Object? value;
}

typedef KormiHandled = _Handled;

/// A call the portal plane cannot serve. Thrown rather than swallowed: an empty
/// list here would be indistinguishable from a real empty result.
class KormiBridgeUnsupported implements Exception {
  KormiBridgeUnsupported(this.model, this.method) {
    debugPrint('kormi: no portal mapping for $model.$method');
  }

  final String model;
  final String method;

  @override
  String toString() =>
      'This screen is not available on a portal account yet '
      '($model.$method has no mobile endpoint).';
}

/// The server refused, with a reason worth showing the user.
class KormiBridgeRefused implements Exception {
  KormiBridgeRefused(this.result);

  final KormiResult result;

  String get code => result.error ?? 'unknown_error';

  @override
  String toString() => result.displayMessage;
}
