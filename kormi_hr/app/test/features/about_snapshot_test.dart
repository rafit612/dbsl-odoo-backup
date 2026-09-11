import 'package:flutter_test/flutter_test.dart';
import 'package:kormi_hr/features/about/about_data.dart';

const zk = 'dotbd_hr_zk_attendance_suite';
const hik = 'dotbd_hr_hikvision_attendance_suite';
const combined = 'dotbd_hr_zkteco_hikvision';

void main() {
  test('ZKTeco only: ZKTeco unlocked, the others not', () {
    const s = AboutSnapshot(modules: {zk: true, hik: false, combined: false});
    expect(s.unlocked(zk), isTrue);
    expect(s.unlocked(hik), isFalse);
    expect(s.unlocked(combined), isFalse);
    expect(s.includedViaCombined(hik), isFalse);
  });

  test('Hikvision only: Hikvision unlocked, the others not', () {
    const s = AboutSnapshot(modules: {zk: false, hik: true, combined: false});
    expect(s.unlocked(hik), isTrue);
    expect(s.unlocked(zk), isFalse);
    expect(s.unlocked(combined), isFalse);
  });

  test('Combined suite: both standalone suites count as included', () {
    const s = AboutSnapshot(modules: {zk: false, hik: false, combined: true});
    expect(s.includedViaCombined(zk), isTrue);
    expect(s.includedViaCombined(hik), isTrue);
    expect(s.includedViaCombined(combined), isFalse);
    expect([zk, hik, combined].every(s.unlocked), isTrue);
  });

  test('Nothing installed: nothing unlocked', () {
    const s = AboutSnapshot(modules: {zk: false, hik: false, combined: false});
    expect([zk, hik, combined].any(s.unlocked), isFalse);
  });
}
