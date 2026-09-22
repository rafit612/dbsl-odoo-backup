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

  group('normalizeBinaries', () {
    test('Odoo 20 wraps a binary field; the base64 comes back out', () {
      final rows = OdooSessionManager.normalizeBinaries([
        {
          'id': 7,
          'name': 'Hasnat',
          'image_1920': {'content': 'aGVsbG8=', 'size': 5},
        },
      ]);
      expect(rows.first['image_1920'], 'aGVsbG8=');
      expect(rows.first['name'], 'Hasnat');
    });

    test('an attachment also carries a filename', () {
      final row = OdooSessionManager.normalizeBinaries({
        'raw': {'filename': 'cv.pdf', 'content': 'JVBER', 'size': 5},
      });
      expect(row['raw'], 'JVBER');
    });

    test('a plain base64 string from 18 / 19 is left alone', () {
      final row = OdooSessionManager.normalizeBinaries({
        'image_1920': 'aGVsbG8=',
      });
      expect(row['image_1920'], 'aGVsbG8=');
    });

    test('an ordinary map that happens to hold content is not flattened', () {
      final row = OdooSessionManager.normalizeBinaries({
        'message': {'content': 'hi', 'author': 'me'},
      });
      expect(row['message'], isA<Map>());
    });
  });
}
