import 'dart:async';

/// A very short-lived memory cache in front of the network, and — more
/// importantly — a de-duplicator for calls that are already in flight.
///
/// [OfflineCache] is a fallback: while the server is reachable it always goes
/// to the network, because a saved copy may be days old. That is right for
/// staying usable on a train, but it means nothing is ever saved on a page
/// that loads twice. Measuring a session against a demo server showed 29% of
/// all calls were the *same* call repeated inside five seconds — several
/// widgets on one screen each asking for `res.users.read`, and every tab
/// switch re-asking for what it had just been told.
///
/// So this sits one layer higher:
///
///  * **In flight** — a second caller with the same key waits on the first
///    call's future instead of opening its own. Always safe: the answer is
///    exactly what the network is about to return anyway.
///  * **Fresh** — a result is kept for [ttl] (seconds, not minutes) and handed
///    to callers that ask again within it.
///
/// Anything that changes data clears the whole memo through [invalidate], so a
/// check-in, an approval or a company switch is never answered from a copy
/// taken before it. With a ttl this short the worst case is a screen showing
/// data a few seconds old that nobody on this device changed.
///
/// Results are copied on the way out. Callers do sort and mutate the lists
/// they get back, and without a copy the second caller would inherit the
/// first one's edits.
class RpcMemo {
  RpcMemo._();

  /// How long a result stays fresh. Long enough to cover one screen building
  /// and a quick tab switch, short enough that nobody notices staleness.
  static Duration ttl = const Duration(seconds: 12);

  /// Off in tests unless asked for, so a test that stubs two different answers
  /// to the same call still sees both.
  static bool enabled = true;

  static final Map<String, _Entry> _fresh = {};
  static final Map<String, Future<dynamic>> _inFlight = {};

  /// Bumped by [invalidate] so a call that started before the change cannot
  /// store its now-stale answer.
  static int _generation = 0;

  static Future<dynamic> run(String key, Future<dynamic> Function() fetch) {
    if (!enabled) return fetch();

    final hit = _fresh[key];
    if (hit != null) {
      if (DateTime.now().difference(hit.at) < ttl) {
        return Future.value(_clone(hit.value));
      }
      _fresh.remove(key);
    }

    final pending = _inFlight[key];
    if (pending != null) return pending.then(_clone);

    final generation = _generation;
    final future = fetch();
    _inFlight[key] = future;
    return future
        .then((value) {
          if (generation == _generation) {
            _fresh[key] = _Entry(DateTime.now(), value);
          }
          return _clone(value);
        })
        .whenComplete(() {
          if (identical(_inFlight[key], future)) _inFlight.remove(key);
        });
  }

  /// Forget everything. Called after any write, on logout, on a company
  /// switch and whenever the user explicitly pulls to refresh.
  static void invalidate() {
    _generation++;
    _fresh.clear();
  }

  /// How many results are being held — for the settings screen and tests.
  static int get size => _fresh.length;

  /// Maps and lists are copied one level at a time; scalars and anything else
  /// is handed over as is, which is safe because callers cannot mutate them.
  ///
  /// The copy has to keep the `Map<String, dynamic>` type a JSON-RPC reply
  /// arrives with. Callers cast straight to it — `userRes.first as
  /// Map<String, dynamic>` — and `Map.map` on a value narrowed to `Map` would
  /// hand back a `Map<dynamic, dynamic>`, which fails that cast and empties
  /// the screen with no error anyone would see.
  static Object? _clone(Object? value) {
    if (value is Map) {
      final copy = <String, dynamic>{};
      for (final entry in value.entries) {
        copy[entry.key.toString()] = _clone(entry.value);
      }
      return copy;
    }
    if (value is List) return value.map(_clone).toList();
    return value;
  }
}

class _Entry {
  _Entry(this.at, this.value);

  final DateTime at;
  final Object? value;
}
