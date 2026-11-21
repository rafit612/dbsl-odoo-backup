import 'package:intl/date_symbol_data_local.dart';
import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:kormi_hr/core/design/kormi_connection_banner.dart';
import 'package:material_ui/material_ui.dart';
import 'package:kormi_hr/core/providers/language_provider.dart';
import 'package:kormi_hr/core/providers/logout_view_model.dart';
import 'package:kormi_hr/core/services/kormi_push_service.dart';
import 'package:kormi_hr/core/services/session_service.dart';
import 'package:kormi_hr/core/theme/theme_provider.dart';
import 'package:kormi_hr/core/theme/themeData.dart';
import 'package:kormi_hr/features/company/providers/company_provider.dart';
import 'package:kormi_hr/features/employee/attendance/provider/attendance_provider.dart';
import 'package:kormi_hr/features/employee/bottom_navigation_bar/bottom_navigation_bar_provider.dart';
import 'package:kormi_hr/features/employee/dashboard/page/dashboard_page.dart';
import 'package:kormi_hr/features/employee/dashboard/provider/dashboard_provider.dart';
import 'package:kormi_hr/features/login/pages/server_setup_screen.dart';
import 'package:kormi_hr/features/login/providers/login_provider.dart';
import 'package:kormi_hr/features/manager/manager_approvals/providers/manager_approvals_provider.dart';
import 'package:kormi_hr/features/manager/manager_attendance/provider/manager_attendance_provider.dart';
import 'package:kormi_hr/features/manager/manager_bottom_nav_bar/manager_bottom_navbar_provider.dart';
import 'package:kormi_hr/features/manager/manager_dashboard/provider/manager_dashboard_provider.dart';
import 'package:kormi_hr/features/manager/manager_employees/provider/manager_employees_provider.dart';
import 'package:kormi_hr/features/profile/providers/profile_provider.dart';
import 'package:kormi_hr/features/roles_check/role_check_provider.dart';
import 'package:kormi_hr/features/settings/providers/settings_provider.dart';
import 'package:kormi_hr/features/splashVideo/splash_video.dart';
import 'package:kormi_hr/features/user_type_role_check/user_type_role_check_provider.dart';
import 'package:provider/provider.dart';

import 'core/const/keys/global_keys.dart';
import 'core/notifications/kormi_notification_host.dart';
import 'features/employee/leave/provider/leave_page_provider.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  // Date names and formats for every app language. Without this, a
  // DateFormat created with a locale threw and screens showed "N/A" for
  // valid check-in / check-out times.
  await initializeDateFormatting();
  // Push runs on each company's own Firebase project, so there is nothing to
  // start until someone has signed in once and the values were saved. This
  // picks those up on later launches; login calls configureFromServer().
  await KormiPushService.restore();
  runApp(
    MultiProvider(
      providers: [
        ChangeNotifierProvider(create: (_) => ThemeProvider()),
        // Ported from mobo_attendance — the mobo_employee base this app is
        // built on had no i18n/translation capability at all.
        ChangeNotifierProvider(create: (_) => LanguageProvider()),
        ChangeNotifierProvider(create: (_) => LoginProvider()),
        ChangeNotifierProvider(create: (_) => UserTypeRoleCheckProvider()),
        ChangeNotifierProvider(create: (_) => RoleProvider()),
        ChangeNotifierProvider(create: (_) => BottomNavProvider()),
        ChangeNotifierProvider(create: (_) => ManagerBottomNavbarProvider()),

        ChangeNotifierProvider(
          create: (_) {
            final provider = DashboardProvider();
            provider.init();
            return provider;
          },
        ),
        ChangeNotifierProvider(
          create: (_) {
            final provider = ManagerDashboardProvider();
            return provider;
          },
        ),
        ChangeNotifierProvider(create: (_) => AttendanceProvider()),
        ChangeNotifierProvider(create: (_) => LeavePageProvider()),
        ChangeNotifierProvider(create: (_) => ManagerEmployeesProvider()),
        ChangeNotifierProvider(create: (_) => ManagerAttendanceProvider()),
        ChangeNotifierProvider(create: (_) => ManagerApprovalsProvider()),
        ChangeNotifierProvider(create: (_) => SettingsProvider()),
        ChangeNotifierProvider(create: (_) => LogoutViewModel()),
        ChangeNotifierProvider(create: (_) => ProfileProvider()),
        ChangeNotifierProvider<SessionService>.value(
          value: SessionService.instance,
        ),
        ChangeNotifierProvider(
          create: (_) {
            final p = CompanyProvider();

            /// Kick off initial load from server; will show loading in selector
            p.initialize();
            return p;
          },
        ),
      ],
      child: const MyApp(),
    ),
  );
}

class MyApp extends StatefulWidget {
  const MyApp({super.key});

  @override
  State<MyApp> createState() => _MyAppState();
}

class _MyAppState extends State<MyApp> {
  @override
  void initState() {
    super.initState();
  }

  @override
  Widget build(BuildContext context) {
    return Consumer<ThemeProvider>(
      builder: (context, provider, child) {
        return MaterialApp(
          title: 'kormiDotHRM',
          themeMode: provider.themeMode,
          darkTheme: AppTheme.darkTheme,
          theme: AppTheme.lightTheme,
          debugShowCheckedModeBanner: false,
          navigatorKey: navigatorKey,
          scaffoldMessengerKey: scaffoldMessengerKey,
          // One connection strip above every screen (offline / back online).
          // Pop-ups and phone notifications for time off and holidays.
          // The bridge hands our theme and localizations to packages that
          // still build on package:flutter/material.dart (fl_chart,
          // flutter_html, table_calendar...), so they don't fall back to
          // the default Material look.
          builder: (context, child) => _KormiBrightness(
            child: MaterialUiCompatibilityBridge(
              child: KormiNotificationHost(
                child: KormiConnectionBanner(child: child ?? const SizedBox()),
              ),
            ),
          ),
          home: const SplashScreen(),
          routes: {
            '/server_setup': (_) => const ServerSetupScreen(),
            '/home': (_) => const DashboardPage(),
          },
        );
      },
    );
  }
}


/// Keeps [KormiColors.dark] in step with the theme. When light / dark changes, every screen is redrawn once, so
/// text and cards drawn with the shared colours switch with it (not only widgets that read the theme).
class _KormiBrightness extends StatefulWidget {
  const _KormiBrightness({required this.child});
  final Widget child;

  @override
  State<_KormiBrightness> createState() => _KormiBrightnessState();
}

class _KormiBrightnessState extends State<_KormiBrightness> {
  bool? _last;

  @override
  Widget build(BuildContext context) {
    final dark = Theme.of(context).brightness == Brightness.dark;
    KormiColors.dark = dark;
    if (_last != null && _last != dark) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        void rebuild(Element e) {
          e.markNeedsBuild();
          e.visitChildren(rebuild);
        }

        if (mounted) (context as Element).visitChildren(rebuild);
      });
    }
    _last = dark;
    return widget.child;
  }
}
