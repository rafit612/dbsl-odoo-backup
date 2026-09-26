import 'package:geolocator/geolocator.dart';
import '../api/kormi_api.dart';
import 'check_in_photo.dart';

/// Captures location only on an explicit attendance action. There is no offline
/// queue: the server confirms both the state transition and the timestamp.
class MobileAttendanceService {
  static Future<KormiResult> record({required bool checkOut}) async {
    if (!await Geolocator.isLocationServiceEnabled()) {
      return KormiResult.failure(
        'location_off',
        'Turn on location services, then try again.',
      );
    }
    var permission = await Geolocator.checkPermission();
    if (permission == LocationPermission.denied)
      permission = await Geolocator.requestPermission();
    if (permission == LocationPermission.denied ||
        permission == LocationPermission.deniedForever) {
      return KormiResult.failure(
        'location_denied',
        'Allow location access in your device settings to record attendance.',
      );
    }
    try {
      final position = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.high,
          timeLimit: Duration(seconds: 20),
        ),
      );
      final photo = checkOut ? null : await CheckInPhoto.takeIfWanted();
      return await KormiApi.toggleAttendance(
        checkInImage: photo,
        latitude: position.latitude,
        longitude: position.longitude,
        accuracy: position.accuracy,
        isMocked: position.isMocked,
        expect: checkOut ? 'out' : 'in',
      );
    } catch (_) {
      return KormiResult.failure(
        'location_unavailable',
        'Could not get your location. Move to an open area and try again.',
      );
    }
  }

  /// Best-effort location for internal (Odoo) check-in. That path never
  /// required GPS and must not start to; when the phone can say where it is,
  /// Odoo stores it on the attendance, as the attendance app did. Never
  /// throws: null means "check in without coordinates".
  /// A fix plus why there is none: 'ok', 'off', 'denied' or 'unavailable'.
  /// Used for offline punches, where the server records the reason.
  static Future<({double? lat, double? lon, String gps, bool mocked})>
  positionWithStatus() async {
    try {
      if (!await Geolocator.isLocationServiceEnabled()) {
        return (lat: null, lon: null, gps: 'off', mocked: false);
      }
      var permission = await Geolocator.checkPermission();
      if (permission == LocationPermission.denied) {
        permission = await Geolocator.requestPermission();
      }
      if (permission == LocationPermission.denied ||
          permission == LocationPermission.deniedForever) {
        return (lat: null, lon: null, gps: 'denied', mocked: false);
      }
      final p = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.high,
          timeLimit: Duration(seconds: 10),
        ),
      );
      return (lat: p.latitude, lon: p.longitude, gps: 'ok', mocked: p.isMocked);
    } catch (_) {
      return (lat: null, lon: null, gps: 'unavailable', mocked: false);
    }
  }

  static Future<Position?> tryPosition() async {
    try {
      if (!await Geolocator.isLocationServiceEnabled()) return null;
      var permission = await Geolocator.checkPermission();
      if (permission == LocationPermission.denied) {
        permission = await Geolocator.requestPermission();
      }
      if (permission == LocationPermission.denied ||
          permission == LocationPermission.deniedForever) {
        return null;
      }
      return await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.high,
          timeLimit: Duration(seconds: 8),
        ),
      );
    } catch (_) {
      return null;
    }
  }
}
