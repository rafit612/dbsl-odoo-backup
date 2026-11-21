import 'hik_service.dart';

import '../../core/api/kormi_api.dart';
import '../../core/api/kormi_plane.dart';
import '../../core/exceptions/odoo_user_message.dart';
import '../../core/services/odoo_session_manager.dart';

/// The Hikvision terminal screens (lib/common/hik) with Odoo: every call goes straight to the method of the same
/// name in the Hikvision module (biometric.device.details, hr.employee, ...), with the signed-in user's own rights.
///
/// A portal manager (no Odoo rights) goes through the module's portal route instead, when their kormiDotHRM access grant
/// has "Hikvision Terminals Admin" on.
///
/// Shown only when the server has the LATEST module (the punch log model `hikvision.punch.log`, module 2.2.0 and
/// later, or the ZKTeco + Hikvision bundle) and the user is an Attendance Administrator or in Settings.
/// The server checks the right again on every call.
class HikOdoo {
  HikOdoo._();

  static const _groups = [
    'base.group_system',
    'dotbd_hr_hikvision_attendance_suite.group_attendance_admin',
    'dotbd_hr_zkteco_hikvision.group_attendance_admin',
  ];

  static final backend = HikBackend(
    system: 'Odoo',
    call: _call,
    access: _access,
    identity: () async {
      final session = await OdooSessionManager.getCurrentSession();
      return '${session?.serverUrl}|${session?.database}|${session?.userId}';
    },
    userId: () async => (await OdooSessionManager.getCurrentSession())?.userId,
    errorText: (error) => error is HikException
        ? error.message
        : (odooUserMessage(error) ?? 'Could not reach the server. Check the connection and try again.'),
  );

  /// Makes Odoo the source of the Hikvision screens (before opening one directly).
  static void use() => HikService.backend = backend;

  static Future<dynamic> _call(
    String model,
    String method,
    List<dynamic> ids,
    List<dynamic> args,
    Map<String, dynamic> kwargs,
  ) async {
    final v = KormiAccess.usesPortalPlane
        ? await _portal(model, method, ids, args, kwargs)
        : await OdooSessionManager.callKwWithCompany({
            'model': model,
            'method': method,
            'args': [if (ids.isNotEmpty) ids, ...args],
            'kwargs': kwargs,
          }, timeout: const Duration(minutes: 3));
    // Odoo sends date-times in UTC: show them in the phone's time.
    if (v is List && (method == 'hik_health' || method == 'hik_commands')) {
      for (final r in v.whereType<Map>()) {
        for (final k in const ['last_seen', 'when']) {
          if (r[k] is String) r[k] = _local(r[k] as String);
        }
      }
    }
    return v;
  }

  /// The Hikvision module is installed but older than these screens need: admins see what to update (from the
  /// Odoo Apps Store); everyone else sees nothing. Without the module at all, nothing is shown.
  static Future<HikAccess?> _olderModule() async {
    try {
      var admin = false;
      for (final g in _groups) {
        if (await OdooSessionManager.hasGroup(g)) {
          admin = true;
          break;
        }
      }
      if (!admin) return null;
      final rows = await OdooSessionManager.callKwWithCompany({
        'model': 'ir.module.module',
        'method': 'search_read',
        'args': [
          [
            [
              'name',
              'in',
              ['dotbd_hr_hikvision_attendance_suite', 'dotbd_hr_zkteco_hikvision'],
            ],
            ['state', '=', 'installed'],
          ],
        ],
        'kwargs': {
          'fields': ['name', 'shortdesc', 'latest_version'],
        },
      });
      if (rows is! List || rows.isEmpty) return null;
      final m = rows.whereType<Map>().first;
      return HikAccess(
        updateText:
            'Your "${m['shortdesc'] ?? m['name']}" module (${m['latest_version'] ?? 'older version'}) is older than '
            'the terminal screens need. Update it from the Odoo Apps Store (Hikvision 18.0.2.2.0 / 19.0.2.2.0 / 20.0.2.5.0 '
            'or later, or the ZKTeco + Hikvision bundle).',
        updateFeatures: hikNewFeatures,
      );
    } catch (_) {
      return null;
    }
  }

  /// A portal manager whose access grant has "Hikvision Terminals Admin": the same calls through the module's
  /// portal route (/kormi/api/v1/portal/hik), which checks the grant, its company and its data scope.
  static Future<dynamic> _portal(
    String model,
    String method,
    List<dynamic> ids,
    List<dynamic> args,
    Map<String, dynamic> kwargs,
  ) async {
    final r = await KormiApi.call('/portal/hik', {
      'model': model,
      'method': method,
      'ids': ids,
      'args': args,
      'kwargs': kwargs,
    });
    if (!r.ok) throw HikException(r.message ?? 'Not allowed for your account.');
    return r.data['result'];
  }

  static String _local(String utc) {
    final t = DateTime.tryParse(utc.contains('T') ? '${utc}Z' : '${utc.replaceFirst(' ', 'T')}Z');
    return t == null ? utc : t.toLocal().toString().substring(0, 16);
  }

  static Future<HikAccess?> _access() async {
    if (KormiAccess.usesPortalPlane) {
      // Portal: the grant switch decides; the route refuses when it is off or the module is older.
      try {
        await _portal('hikvision.punch.log', 'fields_get', const [], const [], const {
          'attributes': ['type'],
        });
      } catch (_) {
        return null;
      }
      return const HikAccess(
        odooOnly: true,
        features: {
          'odoo_extras',
          'device_fields',
          'door_open',
          'holidays',
          'align',
          'employees',
          'departure',
          'calendars',
          'people_schedules',
          'isup_page',
          'commands',
        }, // no 'notify': terminal alerts go to internal users
      );
    }
    // The latest module has the punch log model; older ones do not, and then nothing shows.
    try {
      final meta = await OdooSessionManager.callKwWithCompany({
        'model': 'hikvision.punch.log',
        'method': 'fields_get',
        'args': [],
        'kwargs': {
          'attributes': ['type'],
        },
      });
      if (meta is! Map || meta.isEmpty) return await _olderModule();
    } catch (_) {
      return await _olderModule();
    }
    var admin = false;
    for (final g in _groups) {
      if (await OdooSessionManager.hasGroup(g)) {
        admin = true;
        break;
      }
    }
    if (!admin) return null;
    return const HikAccess(
      odooOnly: true,
      features: {
        'odoo_extras',
        'device_fields',
        'door_open',
        'holidays',
        'align',
        'employees',
        'departure',
        'calendars',
        'people_schedules',
        'notify',
        'isup_page',
        'commands',
      },
    );
  }
}
