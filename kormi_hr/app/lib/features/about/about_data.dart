import '../../core/api/kormi_api.dart';

class KormiModuleInfo {
  const KormiModuleInfo(this.id, this.name, this.description, this.benefits);
  final String id, name, description;

  /// What kormiDotHRM adds on top when this module is installed on the server.
  final List<String> benefits;
  String get url => 'https://apps.odoo.com/apps/modules/19.0/$id';
}

const kormiModules = [
  KormiModuleInfo(
    'dotbd_hr_zk_attendance_suite',
    'ZKTeco Attendance Suite',
    'ZKTeco device attendance, attendance reporting and HR tools in Odoo.',
    [
      "Attendance dashboard: today's KPIs, charts and a month grid with weekends, holidays, leave and late marks",
      'Review flagged punches: approve or correct them from the phone',
      'Excel attendance reports downloaded straight to the phone',
      'ZKTeco device manager: status, download punches, sync time and users, restart',
    ],
  ),
  KormiModuleInfo(
    'dotbd_hr_hikvision_attendance_suite',
    'Hikvision Attendance Suite',
    'Hikvision device attendance, attendance reporting and HR tools in Odoo.',
    [
      "Attendance dashboard: today's KPIs, charts and a month grid with weekends, holidays, leave and late marks",
      'Review flagged punches: approve or correct them from the phone',
      'Excel attendance reports downloaded straight to the phone',
      'Hikvision device manager: status, download events, sync time and users',
    ],
  ),
  KormiModuleInfo(
    'dotbd_hr_zkteco_hikvision',
    'ZKTeco + Hikvision Attendance Suite',
    'Both device families together, with unified attendance management in Odoo.',
    [
      "Attendance dashboard: today's KPIs, charts and a month grid with weekends, holidays, leave and late marks",
      'Review flagged punches: approve or correct them from the phone',
      'Excel attendance reports downloaded straight to the phone',
      'One device manager for ZKTeco and Hikvision devices side by side',
    ],
  ),
];

const kormiLinks = <String, String>{
  'Website': 'https://www.dotbdsolutions.com',
  'Email': 'mailto:info@dotbdsolutions.com',
  'LinkedIn': 'https://www.linkedin.com/company/dot-bd-solutions/',
  'YouTube': 'https://www.youtube.com/@DotBdSolutionsLimited',
  'Facebook': 'https://www.facebook.com/dotbdsolutions',
  'Author website': 'http://rafiurrahmanrafit.com/',
  'All Odoo modules':
      'https://apps.odoo.com/apps/modules/browse?author=Dot%20BD%20Solutions%20Limited',
};

/// null means unknown, never "not installed". The suite discriminator alone
/// cannot distinguish a combined module from two standalone installed modules.
class AboutSnapshot {
  const AboutSnapshot({
    this.modules = const {},
    this.company = const {},
    this.notice,
  });
  final Map<String, bool> modules;
  final Map<String, String> company;
  final String? notice;

  static const combinedSuite = 'dotbd_hr_zkteco_hikvision';

  /// The combined ZKTeco + Hikvision suite contains both standalone suites
  /// (they refuse to install next to it), so with it installed they are
  /// included, not missing.
  bool includedViaCombined(String id) =>
      id != combinedSuite &&
      modules[id] != true &&
      modules[combinedSuite] == true;

  /// True when this module's features are available in the app.
  bool unlocked(String id) => modules[id] == true || includedViaCombined(id);

  factory AboutSnapshot.fromCapabilities(KormiResult result) {
    if (!result.ok) {
      return AboutSnapshot(
        notice: result.error == 'endpoint_missing'
            ? 'Connect an updated kormiDotHRM backend to check installed modules.'
            : 'Module availability could not be checked. You can still explore the links below.',
      );
    }
    final installed = result.data['installed_modules'];
    final company = result.data['company'];
    return AboutSnapshot(
      modules: installed is Map
          ? {
              for (final module in kormiModules)
                if (installed[module.id] is bool)
                  module.id: installed[module.id] as bool,
            }
          : const {},
      company: company is Map
          ? {
              for (final key in [
                'name',
                'address',
                'email',
                'phone',
                'website',
              ])
                if (company[key] is String &&
                    (company[key] as String).trim().isNotEmpty)
                  key: (company[key] as String).trim(),
            }
          : const {},
      notice: installed is Map
          ? null
          : 'Update the kormiDotHRM backend to check individual module installations.',
    );
  }

  static Future<AboutSnapshot> load() async =>
      AboutSnapshot.fromCapabilities(await KormiApi.capabilities());
}
