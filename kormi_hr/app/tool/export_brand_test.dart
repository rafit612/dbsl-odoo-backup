// Run: flutter test tool/export_brand_test.dart
// Exports launcher artwork from the same vector painter used in the app.
import 'dart:io';
import 'dart:ui' as ui;
import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kormi_hr/core/design/kormi_brand.dart';
import 'package:kormi_hr/core/theme/app_theme.dart';

void main() {
  testWidgets('export kormiDotHRM icon and wordmark', (tester) async {
    final font = FontLoader('Inter')..addFont(rootBundle.load('assets/fonts/Inter.ttf'));
    await font.load();
    tester.view.physicalSize = const Size(1200, 1200);
    tester.view.devicePixelRatio = 1;
    for (final lockup in [false, true]) {
      final key = GlobalKey();
      await tester.pumpWidget(
        MaterialApp(
          theme: AppTheme.lightTheme,
          home: Scaffold(
            body: Center(
              child: RepaintBoundary(
                key: key,
                child: ColoredBox(
                  color: lockup ? Colors.white : const Color(0xFF182321),
                  child: Padding(
                    padding: const EdgeInsets.all(32),
                    child: lockup
                        ? const KormiWordmark(size: 100)
                        : const KormiMark(size: 960),
                  ),
                ),
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      final boundary =
          key.currentContext!.findRenderObject() as RenderRepaintBoundary;
      await tester.runAsync(() async {
        final picture = await boundary.toImage();
        final bytes = await picture.toByteData(format: ui.ImageByteFormat.png);
        await File(
          'assets/images/app-logo/${lockup ? 'kormidothrm-wordmark' : 'kormidothrm-icon'}.png',
        ).writeAsBytes(bytes!.buffer.asUint8List());
        picture.dispose();
      });
    }
    tester.view.resetPhysicalSize();
    tester.view.resetDevicePixelRatio();
  });
}
