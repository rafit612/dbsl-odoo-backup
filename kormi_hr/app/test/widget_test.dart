import 'package:kormi_hr/core/design/kormi_connection_banner.dart';
import 'package:kormi_hr/core/services/connectivity_service.dart';
import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kormi_hr/core/design/kormi_brand.dart';
import 'package:kormi_hr/core/design/kormi_navigation.dart';
import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:kormi_hr/core/design/kormi_widgets.dart';
import 'package:kormi_hr/features/login/pages/login_layout.dart';
import 'package:kormi_hr/shared/widgets/loaders/loading_widget.dart';

/// WCAG relative luminance, so contrast rules are checked rather than assumed.
double _luminance(Color c) {
  // The WCAG exponent is 2.4. An earlier draft squared instead, which
  // under-reported contrast and wrongly failed a compliant green.
  double channel(double v) =>
      v <= 0.03928 ? v / 12.92 : math.pow((v + 0.055) / 1.055, 2.4).toDouble();
  return 0.2126 * channel(c.r) + 0.7152 * channel(c.g) + 0.0722 * channel(c.b);
}

double _contrast(Color a, Color b) {
  final la = _luminance(a), lb = _luminance(b);
  final hi = la > lb ? la : lb, lo = la > lb ? lb : la;
  return (hi + 0.05) / (lo + 0.05);
}

Widget _host(Widget child, {Brightness brightness = Brightness.light}) =>
    MaterialApp(
      theme: ThemeData(brightness: brightness),
      home: Scaffold(body: Center(child: child)),
    );

void main() {
  group('Kormi palette', () {
    test('brand is the red identity and the accent is leaf green', () {
      expect(KormiColors.brand, const Color(0xFFD71920));
      expect(KormiColors.accent, const Color(0xFF78BE20));
    });

    // Text and action colours must stay readable on the surfaces they sit on;
    // bright leaf green is decorative only, which is why `success` is darker.
    for (final entry in {
      'ink on page': (KormiColors.inkStrong, KormiColors.surface),
      'body text on white': (KormiColors.inkBody, KormiColors.surfaceRaised),
      'success on white': (KormiColors.success, KormiColors.surfaceRaised),
      'danger on white': (KormiColors.danger, KormiColors.surfaceRaised),
      'white on brand': (KormiColors.onBrand, KormiColors.brand),
      'dark-mode ink': (KormiColors.inkStrongDark, KormiColors.surfaceDark),
    }.entries) {
      test('${entry.key} meets WCAG AA (4.5:1)', () {
        final (fg, bg) = entry.value;
        expect(_contrast(fg, bg), greaterThanOrEqualTo(4.5));
      });
    }

    test('bright leaf green is NOT used as text on white', () {
      expect(
        _contrast(KormiColors.accent, KormiColors.surfaceRaised),
        lessThan(4.5),
        reason: 'if this ever passes, the decorative/readable split is moot',
      );
    });
  });

  group('Kormi components', () {
    testWidgets('navigation shows every label and reports the tapped index', (
      tester,
    ) async {
      var selected = 0;
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            bottomNavigationBar: StatefulBuilder(
              builder: (context, setState) => KormiNavigation(
                index: selected,
                onChanged: (i) => setState(() => selected = i),
                labels: const ['Home', 'Attendance', 'Leave', 'Me'],
                icons: const [
                  Icons.grid_view_rounded,
                  Icons.schedule_rounded,
                  Icons.event_available_outlined,
                  Icons.person_outline_rounded,
                ],
              ),
            ),
          ),
        ),
      );
      for (final label in ['Home', 'Attendance', 'Leave', 'Me']) {
        expect(find.text(label), findsOneWidget);
      }
      await tester.tap(find.text('Leave'));
      await tester.pumpAndSettle();
      expect(selected, 2);
    });

    testWidgets('status pill carries a text label, not colour alone', (
      tester,
    ) async {
      await tester.pumpWidget(
        _host(
          const KormiStatusPill(label: 'Checked in', tone: KormiTone.success),
        ),
      );
      expect(find.text('Checked in'), findsOneWidget);
    });

    testWidgets('empty state explains and offers a way forward', (
      tester,
    ) async {
      var retried = false;
      await tester.pumpWidget(
        _host(
          KormiEmpty(
            icon: Icons.cloud_off_rounded,
            title: 'Could not load attendance',
            body: 'Check your connection.',
            action: OutlinedButton(
              onPressed: () => retried = true,
              child: const Text('Retry'),
            ),
          ),
        ),
      );
      expect(find.text('Could not load attendance'), findsOneWidget);
      expect(find.text('Check your connection.'), findsOneWidget);
      await tester.tap(find.text('Retry'));
      expect(retried, isTrue);
    });

    for (final brightness in Brightness.values) {
      testWidgets('mark and wordmark render in ${brightness.name} mode', (
        tester,
      ) async {
        await tester.pumpWidget(
          _host(
            Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const KormiMark(size: 64),
                KormiWordmark(onDark: brightness == Brightness.dark),
              ],
            ),
            brightness: brightness,
          ),
        );
        expect(tester.takeException(), isNull);
        expect(find.byType(KormiMark), findsWidgets);
      });
    }
  });

  group('Connection banner', () {
    final online = ConnectivityService.instance.online;
    tearDown(() => online.value = true);

    Widget app(Widget home) => MaterialApp(
      builder: (context, child) => KormiConnectionBanner(child: child!),
      home: home,
    );

    testWidgets('red while offline, green on return, then gone', (
      tester,
    ) async {
      online.value = true;
      await tester.pumpWidget(app(const Scaffold(body: Text('screen'))));
      expect(find.text('No internet connection'), findsNothing);

      online.value = false;
      await tester.pump();
      expect(find.text('No internet connection'), findsOneWidget);
      expect(find.text('screen'), findsOneWidget);

      online.value = true;
      await tester.pump();
      expect(find.text('Back online'), findsOneWidget);

      await tester.pump(const Duration(seconds: 3));
      await tester.pumpAndSettle();
      expect(find.text('Back online'), findsNothing);
      expect(find.text('No internet connection'), findsNothing);
    });

    // Regression: swapping the widget above the Navigator on every flip
    // rebuilt the whole app, which restarted at the splash screen.
    testWidgets('the screen underneath keeps its state across flips', (
      tester,
    ) async {
      online.value = true;
      await tester.pumpWidget(app(const _Counter()));
      await tester.tap(find.text('count 0'));
      await tester.pump();
      expect(find.text('count 1'), findsOneWidget);

      online.value = false;
      await tester.pump();
      online.value = true;
      await tester.pump(const Duration(seconds: 3));
      await tester.pumpAndSettle();
      expect(find.text('count 1'), findsOneWidget);
    });
  });

  group('Sign-in button', () {
    // Seen on device: while signing in, the 28 px "Signing In" row overflowed
    // the 54 px button by 2 px (debug stripe), and the grey disabled fill hid
    // the white label and dots. A theme with generous vertical padding is what
    // squeezed the content, so the test supplies one.
    final roomyTheme = ThemeData(
      elevatedButtonTheme: ElevatedButtonThemeData(
        style: ElevatedButton.styleFrom(
          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 14),
        ),
      ),
    );

    Widget host(bool loading) => MaterialApp(
      theme: roomyTheme,
      home: Scaffold(
        body: Center(
          child: SizedBox(
            width: 360,
            child: LoginButton(
              text: 'Sign In',
              isLoading: loading,
              onPressed: () {},
              loadingWidget: const Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Text('Signing In'),
                  SizedBox(width: 12),
                  LoadingWidget(
                    color: Colors.white,
                    size: 28,
                    variant: LoadingVariant.staggeredDots,
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );

    Color fill(WidgetTester tester) => tester
        .widget<Material>(
          find.descendant(
            of: find.byType(ElevatedButton),
            matching: find.byType(Material),
          ),
        )
        .color!;

    testWidgets('loading state fits and keeps the brand fill', (tester) async {
      await tester.pumpWidget(host(false));
      final enabledFill = fill(tester);

      await tester.pumpWidget(host(true));
      // pump, not pumpAndSettle: the dots animate for as long as it loads.
      await tester.pump(const Duration(milliseconds: 300));

      expect(tester.takeException(), isNull, reason: 'no overflow stripe');
      expect(find.text('Signing In'), findsOneWidget);
      expect(fill(tester), enabledFill, reason: 'busy is not greyed out');
    });
  });
}

/// A screen with state of its own, to prove the banner never rebuilds it.
class _Counter extends StatefulWidget {
  const _Counter();

  @override
  State<_Counter> createState() => _CounterState();
}

class _CounterState extends State<_Counter> {
  int _count = 0;

  @override
  Widget build(BuildContext context) => Scaffold(
    body: TextButton(
      onPressed: () => setState(() => _count++),
      child: Text('count $_count'),
    ),
  );
}
