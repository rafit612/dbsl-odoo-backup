import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kormi_hr/core/notifications/kormi_notification_center.dart';

void main() {
  Widget host() => const MaterialApp(
    home: Scaffold(body: Center(child: KormiNotificationBell())),
  );

  tearDown(() => KormiNotificationCenter.unread.value = 0);

  testWidgets('no badge when nothing is unread', (tester) async {
    KormiNotificationCenter.unread.value = 0;
    await tester.pumpWidget(host());
    expect(find.byTooltip('Notifications'), findsOneWidget);
    expect(find.text('0'), findsNothing);
  });

  testWidgets('the badge follows the unread count', (tester) async {
    KormiNotificationCenter.unread.value = 3;
    await tester.pumpWidget(host());
    expect(find.text('3'), findsOneWidget);

    KormiNotificationCenter.unread.value = 5;
    await tester.pump();
    expect(find.text('5'), findsOneWidget);
    expect(find.byTooltip('5 unread notifications'), findsOneWidget);
  });

  testWidgets('a large count is capped so it fits', (tester) async {
    KormiNotificationCenter.unread.value = 250;
    await tester.pumpWidget(host());
    expect(find.text('99+'), findsOneWidget);
  });
}
