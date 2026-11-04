import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kormi_hr/core/design/kormi_navigation.dart';
import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:kormi_hr/core/design/kormi_ui.dart';

/// The redesign's kit, pumped at phone width. These caught nothing clever —
/// they exist because a hero inside a ListView and a stretch Row inside a
/// Column are exactly the shapes that throw "unbounded height" only once a
/// real screen scrolls them.
void main() {
  Widget host(Widget child) => MaterialApp(
    home: Scaffold(
      body: ListView(padding: const EdgeInsets.all(16), children: [child]),
    ),
  );

  testWidgets('hero panel lays out with a stat strip', (tester) async {
    await tester.pumpWidget(
      host(
        const KormiHeroPanel(
          label: 'Team workspace',
          title: 'Good morning, Administrator',
          subtitle: 'See how your team is doing.',
          stats: [
            KormiHeroStat(value: '17', label: 'Present'),
            KormiHeroStat(value: '1', label: 'On leave'),
            KormiHeroStat(value: '9', label: 'To approve'),
          ],
        ),
      ),
    );
    expect(tester.takeException(), isNull);
    expect(find.text('Good morning, Administrator'), findsOneWidget);
    expect(find.text('TEAM WORKSPACE'), findsOneWidget);
    expect(find.text('17'), findsOneWidget);
  });

  testWidgets('stat tile and insight row render their numbers', (tester) async {
    await tester.pumpWidget(
      host(
        const Column(
          children: [
            KormiStatTile(
              icon: Icons.groups_rounded,
              value: '61',
              label: 'Employees',
              caption: 'On the payroll',
            ),
            KormiInsightRow(
              icon: Icons.receipt_long_rounded,
              title: 'Payroll',
              subtitle: 'Payslips live in your Odoo',
              trailing: KormiOdooTag(),
            ),
          ],
        ),
      ),
    );
    expect(tester.takeException(), isNull);
    expect(find.text('61'), findsOneWidget);
    expect(find.text('Odoo'), findsOneWidget);
  });

  testWidgets('meter clamps a value past its total', (tester) async {
    await tester.pumpWidget(
      host(
        const KormiMeter(
          label: 'Attendance today',
          value: 7 / 5,
          valueLabel: '7 of 5 in',
        ),
      ),
    );
    expect(tester.takeException(), isNull);
    final bar = tester.widget<LinearProgressIndicator>(
      find.byType(LinearProgressIndicator),
    );
    expect(bar.value, 1.0); // clamped: the bar never paints past the card
    expect(find.text('7 of 5 in'), findsOneWidget);
  });

  testWidgets('navigation marks only the current tab', (tester) async {
    var tapped = -1;
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          bottomNavigationBar: KormiNavigation(
            index: 0,
            onChanged: (i) => tapped = i,
            labels: const ['Overview', 'Attendance', 'More'],
            icons: const [
              Icons.grid_view_rounded,
              Icons.schedule_rounded,
              Icons.more_horiz_rounded,
            ],
          ),
        ),
      ),
    );
    expect(tester.takeException(), isNull);
    final selected = tester.widget<Icon>(find.byIcon(Icons.grid_view_rounded));
    final other = tester.widget<Icon>(find.byIcon(Icons.schedule_rounded));
    expect(selected.color, KormiColors.brand);
    expect(other.color, isNot(KormiColors.brand));

    await tester.tap(find.text('Attendance'));
    expect(tapped, 1);
  });

  testWidgets('tile grid lays out inside a scrolling list', (tester) async {
    // The regression: a stretch Row in a ListView blanked the whole page.
    await tester.pumpWidget(
      host(
        const KormiTileGrid(
          children: [
            KormiStatTile(icon: Icons.groups_rounded, value: '61', label: 'A'),
            KormiStatTile(
              icon: Icons.how_to_reg_rounded,
              value: '17',
              label: 'B',
              caption: 'A longer caption than its neighbour',
            ),
            KormiStatTile(
              icon: Icons.beach_access_rounded,
              value: '1',
              label: 'C',
            ),
          ],
        ),
      ),
    );
    expect(tester.takeException(), isNull);
    expect(find.text('61'), findsOneWidget);
    // Tiles in one row share a height, even when one has an extra line.
    final a = tester.getSize(
      find.ancestor(of: find.text('61'), matching: find.byType(KormiStatTile)),
    );
    final b = tester.getSize(
      find.ancestor(of: find.text('17'), matching: find.byType(KormiStatTile)),
    );
    expect(a.height, b.height);
  });

  testWidgets('otp field shows typed digits in boxes and validates', (
    tester,
  ) async {
    final controller = TextEditingController();
    final formKey = GlobalKey<FormState>();
    var last = '';
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: Form(
            key: formKey,
            child: KormiOtpField(
              controller: controller,
              onChanged: (v) => last = v,
              validator: (v) =>
                  (v ?? '').length == 6 ? null : 'Enter all six digits.',
            ),
          ),
        ),
      ),
    );
    await tester.enterText(find.byType(TextField), '12a34');
    await tester.pump();
    // Digits only: the letter is filtered out, like the old field.
    expect(last, '1234');
    expect(find.text('3'), findsOneWidget);
    expect(formKey.currentState!.validate(), isFalse);
    await tester.pump();
    expect(find.text('Enter all six digits.'), findsOneWidget);

    await tester.enterText(find.byType(TextField), '123456789');
    await tester.pump();
    expect(controller.text, '123456', reason: 'capped at six');
    expect(formKey.currentState!.validate(), isTrue);
  });
}
