import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:path_provider/path_provider.dart';

/// Read-through cache for offline use. Every successful READ from Odoo is kept
/// for up to [maxAge] (7 days, as the user asked), per server, database and
/// user. When the server cannot be reached the last copy is served instead of
/// an error; when it comes back, the shells refetch.
///
/// Only reads are cached. Writes are never queued here: an attendance or leave
/// request made offline would carry the wrong time or skip the server's
/// checks, so it fails with a clear message instead.
///
/// This is HR data at rest on the phone: it lives in the app's private support
/// directory, expires after [maxAge] and is deleted on logout.
class OfflineCache {
  OfflineCache._();

  static const maxAge = Duration(days: 7);

  /// Timestamp of the oldest saved copy shown during the current offline
  /// spell. Null while everything on screen is live.
  static final ValueNotifier<DateTime?> servedFrom = ValueNotifier(null);

  static Directory? _root;
  static int _generation = 0;
  static int _writeId = 0;

  @visibleForTesting
  static void useDirectoryForTesting(Directory directory) => _root = directory;

  static Future<Directory> _rootDir() async {
    return _root ??= Directory(
      '${(await getApplicationSupportDirectory()).path}/kormi_cache',
    );
  }

  static Future<Directory> _dir(String scope) async {
    final dir = Directory('${(await _rootDir()).path}/${_hash(scope)}');
    if (!await dir.exists()) await dir.create(recursive: true);
    return dir;
  }

  /// Two 32-bit FNV-1a hashes: stable file names without a crypto dependency.
  /// The full key is stored in the file and compared on read, so a collision
  /// can only cause a miss, never someone else's data.
  static String _hash(String input) {
    final bytes = utf8.encode(input);
    int fnv(int seed) {
      var h = seed;
      for (final b in bytes) {
        h ^= b;
        h = (h * 0x01000193) & 0xFFFFFFFF;
      }
      return h;
    }

    return fnv(0x811c9dc5).toRadixString(16).padLeft(8, '0') +
        fnv(0x050c5d1f).toRadixString(16).padLeft(8, '0');
  }

  static Future<File> _file(String scope, String key) async =>
      File('${(await _dir(scope)).path}/${_hash(key)}.json');

  static Future<void> write(String scope, String key, Object? value) async {
    try {
      final generation = _generation;
      final file = await _file(scope, key);
      final temporary = File('${file.path}.${_writeId++}.tmp');
      await temporary.writeAsString(
        jsonEncode({
          's': scope,
          'k': key,
          't': DateTime.now().millisecondsSinceEpoch,
          'v': value,
        }),
      );
      if (generation != _generation) {
        if (await temporary.exists()) await temporary.delete();
        return;
      }
      await temporary.rename(file.path);
    } catch (_) {
      // A cache that cannot write must never break a live read.
    }
  }

  static Future<({DateTime at, Object? value})?> read(
    String scope,
    String key,
  ) async {
    try {
      final file = await _file(scope, key);
      if (!await file.exists()) return null;
      final data = jsonDecode(await file.readAsString());
      if (data is! Map ||
          data['s'] != scope ||
          data['k'] != key ||
          data['t'] is! int) {
        return null;
      }
      final at = DateTime.fromMillisecondsSinceEpoch(data['t'] as int);
      if (DateTime.now().difference(at) > maxAge ||
          at.isAfter(DateTime.now())) {
        await file.delete();
        return null;
      }
      return (at: at, value: data['v']);
    } catch (_) {
      return null;
    }
  }

  static void _markServed(DateTime at) {
    final current = servedFrom.value;
    if (current == null || at.isBefore(current)) servedFrom.value = at;
  }

  /// Called when the server answers again: what is on screen is about to be
  /// refetched, so stop calling it "saved".
  static void markLive() => servedFrom.value = null;

  /// Delete copies older than [maxAge]. Cheap; run at start-up.
  static Future<void> purgeExpired() async {
    try {
      final root = await _rootDir();
      if (!await root.exists()) return;
      final cutoff = DateTime.now().subtract(maxAge);
      await for (final entity in root.list(recursive: true)) {
        if (entity is File && (await entity.lastModified()).isBefore(cutoff)) {
          await entity.delete();
        }
      }
    } catch (_) {}
  }

  /// Forget everything — on logout, so the next person on this phone never
  /// sees the previous person's data.
  /// Bytes currently held by the offline cache (all users on this device).
  static Future<int> sizeInBytes() async {
    try {
      final root = await _rootDir();
      if (!await root.exists()) return 0;
      var total = 0;
      await for (final entity in root.list(
        recursive: true,
        followLinks: false,
      )) {
        if (entity is File) total += await entity.length();
      }
      return total;
    } catch (_) {
      return 0;
    }
  }

  static Future<void> clearAll() async {
    _generation++;
    try {
      final root = await _rootDir();
      if (await root.exists()) await root.delete(recursive: true);
    } catch (_) {}
    servedFrom.value = null;
  }

  /// odoo_rpc wraps transport failures in OdooException, so the type alone is
  /// not enough; the message tells a dead network from a server-side error.
  static bool isNetworkError(Object error) {
    if (error is SocketException ||
        error is TimeoutException ||
        error is HttpException ||
        error is HandshakeException) {
      return true;
    }
    final text = error.toString();
    const markers = [
      'NoInternetException',
      'ServerUnreachableException',
      'SocketException',
      'ClientException',
      'TimeoutException',
      'HandshakeException',
      'Failed host lookup',
      'Connection refused',
      'Connection reset',
      'Connection closed',
      'Network is unreachable',
      'No route to host',
    ];
    return markers.any(text.contains);
  }

  /// Run [fetch]; on success keep a copy. When [online] is false, or the
  /// fetch fails on the network, return the saved copy if there is one no
  /// older than [maxAge]; otherwise the original error stands.
  static Future<dynamic> guard(
    String scope,
    String key,
    Future<dynamic> Function() fetch, {
    required bool online,
  }) async {
    if (!online) {
      final hit = await read(scope, key);
      if (hit != null) {
        _markServed(hit.at);
        return hit.value;
      }
      throw const SocketException(
        'No saved data is available offline. Connect to load this page.',
      );
    }
    final generation = _generation;
    try {
      final value = await fetch().timeout(const Duration(seconds: 30));
      if (generation == _generation) await write(scope, key, value);
      return value;
    } catch (error) {
      if (!isNetworkError(error)) rethrow;
      final hit = await read(scope, key);
      if (hit == null) rethrow;
      _markServed(hit.at);
      return hit.value;
    }
  }
}
