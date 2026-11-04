import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kormi_hr/core/api/kormi_api.dart';
import 'package:kormi_hr/core/theme/app_theme.dart';
import 'package:kormi_hr/features/about/about_data.dart';
import 'package:kormi_hr/features/about/about_page.dart';

void main() {
  test('an unavailable backend never claims a module is not installed', () {
    final failed = AboutSnapshot.fromCapabilities(
      KormiResult.failure('network_error', 'offline'),
    );
    expect(failed.modules, isEmpty);
    expect(failed.notice, isNotNull);
    final old = AboutSnapshot.fromCapabilities(
      KormiResult.success({'suite': 'combined'}),
    );
    expect(old.modules, isEmpty);
    expect(old.notice, contains('Update'));
  });

  test(
    'exact module flags and only public nonempty company fields are retained',
    () {
      final result = AboutSnapshot.fromCapabilities(
        KormiResult.success({
          'installed_modules': {
            kormiModules[0].id: true,
            kormiModules[1].id: false,
            kormiModules[2].id: 'true',
            'other_module': true,
          },
          'company': {
            'name': 'Example Company',
            'phone': false,
            'email': ' hr@example.test ',
            'bank_account': 'private',
          },
        }),
      );
      expect(result.modules, {
        kormiModules[0].id: true,
        kormiModules[1].id: false,
      });
      expect(result.company, {
        'name': 'Example Company',
        'email': 'hr@example.test',
      });
    },
  );

  const snapshot = AboutSnapshot(
    modules: {
      'dotbd_hr_zk_attendance_suite': false,
      'dotbd_hr_hikvision_attendance_suite': false,
      'dotbd_hr_zkteco_hikvision': true,
    },
    company: {
      'name': 'Example workplace',
      'address': 'Dhaka, Bangladesh',
      'email': 'hr@example.test',
    },
  );

  for (final dark in [false, true]) {
    for (final width in [320.0, 800.0]) {
      testWidgets('About scrolls with large text at $width / dark=$dark', (
        tester,
      ) async {
        tester.view.devicePixelRatio = 1;
        tester.view.physicalSize = Size(width, 720);
        addTearDown(tester.view.resetPhysicalSize);
        addTearDown(tester.view.resetDevicePixelRatio);
        await tester.pumpWidget(
          MaterialApp(
            theme: dark ? AppTheme.darkTheme : AppTheme.lightTheme,
            builder: (context, child) => MediaQuery(
              data: MediaQuery.of(
                context,
              ).copyWith(textScaler: TextScaler.linear(1.6)),
              child: child!,
            ),
            home: Scaffold(
              body: AboutContent(snapshot: snapshot, onOpen: (_) {}),
            ),
          ),
        );
        expect(tester.takeException(), isNull);
        await tester.ensureVisible(
          find.text(
            'Copyright © 2025 Dot BD Solutions Limited. All rights reserved.',
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(find.text('Licensed under LGPL-3'), findsOneWidget);
      });
    }
  }

  testWidgets('all supplied contact and store links open their exact target', (
    tester,
  ) async {
    final opened = <String>[];
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.lightTheme,
        home: Scaffold(
          body: AboutContent(snapshot: snapshot, onOpen: opened.add),
        ),
      ),
    );
    final buttons = find.text('View on Odoo Apps');
    for (var i = 0; i < kormiModules.length; i++) {
      await tester.ensureVisible(buttons.at(i));
      await tester.pumpAndSettle();
      await tester.tap(buttons.at(i));
      expect(opened.last, kormiModules[i].url);
    }
    for (final entry in {
      'Explore all our Odoo modules': kormiLinks['All Odoo modules'],
      'www.dotbdsolutions.com': kormiLinks['Website'],
      'info@dotbdsolutions.com': kormiLinks['Email'],
      'Rafiur Rahman Rafit': kormiLinks['Author website'],
      'LinkedIn': kormiLinks['LinkedIn'],
      'YouTube': kormiLinks['YouTube'],
      'Facebook': kormiLinks['Facebook'],
    }.entries) {
      await tester.ensureVisible(find.text(entry.key));
      await tester.pumpAndSettle();
      await tester.tap(find.text(entry.key));
      expect(opened.last, entry.value);
    }
    expect(tester.takeException(), isNull);
  });
}
