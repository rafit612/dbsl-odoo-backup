import 'package:flutter_test/flutter_test.dart';
import 'package:kormi_hr/features/about/about_data.dart';

KormiFeature _f(String title) => kormiFeatures.firstWhere((f) => f.title.startsWith(title));

void main() {
  const odoo19 = AboutSnapshot(odooVersion: 19, edition: 'community', modules: {'dotbd_kormi_chat': true});
  const odoo20 = AboutSnapshot(
    odooVersion: 20,
    edition: 'community',
    modules: {'dotbd_kormi_chat': true, 'dotbd_kormi_ai': false},
    odooFeatures: {'polls': true, 'favorite_channels': true, 'checkin_photo': false},
  );

  test('core features are always there', () {
    expect(odoo19.status(_f('Check in and out')).available, isTrue);
  });

  test('our missing modules are named, with a module to offer', () {
    final ai = odoo20.status(_f('HR assistant'));
    expect(ai.available, isFalse);
    expect(ai.reason, contains('Kormi AI'));
    expect(ai.module?.id, 'dotbd_kormi_ai');
    final suite = odoo20.status(_f('Attendance dashboard'));
    expect(suite.module, isNotNull);
  });

  test('Odoo 20 features say which Odoo is needed', () {
    final polls19 = odoo19.status(_f('Polls'));
    expect(polls19.available, isFalse);
    expect(polls19.reason, contains('Odoo 20'));
    expect(polls19.module, isNull, reason: 'nothing of ours to sell for this');
    expect(odoo20.status(_f('Polls')).available, isTrue);
  });

  test('an Odoo 20 feature switched off points to the setting', () {
    final photo = odoo20.status(_f('Photo at check-in'));
    expect(photo.available, isFalse);
    expect(photo.reason, contains('Take Pictures on Check-In'));
  });

  test('payroll explains Enterprise vs Community', () {
    expect(odoo20.status(_f('Payslips')).reason, contains('Enterprise'));
    const ent = AboutSnapshot(odooVersion: 20, edition: 'enterprise', present: {'payroll': true});
    expect(ent.status(_f('Payslips')).available, isTrue);
  });

  test('Approvals needs Enterprise; Expenses needs the Odoo app', () {
    final approvals = odoo20.status(_f('Odoo Approvals'));
    expect(approvals.available, isFalse);
    expect(approvals.reason, contains('Enterprise'));
    const ent = AboutSnapshot(
      odooVersion: 20,
      edition: 'enterprise',
      present: {'approvals': true, 'expenses': true},
    );
    expect(ent.status(_f('Odoo Approvals')).available, isTrue);
    expect(ent.status(_f('Receipts from the camera')).available, isTrue);
    expect(odoo20.status(_f('Receipts from the camera')).reason, contains('Expenses'));
  });

  test('nothing is claimed before the server answered', () {
    expect(const AboutSnapshot().status(_f('Check in and out')).available, isFalse);
  });
}
