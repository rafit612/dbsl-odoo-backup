import '../../core/api/kormi_api.dart';

class KormiModuleInfo {
  const KormiModuleInfo(this.id, this.name, this.description, this.benefits);
  final String id, name, description;

  /// What kormiDotHRM adds on top when this module is installed on the server.
  final List<String> benefits;
  /// Its page on the Odoo Apps Store, for the connected server's Odoo version (18, 19 or 20; 19 when unknown).
  String get url => 'https://apps.odoo.com/apps/modules/${kormiStoreSeries()}/$id';
}

/// The connected server's major Odoo version, set by the About page (0 = unknown).
int kormiServerMajor = 0;

String kormiStoreSeries() => const {18, 19, 20}.contains(kormiServerMajor) ? '$kormiServerMajor.0' : '19.0';

const kormiModules = [
  KormiModuleInfo(
    'dotbd_kormi_hr',
    'kormiDotHRM Mobile Backend',
    'The server side of this app: sign-in, check-in with location, time off, approvals and portal users.',
    [
      'Mobile check-in and check-out with location, sites and offline punches',
      'Time off and approvals for managers, also for portal users without a paid seat',
      'Access grants: portal managers with their own scope and permissions',
      'Push notifications, the HR workspace and the audit log',
    ],
  ),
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
      'Hikvision terminals on the phone: connect over ISUP, people, fingers on a drawing of two hands, cards, faces',
      'Schedules, departments, the door, network and Wi-Fi, security in plain words, punch log, terminal alerts',
      'Portal managers as terminal admins (access grant switch)',
    ],
  ),
  KormiModuleInfo(
    'dotbd_kormi_chat',
    'Kormi Chat',
    'Team chat, voice and video calls, meetings and recordings, on Odoo Discuss.',
    [
      'Chats and groups with photos, files, voice notes and @mentions',
      'Voice and video calls, group calls and screen sharing — phone to phone or with Odoo web',
      'Meetings now or scheduled, with a join link and reminders',
      'Call history, missed-call and busy handling, calls on the lock screen',
    ],
  ),
  KormiModuleInfo(
    'dotbd_kormi_ai',
    'Kormi AI',
    'An HR assistant in the app that answers from your own Odoo data.',
    [
      'Ask about attendance, time off and your team in plain language',
      'Answers only from what your Odoo rights let you see',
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
      'Hikvision terminals on the phone: connect over ISUP, people, fingers on a drawing of two hands, cards, faces',
      'Portal managers as terminal admins (access grant switch)',
    ],
  ),
];

/// Who to ask for a module that is not installed yet.
const kormiSalesWhatsApp = '+880 1810-025181';
const kormiSalesEmail = 'rafit@dotbdsolutions.com';

String kormiWhatsAppLink(String about) =>
    'https://wa.me/8801810025181?text=${Uri.encodeComponent('Hello, I would like $about for Kormi HR.')}';
String kormiEmailLink(String about) =>
    'mailto:$kormiSalesEmail?subject=${Uri.encodeComponent('Kormi HR: $about')}';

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
    this.odooVersion,
    this.edition,
    this.odooFeatures = const {},
    this.present = const {},
  });
  final Map<String, bool> modules;
  final Map<String, String> company;
  final String? notice;

  /// Which Odoo this is (18, 19, 20…) and 'community' or 'enterprise';
  /// null when the backend is too old to say.
  final int? odooVersion;
  final String? edition;

  /// Newer Odoo features this server really has (Odoo 20: check-in photo,
  /// polls, favorite channels, calendar-day time off).
  final Map<String, bool> odooFeatures;

  /// Other things the server reported: payroll, timesheets, recruitment.
  final Map<String, bool> present;

  bool get known => odooVersion != null;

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
    final platform = result.data['platform'];
    final newer = result.data['odoo_features'];
    final features = result.data['features'];
    final models = result.data['models'];
    return AboutSnapshot(
      odooVersion: platform is Map && platform['version'] is num
          ? (platform['version'] as num).toInt()
          : null,
      edition: platform is Map ? platform['edition'] as String? : null,
      odooFeatures: newer is Map
          ? {for (final e in newer.entries) '${e.key}': e.value == true}
          : const {},
      present: {
        if (features is Map) ...{
          'payroll':
              features['payroll'] != null &&
              features['payroll'] != false &&
              features['payroll'] != 'none',
          'timesheets': features['timesheets'] == true,
          'leave_balance': features['leave_balance'] == true,
        },
        if (models is Map) ...{
          'recruitment': models['recruitment'] == true,
          'expenses': models['expenses'] == true,
          'approvals': models['approvals'] == true,
          'leave': models['leave'] == true,
        },
      },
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

// ── Everything the app can do, and what each thing needs ──────────────────

/// What a feature needs beyond Kormi HR itself.
enum KormiNeed {
  /// A Dot BD attendance suite (ZKTeco, Hikvision or both).
  suite,
  chat,
  ai,

  /// A newer Odoo feature, reported by the server under [KormiFeature.odooFeature].
  odoo20,
  payroll,
  timesheets,
  recruitment,
  expenses,

  /// Odoo Approvals — an Enterprise-only app.
  approvals,
}

class KormiFeature {
  const KormiFeature(
    this.area,
    this.title, {
    this.needs = const {},
    this.odooFeature,
    this.settingHint,
  });
  final String area, title;
  final Set<KormiNeed> needs;
  final String? odooFeature;

  /// Where to switch it on, when Odoo has it but it is off.
  final String? settingHint;
}

/// Why a feature is or is not there. [module] is set when one of our own
/// modules would unlock it (then the screen offers WhatsApp / e-mail).
class FeatureStatus {
  const FeatureStatus.on() : available = true, reason = null, module = null;
  const FeatureStatus.off(this.reason, {this.module}) : available = false;
  final bool available;
  final String? reason;
  final KormiModuleInfo? module;
}

const kormiFeatures = <KormiFeature>[
  KormiFeature('Attendance', 'Check in and out with GPS, IP and geofence'),
  KormiFeature('Attendance', 'Offline check-in, sent when back online'),
  KormiFeature('Attendance', 'Working today board, attendance map and reports'),
  KormiFeature(
    'Attendance',
    'Photo at check-in',
    needs: {KormiNeed.odoo20},
    odooFeature: 'checkin_photo',
    settingHint:
        'Switch on in Odoo: Attendances ‣ Settings ‣ Take Pictures on Check-In',
  ),
  KormiFeature(
    'Attendance',
    'Attendance dashboard with monthly grid',
    needs: {KormiNeed.suite},
  ),
  KormiFeature(
    'Attendance',
    'Review flagged punches',
    needs: {KormiNeed.suite},
  ),
  KormiFeature(
    'Attendance',
    'Excel attendance reports',
    needs: {KormiNeed.suite},
  ),
  KormiFeature(
    'Attendance',
    'ZKTeco / Hikvision device manager',
    needs: {KormiNeed.suite},
  ),
  KormiFeature(
    'Time off',
    'Request, approve and refuse time off, also offline',
  ),
  KormiFeature('Time off', 'Balance cards per leave type, team balances'),
  KormiFeature(
    'Time off',
    'Calendar-day or working-day counting per type',
    needs: {KormiNeed.odoo20},
    odooFeature: 'leave_count_days_as',
  ),
  KormiFeature('Time off', 'Holiday and mandatory-day reminders'),
  KormiFeature('Team', 'Team members, employee details and approvals'),
  KormiFeature(
    'Chat',
    'Chats, groups, files and voice notes',
    needs: {KormiNeed.chat},
  ),
  KormiFeature(
    'Chat',
    '@mentions, with a notice even in muted chats',
    needs: {KormiNeed.chat},
  ),
  KormiFeature(
    'Chat',
    'Voice and video calls, group calls, screen sharing',
    needs: {KormiNeed.chat},
  ),
  KormiFeature(
    'Chat',
    'Meetings with join links and reminders',
    needs: {KormiNeed.chat},
  ),
  KormiFeature(
    'Chat',
    'Polls in conversations',
    needs: {KormiNeed.chat, KormiNeed.odoo20},
    odooFeature: 'polls',
  ),
  KormiFeature(
    'Chat',
    'Favorite chats, shared with Odoo web',
    needs: {KormiNeed.chat, KormiNeed.odoo20},
    odooFeature: 'favorite_channels',
  ),
  KormiFeature(
    'AI',
    'HR assistant that answers from your Odoo',
    needs: {KormiNeed.ai},
  ),
  KormiFeature(
    'Payroll',
    'Payslips, batches and salary details',
    needs: {KormiNeed.payroll},
  ),
  KormiFeature(
    'Timesheets',
    'Log and review timesheets',
    needs: {KormiNeed.timesheets},
  ),
  KormiFeature(
    'Recruitment',
    'Jobs, applications, stages and CVs',
    needs: {KormiNeed.recruitment},
  ),
  KormiFeature(
    'Expenses',
    'Receipts from the camera, submit, approve or refuse, reimbursement '
        'status; Odoo 20 job-position limits',
    needs: {KormiNeed.expenses},
  ),
  KormiFeature(
    'Expenses',
    'Expense and approval numbers on the dashboard, each opening its list',
    needs: {KormiNeed.expenses},
  ),
  KormiFeature(
    'Approvals',
    'Odoo Approvals requests (trips, purchases, payments…), reviewing them',
    needs: {KormiNeed.approvals},
  ),
];

KormiModuleInfo _module(String id) =>
    kormiModules.firstWhere((m) => m.id == id);

extension AboutFeatureStatus on AboutSnapshot {
  bool get anySuite => kormiModules
      .where((m) => m.id.startsWith('dotbd_hr_'))
      .any((m) => unlocked(m.id));

  /// Available, or the one thing that stands in the way (our modules first:
  /// that is what can be done about it).
  FeatureStatus status(KormiFeature f) {
    if (!known) return const FeatureStatus.off('Not checked yet');
    if (f.needs.contains(KormiNeed.suite) && !anySuite) {
      return FeatureStatus.off(
        'Needs a Dot BD attendance suite — not installed',
        module: _module('dotbd_hr_zkteco_hikvision'),
      );
    }
    if (f.needs.contains(KormiNeed.chat) &&
        modules['dotbd_kormi_chat'] != true) {
      return FeatureStatus.off(
        'Needs Kormi Chat — not installed',
        module: _module('dotbd_kormi_chat'),
      );
    }
    if (f.needs.contains(KormiNeed.ai) && modules['dotbd_kormi_ai'] != true) {
      return FeatureStatus.off(
        'Needs Kormi AI — not installed',
        module: _module('dotbd_kormi_ai'),
      );
    }
    if (f.needs.contains(KormiNeed.odoo20) && (odooVersion ?? 0) < 20) {
      return FeatureStatus.off(
        'Needs Odoo 20 (this server runs Odoo $odooVersion)',
      );
    }
    if (f.odooFeature != null && odooFeatures[f.odooFeature] != true) {
      return FeatureStatus.off(f.settingHint ?? 'Not available on this Odoo');
    }
    if (f.needs.contains(KormiNeed.payroll) && present['payroll'] != true) {
      return FeatureStatus.off(
        edition == 'enterprise'
            ? 'Needs the Odoo Payroll app or a Dot BD attendance suite'
            : 'Needs Odoo Enterprise Payroll, or a Dot BD attendance suite on Community',
        module: _module('dotbd_hr_zkteco_hikvision'),
      );
    }
    if (f.needs.contains(KormiNeed.timesheets) &&
        present['timesheets'] != true) {
      return const FeatureStatus.off(
        'Needs the Odoo Timesheets app (or switched off in Kormi settings)',
      );
    }
    if (f.needs.contains(KormiNeed.recruitment) &&
        present['recruitment'] != true) {
      return const FeatureStatus.off('Needs the Odoo Recruitment app');
    }
    if (f.needs.contains(KormiNeed.expenses) && present['expenses'] != true) {
      return const FeatureStatus.off('Needs the Odoo Expenses app');
    }
    if (f.needs.contains(KormiNeed.approvals) && present['approvals'] != true) {
      return FeatureStatus.off(
        edition == 'enterprise'
            ? 'Needs the Odoo Approvals app'
            : 'Needs Odoo Enterprise (the Approvals app)',
      );
    }
    return const FeatureStatus.on();
  }
}

/// Whether one of our modules is reported not installed by the server's own
/// module list (true / false), or null when the server cannot say. More
/// reliable than reading an error: a missing route comes back as a website
/// "page not found", which looks like any other failure.
Future<bool?> kormiModuleMissing(String id) async {
  final snapshot = await AboutSnapshot.load();
  final installed = snapshot.modules[id];
  return installed == null ? null : !installed;
}
