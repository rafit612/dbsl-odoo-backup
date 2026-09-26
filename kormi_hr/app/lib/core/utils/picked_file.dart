import 'dart:io';

import 'package:file_picker/file_picker.dart';
import 'package:path_provider/path_provider.dart';

/// A picked file as a real [File]. From file_picker 13 a pick may come back
/// as an Android content URI with no path; its bytes are then copied into
/// the app's cache so upload code can keep working with a path.
Future<File?> pickedToFile(PlatformFile? picked) async {
  if (picked == null) return null;
  final path = picked.path;
  if (path != null) return File(path);
  final bytes = await picked.readAsBytes();
  final dir = await getTemporaryDirectory();
  final safe = picked.name.replaceAll(RegExp(r'[/\\]'), '_');
  final file = File(
    '${dir.path}/pick_${DateTime.now().microsecondsSinceEpoch}_$safe',
  );
  await file.writeAsBytes(bytes, flush: true);
  return file;
}
