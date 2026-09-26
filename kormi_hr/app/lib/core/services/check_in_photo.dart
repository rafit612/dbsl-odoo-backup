import 'dart:convert';

import 'package:image_picker/image_picker.dart';

import '../api/kormi_plane.dart';

/// Odoo 20's photo at check-in, when the company asks for one (Attendances ‣
/// Settings ‣ "Take Pictures on Check-In"). A small front-camera picture as a
/// data URL within Odoo's 20 KB limit; null when not wanted, cancelled or too
/// large — the check-in then goes ahead without it, as in Odoo itself.
class CheckInPhoto {
  static Future<String?> takeIfWanted() async {
    if (!KormiAccess.checkinPhoto) return null;
    try {
      for (final (size, quality) in [(240.0, 55), (180.0, 40)]) {
        final shot = await ImagePicker().pickImage(
          source: ImageSource.camera,
          preferredCameraDevice: CameraDevice.front,
          maxWidth: size,
          maxHeight: size,
          imageQuality: quality,
        );
        if (shot == null) return null;
        final bytes = await shot.readAsBytes();
        if (bytes.length <= 20 * 1024) {
          return 'data:image/jpeg;base64,${base64Encode(bytes)}';
        }
      }
    } catch (_) {
      // No camera, or permission refused: check in without a photo.
    }
    return null;
  }
}
