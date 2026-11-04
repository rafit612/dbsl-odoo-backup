import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kormi_hr/features/leave_balance/leave_balance_strip.dart';
import 'package:kormi_hr/features/payroll/payroll_pages.dart';
import 'package:kormi_hr/features/timesheets/timesheets_page.dart';

void main() {
  group('money', () {
    test('groups thousands and uses the currency symbol', () {
      expect(kormiMoney(133981.81, 'BDT'), '৳133,981.81');
      expect(kormiMoney(0, 'USD'), r'$0.00');
      expect(kormiMoney(-4500, 'BDT'), '−৳4,500.00');
      expect(kormiMoney(1500000), '1,500,000.00');
      expect(kormiMoneyShort(34600, 'BDT'), '৳34,600');
      expect(kormiMoneyShort(1199.6, 'BDT'), '৳1,200');
    });

    test('names the payroll the server picked', () {
      expect(payrollBackendLabel('native'), 'Odoo Payroll');
      expect(payrollBackendLabel('dotbd'), 'Dot BD Payroll');
      expect(payrollBackendLabel(null), 'Payroll');
    });

    test('payslip states map to tones', () {
      expect(payslipState('paid', 'Paid').$1, 'Paid');
      expect(payslipState('draft').$1, 'draft');
    });
  });

  group('time-off amounts', () {
    test('a type counted in hours reads as hours, like Odoo', () {
      expect(leaveAmount(40, 'hour'), '40:00');
      expect(leaveAmount(112, 'hour'), '112:00');
      expect(leaveAmount(7.5, 'hour'), '7:30');
    });

    test('a type counted in days reads as days', () {
      expect(leaveAmount(14, 'day'), '14');
      expect(leaveAmount(2.5, 'day'), '2.5');
      expect(leaveUnitWord('day', 1), 'day');
      expect(leaveUnitWord('day', 3), 'days');
    });
  });

  group('timesheet hours', () {
    test('formats hours and minutes', () {
      expect(kormiHours(8), '8h');
      expect(kormiHours(0.5), '30m');
      expect(kormiHours(1.75), '1h 45m');
      expect(kormiHours(null), '0h');
    });
  });

  testWidgets('a payslip tile shows who, when, net and state', (tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: PayslipTile(
            row: {
              'id': 9,
              'reference': 'PAY000009',
              'employee': {'id': 7, 'name': 'Hasnat Azam'},
              'period': {'label': 'September 2026'},
              'net': 47500,
              'currency': 'BDT',
              'state': 'draft',
              'state_label': 'Draft',
            },
          ),
        ),
      ),
    );
    expect(find.text('Hasnat Azam'), findsOneWidget);
    expect(find.text('PAY000009 · September 2026'), findsOneWidget);
    expect(find.text('৳47,500.00'), findsOneWidget);
    expect(find.text('Draft'), findsOneWidget);
  });

  testWidgets('a balance card opens its breakdown', (tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: Center(
            child: LeaveBalanceCard(
              card: {
                'name': 'Casual Leave',
                'unit': 'hour',
                'allocated': 192,
                'approved': 152,
                'pending': 0,
                'available': 40,
              },
            ),
          ),
        ),
      ),
    );
    expect(find.text('40:00'), findsOneWidget);
    expect(find.text('Casual Leave'), findsOneWidget);
    await tester.tap(find.text('40:00'));
    await tester.pumpAndSettle();
    expect(find.text('192:00 hours'), findsOneWidget);
    expect(find.text('152:00 hours'), findsOneWidget);
    expect(find.text('40:00 hours'), findsOneWidget);
  });
}
