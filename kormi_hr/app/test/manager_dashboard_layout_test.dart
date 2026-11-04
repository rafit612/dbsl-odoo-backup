import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kormi_hr/core/design/kormi_navigation.dart';
import 'package:kormi_hr/core/design/kormi_ui.dart';
import 'package:kormi_hr/features/manager/manager_dashboard/page/manager_dashboard_page.dart';
import 'package:kormi_hr/features/manager/manager_dashboard/provider/manager_dashboard_provider.dart';
import 'package:provider/provider.dart';

/// Reproduces the shell exactly: the page sits inside Center + ConstrainedBox
/// with a bottom bar, which is where the redesigned Overview came up blank on
/// the emulator while More (a plain ListView) rendered fine.
void main() {
  testWidgets('Overview paints inside the shell layout', (tester) async {
    tester.view.physicalSize = const Size(1080, 1920);
    tester.view.devicePixelRatio = 3;
    addTearDown(tester.view.reset);

    await tester.pumpWidget(
      ChangeNotifierProvider<ManagerDashboardProvider>(
        // The state the device ends in (per the debug prints): loaded, not
        // initial. Setting dataLoading also stops initState refetching.
        create: (_) => ManagerDashboardProvider()
          ..isManagerDashboardLoading = false
          ..isManagerDashboardDataLoading = true,
        child: MaterialApp(
          home: Scaffold(
            appBar: AppBar(title: const Text('Overview')),
            body: Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 1200),
                child: const ManagerDashboardPage(isTest: true),
              ),
            ),
            bottomNavigationBar: KormiNavigation(
              index: 0,
              onChanged: (_) {},
              labels: const ['Overview', 'More'],
              icons: const [Icons.grid_view_rounded, Icons.more_horiz_rounded],
            ),
          ),
        ),
      ),
    );
    await tester.pump();
    expect(tester.takeException(), isNull);

    final hero = find.byType(KormiHeroPanel);
    expect(hero, findsOneWidget, reason: 'hero should be on screen');
    expect(tester.getSize(hero).height, greaterThan(100));
  });

  testWidgets('a failed load says so and offers Retry, never spins forever', (
    tester,
  ) async {
    await tester.pumpWidget(
      ChangeNotifierProvider<ManagerDashboardProvider>(
        create: (_) => ManagerDashboardProvider()
          ..isManagerDashboardLoading = false
          ..isManagerDashboardDataLoading = true
          ..loadError = 'Cannot reach your Odoo server.',
        child: const MaterialApp(
          home: Scaffold(body: ManagerDashboardPage(isTest: true)),
        ),
      ),
    );
    await tester.pump();
    expect(find.text('Cannot load your dashboard'), findsOneWidget);
    expect(find.text('Cannot reach your Odoo server.'), findsOneWidget);
    expect(find.text('Try again'), findsOneWidget);
    expect(find.byType(CircularProgressIndicator), findsNothing);
  });
}
