import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kormi_hr/core/design/kormi_communication.dart';
import 'package:kormi_hr/core/theme/app_theme.dart';
import 'package:kormi_hr/features/call/call_page.dart';
import 'package:kormi_hr/features/call/call_manager.dart';
import 'package:kormi_hr/features/chat/data/chat_models.dart';
import 'package:kormi_hr/features/chat/widgets/message_bubble.dart';

void main() {
  // The call screen asks the picture-in-picture plugin whether PiP is
  // available; tests have no native side.
  setUp(() {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(const MethodChannel('floating'), (call) async => false);
  });

  for (final size in [const Size(320, 568), const Size(844, 390)]) {
    testWidgets('call controls fit viewport $size', (tester) async {
      tester.view.physicalSize = size;
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final call = CallManager.instance;
      call.name = 'Ayesha Rahman';
      call.phase = CallPhase.outgoing;
      await tester.pumpWidget(
        MaterialApp(theme: AppTheme.lightTheme, home: const CallPage()),
      );
      await tester.pump(const Duration(milliseconds: 300));
      expect(tester.takeException(), isNull);
      expect(find.text('End call'), findsOneWidget);
      await expectLater(find.byType(CallPage), matchesGoldenFile('goldens/call_${size.width.toInt()}.png'));
      await tester.pumpWidget(const SizedBox.shrink());
      call.phase = CallPhase.idle;
    });
  }

  for (final dark in [false, true]) {
    testWidgets('collaboration layout at 320px with large text, dark=$dark', (
      tester,
    ) async {
      tester.view.physicalSize = const Size(320, 800);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      var taps = 0;
      await tester.pumpWidget(
        MaterialApp(
          theme: dark ? AppTheme.darkTheme : AppTheme.lightTheme,
          home: MediaQuery(
            data: const MediaQueryData(
              size: Size(320, 800),
              textScaler: TextScaler.linear(1.5),
              disableAnimations: true,
            ),
            child: Scaffold(
              body: ListView(
                padding: const EdgeInsets.all(12),
                children: [
                  const KormiSectionIntro(
                    title: 'Make room for teamwork',
                    subtitle:
                        'Meet now, plan ahead, and keep everyone connected.',
                  ),
                  MessageBubble(
                    message: ChatMessage.fromJson({
                      'id': 1,
                      'text':
                          'A long team update that wraps safely on a small phone.',
                      'author_name': 'Ayesha Rahman',
                      'date': '2026-09-25T09:00:00Z',
                    }),
                    showAuthor: true,
                    allowDownload: false,
                  ),
                  Container(
                    color: const Color(0xFF101B2C),
                    padding: const EdgeInsets.all(8),
                    child: Wrap(
                      spacing: 4,
                      children: [
                        for (final label in [
                          'Audio',
                          'Camera off',
                          'Unmute',
                          'More',
                          'End call',
                        ])
                          KormiCallAction(
                            icon: Icons.call,
                            label: label,
                            active: label == 'Unmute',
                            onTap: () => taps++,
                          ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      await tester.scrollUntilVisible(find.text('Unmute'), 200);
      await tester.tap(find.text('Unmute'));
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      expect(taps, 1);
      expect(find.bySemanticsLabel('Unmute'), findsWidgets);
    });
  }
}
