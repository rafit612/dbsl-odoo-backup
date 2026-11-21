import 'dart:async';

/// Where the Hikvision terminal screens get their data.
///
/// The screens speak ONE vocabulary: the method names and answer shapes of the Odoo Hikvision module
/// (`biometric.device.details.hik_people`, `hr.employee.hik_panel_finger`, ...). Odoo passes them through;
/// the TimeTrex side translates each one to the HRTIME plugin (`APIHrtimeHikvisionPlugin`) and reshapes the answer.
/// lib/odoo and lib/timetrex never import each other: each sets [HikService.backend] before showing the screens.
class HikBackend {
  const HikBackend({
    required this.system,
    required this.call,
    required this.access,
    required this.identity,
    required this.errorText,
    this.userId,
  });

  /// "TimeTrex" or "Odoo", for texts such as "Not in TimeTrex".
  final String system;

  /// `model` is `biometric.device.details` (terminals), `hr.employee` (one person), `hr.department`,
  /// `resource.calendar`, `resource.calendar.leaves`, `hikvision.isup.pending`, `hikvision.isup.howto`, `res.users`.
  /// [ids] are the record ids the method runs on (empty for model methods).
  final Future<dynamic> Function(
    String model,
    String method,
    List<dynamic> ids,
    List<dynamic> args,
    Map<String, dynamic> kwargs,
  )
  call;

  /// Is Hikvision there (latest module / latest plugin) and may this user administer it?
  final Future<HikAccess?> Function() access;

  /// Server and user, so a cached answer is never shown to another user.
  final Future<String> Function() identity;

  /// A sentence a person can act on, for an error thrown by [call].
  final String Function(Object error) errorText;

  /// The signed-in user's id (Odoo: each user chooses their own notifications).
  final Future<int?> Function()? userId;
}

/// What this user sees. Null from [HikBackend.access] means: show nothing at all.
class HikAccess {
  const HikAccess({
    this.version = '',
    this.odooOnly = false,
    this.features = const {},
    this.updateText,
    this.updateFeatures = const [],
  });
  final String version;

  /// Set when the server has the Hikvision module / plugins but too old for these screens: the menu shows only
  /// this sentence (what to update), never a broken screen.
  final String? updateText;

  /// What the newer module / plugins bring, shown when the person taps the update row.
  final List<String> updateFeatures;

  /// Odoo-only extras (Same as in Odoo, holidays, employee lists, leaving wizard).
  final bool odooOnly;
  final Set<String> features;
  bool has(String f) => features.contains(f);
}

const hikNewFeatures = [
  'Terminals on the phone: status, connect a new terminal over ISUP, restart, the clock',
  'People: add, link, block, copy to other terminals; fingers on a drawing of two hands, cards, faces',
  'Who may enter when (schedules), departments, the door, network and Wi-Fi, security in plain words',
  'Punches and the terminal log; Terminal alerts for each admin',
  'Portal managers as terminal admins (with the kormiDotHRM access grant)',
];

class HikException implements Exception {
  const HikException(this.message);
  final String message;
  @override
  String toString() => message;
}

class HikService {
  static HikBackend? backend;
  static HikAccess? _access;
  static String? _accessFor;

  static String get system => backend?.system ?? 'TimeTrex';
  static bool get isOdoo => system == 'Odoo';
  static HikAccess? get current => _access;

  static Future<dynamic> call(
    String model,
    String method, {
    List<dynamic> ids = const [],
    List<dynamic> args = const [],
    Map<String, dynamic> kwargs = const {},
  }) {
    final b = backend;
    if (b == null) throw const HikException('Sign in first.');
    return b.call(model, method, ids, args, kwargs);
  }

  /// A method of the terminals model, on one terminal.
  static Future<dynamic> dev(
    int id,
    String method, [
    List<dynamic> args = const [],
    Map<String, dynamic> kwargs = const {},
  ]) => call('biometric.device.details', method, ids: [id], args: args, kwargs: kwargs);

  /// A model-level method of the terminals model (no terminal).
  static Future<dynamic> devs(String method, [List<dynamic> args = const [], Map<String, dynamic> kwargs = const {}]) =>
      call('biometric.device.details', method, args: args, kwargs: kwargs);

  /// A method of the employee panel (one person).
  static Future<dynamic> emp(Object id, String method, [List<dynamic> args = const []]) =>
      call('hr.employee', method, ids: [id], args: args);

  static Future<Map<String, dynamic>> map(Future<dynamic> f) async {
    final v = await f;
    if (v is Map) return Map<String, dynamic>.from(v);
    return <String, dynamic>{};
  }

  static List<Map<String, dynamic>> rows(dynamic v) =>
      v is List ? v.whereType<Map>().map(Map<String, dynamic>.from).toList() : const [];

  static Future<HikAccess?> access({bool refresh = false}) async {
    final b = backend;
    if (b == null) return null;
    final who = '${b.system}|${await b.identity()}';
    if (!refresh && _accessFor == who) return _access;
    try {
      _access = await b.access();
    } catch (_) {
      _access = null;
    }
    _accessFor = who;
    return _access;
  }

  static String errorText(Object e) {
    if (e is HikException) return e.message;
    return backend?.errorText(e) ?? 'Could not reach the server.';
  }
}
