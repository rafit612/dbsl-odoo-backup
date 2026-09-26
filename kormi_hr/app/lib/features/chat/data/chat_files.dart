import 'dart:io';

import 'package:file_picker/file_picker.dart';
import 'package:http/http.dart' as http;
import 'package:open_filex/open_filex.dart';
import 'package:path_provider/path_provider.dart';

import 'chat_api.dart';
import 'chat_models.dart';

/// Attachments fetched once into the app's cache, then opened or saved from
/// there. The server only hands a file to members of its chat.
class ChatFiles {
  const ChatFiles._();

  static final Map<int, Future<File?>> _inflight = {};

  static Future<File?> fetch(ChatAttachment att) {
    // A block body on purpose: with `=> _inflight.remove(id)` the callback
    // returns this very future, whenComplete waits for it, and it waits for
    // itself — every voice note, video and file hung on its spinner forever.
    return _inflight[att.id] ??= _download(att).whenComplete(() {
      _inflight.remove(att.id);
    });
  }

  static Future<File?> _download(ChatAttachment att) async {
    final dir = Directory('${(await getTemporaryDirectory()).path}/kormi_chat');
    if (!await dir.exists()) await dir.create(recursive: true);
    final safe = att.name.replaceAll(RegExp(r'[^\w.\- ]'), '_');
    final file = File('${dir.path}/${att.id}_$safe');
    if (await file.exists() && await file.length() > 0) return file;
    final s = await ChatApi.session();
    if (s == null) return null;
    try {
      final response = await http
          .get(
            Uri.parse('${s.base}${att.url}'),
            headers: {'Cookie': 'session_id=${s.sessionId}'},
          )
          .timeout(const Duration(minutes: 2));
      if (response.statusCode != 200) return null;
      await file.writeAsBytes(response.bodyBytes, flush: true);
      return file;
    } catch (_) {
      return null;
    }
  }

  /// Open with the phone's own viewer. Returns false when it could not.
  static Future<bool> open(ChatAttachment att) async {
    final file = await fetch(att);
    if (file == null) return false;
    final result = await OpenFilex.open(file.path);
    return result.type == ResultType.done;
  }

  /// Save a copy where the person chooses. Only offered when the company
  /// allows downloads.
  static Future<bool> saveCopy(ChatAttachment att) async {
    final file = await fetch(att);
    if (file == null) return false;
    final path = await FilePicker.saveFile(
      fileName: att.name,
      bytes: await file.readAsBytes(),
    );
    return path != null;
  }
}
