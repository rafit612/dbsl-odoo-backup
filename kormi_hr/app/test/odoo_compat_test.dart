import 'package:flutter_test/flutter_test.dart';
import 'package:kormi_hr/core/services/odoo_session_manager.dart';

void main() {
  group('aliasLeaveType', () {
    test('19.5 / 20 rows gain the old holiday_status_id key', () {
      final rows = OdooSessionManager.aliasLeaveType([
        {
          'id': 1,
          'work_entry_type_id': [3, 'Paid Time Off'],
        },
      ]);
      expect(rows.first['holiday_status_id'], [3, 'Paid Time Off']);
    });

    test('older rows are left as they are', () {
      final rows = OdooSessionManager.aliasLeaveType([
        {
          'id': 1,
          'holiday_status_id': [3, 'Paid Time Off'],
        },
      ]);
      expect(rows.first['holiday_status_id'], [3, 'Paid Time Off']);
      expect(rows.first.containsKey('work_entry_type_id'), isFalse);
    });

    test('a non-list answer never throws', () {
      expect(OdooSessionManager.aliasLeaveType(null), isEmpty);
      expect(OdooSessionManager.aliasLeaveType('error'), isEmpty);
    });
  });
}
