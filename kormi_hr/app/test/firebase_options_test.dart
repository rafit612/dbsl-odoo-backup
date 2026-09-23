import 'package:firebase_core/firebase_core.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kormi_hr/core/services/kormi_push_service.dart';

/// The app ships with no Firebase configuration; every company supplies its
/// own through its Odoo. These check the one piece that can be tested without
/// a device or a network: whether a reply from a server is fit to start
/// Firebase with. Half-filled values must be rejected, because Firebase
/// throws on them and the failure would come long after the mistake.
void main() {
  FirebaseOptions? build(Map<String, dynamic> raw) =>
      KormiPushService.optionsForTesting(raw);

  const good = {
    'apiKey': 'AIzaSyExample',
    'appId': '1:1234567890:android:abcdef',
    'messagingSenderId': '1234567890',
    'projectId': 'demo-project',
  };

  test('a complete reply becomes Firebase options', () {
    final options = build(Map<String, dynamic>.from(good));
    expect(options, isNotNull);
    expect(options!.projectId, 'demo-project');
    expect(options.messagingSenderId, '1234567890');
    expect(options.appId, '1:1234567890:android:abcdef');
  });

  for (final missing in good.keys) {
    test('a reply with no $missing is refused', () {
      final raw = Map<String, dynamic>.from(good)..remove(missing);
      expect(build(raw), isNull);
    });

    test('a reply with an empty $missing is refused', () {
      final raw = Map<String, dynamic>.from(good)..[missing] = '';
      expect(build(raw), isNull);
    });
  }

  test('a value of the wrong type is refused, not cast', () {
    final raw = Map<String, dynamic>.from(good)..['messagingSenderId'] = 1234;
    expect(build(raw), isNull);
  });

  test('an empty reply is refused', () {
    expect(build(<String, dynamic>{}), isNull);
  });
}
