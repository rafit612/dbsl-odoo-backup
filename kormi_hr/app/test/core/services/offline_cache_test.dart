import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:kormi_hr/core/services/offline_cache.dart';

void main() {
  late Directory directory;
  setUp(() async {
    directory = await Directory.systemTemp.createTemp('kormi-cache-test-');
    OfflineCache.useDirectoryForTesting(directory);
    OfflineCache.markLive();
  });
  tearDown(() async {
    await OfflineCache.clearAll();
  });
  test('offline reads use saved data and never fetch', () async {
    await OfflineCache.write('user-a', 'page', [1, 2]);
    final result = await OfflineCache.guard('user-a', 'page', () async {
      fail('An offline cache hit must not use the network');
    }, online: false);
    expect(result, [1, 2]);
    expect(OfflineCache.servedFrom.value, isNotNull);
  });
  test('offline miss fails immediately and does not cross users', () async {
    await OfflineCache.write('user-a', 'page', ['private']);
    await expectLater(
      OfflineCache.guard('user-b', 'page', () async {
        fail('An offline cache miss must not hang on the network');
      }, online: false),
      throwsA(isA<SocketException>()),
    );
  });
  test('online fetch replaces cache and expired data is removed', () async {
    await OfflineCache.write('user-a', 'page', ['old']);
    expect(
      await OfflineCache.guard(
        'user-a',
        'page',
        () async => ['new'],
        online: true,
      ),
      ['new'],
    );
    expect((await OfflineCache.read('user-a', 'page'))!.value, ['new']);
    final file =
        (await directory.list(recursive: true).where((e) => e is File).first)
            as File;
    final data = jsonDecode(await file.readAsString()) as Map<String, dynamic>;
    data['t'] = DateTime.now()
        .subtract(const Duration(days: 8))
        .millisecondsSinceEpoch;
    await file.writeAsString(jsonEncode(data));
    expect(await OfflineCache.read('user-a', 'page'), isNull);
    expect(await file.exists(), isFalse);
  });
  test('a request completing after logout cannot repopulate cache', () async {
    final response = Completer<dynamic>();
    final pending = OfflineCache.guard(
      'user-a',
      'page',
      () => response.future,
      online: true,
    );
    await OfflineCache.clearAll();
    response.complete(['private']);
    await pending;
    expect(await OfflineCache.read('user-a', 'page'), isNull);
  });
  test('permission denial never falls back to old authorised data', () async {
    await OfflineCache.write('user-a', 'page', ['private']);
    await expectLater(
      OfflineCache.guard('user-a', 'page', () async {
        throw StateError('Access denied');
      }, online: true),
      throwsStateError,
    );
  });
}
