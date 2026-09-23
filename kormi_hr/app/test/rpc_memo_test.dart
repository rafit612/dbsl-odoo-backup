import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:kormi_hr/core/services/rpc_memo.dart';

void main() {
  setUp(() {
    RpcMemo.invalidate();
    RpcMemo.enabled = true;
    RpcMemo.ttl = const Duration(seconds: 12);
  });

  tearDown(() => RpcMemo.invalidate());

  test('a second call inside the ttl does not reach the network', () async {
    var calls = 0;
    Future<dynamic> fetch() async {
      calls++;
      return {'value': calls};
    }

    expect(await RpcMemo.run('k', fetch), {'value': 1});
    expect(await RpcMemo.run('k', fetch), {'value': 1});
    expect(calls, 1);
  });

  test('two callers at once share one request', () async {
    var calls = 0;
    final gate = Completer<void>();
    Future<dynamic> fetch() async {
      calls++;
      await gate.future;
      return [1, 2, 3];
    }

    final first = RpcMemo.run('k', fetch);
    final second = RpcMemo.run('k', fetch);
    gate.complete();

    expect(await first, [1, 2, 3]);
    expect(await second, [1, 2, 3]);
    expect(calls, 1, reason: 'the second caller waits on the first');
  });

  test('different keys are kept apart', () async {
    await RpcMemo.run('a', () async => 'A');
    expect(await RpcMemo.run('b', () async => 'B'), 'B');
    expect(await RpcMemo.run('a', () async => 'changed'), 'A');
  });

  test('an expired result is fetched again', () async {
    RpcMemo.ttl = const Duration(milliseconds: 40);
    var calls = 0;
    Future<dynamic> fetch() async => ++calls;

    expect(await RpcMemo.run('k', fetch), 1);
    await Future<void>.delayed(const Duration(milliseconds: 60));
    expect(await RpcMemo.run('k', fetch), 2);
  });

  test('invalidate drops what is held', () async {
    var calls = 0;
    Future<dynamic> fetch() async => ++calls;

    expect(await RpcMemo.run('k', fetch), 1);
    RpcMemo.invalidate();
    expect(await RpcMemo.run('k', fetch), 2);
    expect(RpcMemo.size, 1);
  });

  test('a call started before invalidate does not store its answer', () async {
    final gate = Completer<void>();
    var calls = 0;
    Future<dynamic> fetch() async {
      calls++;
      await gate.future;
      return calls;
    }

    final inFlight = RpcMemo.run('k', fetch);
    // A check-in happens while the read is still on the wire.
    RpcMemo.invalidate();
    gate.complete();
    await inFlight;

    expect(RpcMemo.size, 0, reason: 'the stale answer was not kept');
    expect(await RpcMemo.run('k', () async => 99), 99);
  });

  test('callers cannot corrupt the held copy by mutating it', () async {
    Future<dynamic> fetch() async => [
      {'id': 1},
      {'id': 2},
    ];

    final first = await RpcMemo.run('k', fetch) as List;
    first.removeAt(0);
    (first.first as Map)['id'] = 99;

    final second = await RpcMemo.run('k', fetch) as List;
    expect(second.length, 2);
    expect((second.first as Map)['id'], 1);
  });

  test('a copied reply still casts the way call_kw callers cast it', () async {
    // What broke the company selector: the copy came back as
    // Map<dynamic, dynamic> and every `as Map<String, dynamic>` threw.
    Future<dynamic> fetch() async => [
      {
        'id': 1,
        'company_id': [1, 'My Company'],
        'partner_id': {'id': 3, 'name': 'Someone'},
      },
    ];

    await RpcMemo.run('k', fetch);
    final again = await RpcMemo.run('k', fetch);

    final rows = (again as List).cast<Map<String, dynamic>>();
    final row = rows.first;
    expect(row['company_id'], [1, 'My Company']);
    expect(row['partner_id'] as Map<String, dynamic>, {
      'id': 3,
      'name': 'Someone',
    });
  });

  test('disabled means every call goes through', () async {
    RpcMemo.enabled = false;
    var calls = 0;
    Future<dynamic> fetch() async => ++calls;

    await RpcMemo.run('k', fetch);
    await RpcMemo.run('k', fetch);
    expect(calls, 2);
  });
}
