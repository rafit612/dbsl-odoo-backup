import 'package:material_ui/material_ui.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/api/kormi_api.dart';
import '../../core/utils/kormi_time.dart';
import '../../core/api/kormi_plane.dart';
import '../../core/design/kormi_tokens.dart';
import '../../core/design/kormi_widgets.dart';
import '../../core/services/mobile_attendance_service.dart';
import '../manager/manager_attendance_form/bloc/attendance_form_bloc.dart';
import '../manager/manager_attendance_form/page/attendance_form_page.dart';

/// Where check-ins and check-outs happened, with the geofences they are
/// measured against. Everyone sees their own; people with team-attendance
/// rights (internal) or a team grant (portal) can switch to their team. The
/// server decides the scope — this page only asks.
class AttendanceMapPage extends StatefulWidget {
  const AttendanceMapPage({super.key});

  @override
  State<AttendanceMapPage> createState() => _AttendanceMapPageState();
}

class _AttendanceMapPageState extends State<AttendanceMapPage> {
  int _days = 1;
  bool _team = false;
  bool _loading = true;
  KormiResult? _result;

  final MapController _mapController = MapController();
  LatLng? _me;
  bool _locating = false;

  bool get _canSeeTeam => KormiAccess.canViewTeamAttendance;

  /// One colour per employee, so a team map reads at a glance. Stable for an
  /// employee id, so the same person keeps their colour between loads.
  static const List<Color> _palette = [
    KormiColors.brand,
    Color(0xFF1E88E5),
    KormiColors.success,
    Color(0xFF8E24AA),
    Color(0xFFEF6C00),
    KormiColors.info,
    Color(0xFF5E35B1),
    KormiColors.danger,
    Color(0xFF3949AB),
    KormiColors.accent,
  ];

  Color _employeeColor(Object? id) {
    final n = id is num ? id.toInt() : '$id'.hashCode;
    return _palette[n.abs() % _palette.length];
  }

  static LatLng? _at(Map? place) {
    final lat = place?['lat'], lon = place?['lon'];
    return lat is num && lon is num
        ? LatLng(lat.toDouble(), lon.toDouble())
        : null;
  }

  /// Every place the map has to show: fences, check-ins, check-outs and me.
  List<LatLng> _coordinates() {
    final data = _result?.data ?? const {};
    final fences = (data['fences'] as List? ?? const []).cast<Map>();
    final points = (data['points'] as List? ?? const []).cast<Map>();
    return <LatLng>[
      for (final f in fences) ?_at(f),
      for (final p in points) ...[
        ?_at(p['in'] as Map?),
        ?_at(p['out'] as Map?),
      ],
      // Not the phone's own position: standing far from the office would
      // zoom the map out to fit both.
    ];
  }

  /// Put the camera where the data is. Without this the map kept whatever
  /// view it had (a "random" place) after a reload or a filter change, and
  /// people had to scroll to find their own check-ins.
  void _fitToData() {
    final coordinates = _coordinates();
    if (coordinates.isEmpty) return;
    if (coordinates.length == 1) {
      _mapController.move(coordinates.first, 16);
      return;
    }
    _mapController.fitCamera(
      CameraFit.coordinates(
        coordinates: coordinates,
        padding: const EdgeInsets.all(48),
        maxZoom: 17,
      ),
    );
  }

  /// Where the phone is now, with the camera moved to it.
  Future<void> _locate() async {
    setState(() => _locating = true);
    final fix = await MobileAttendanceService.positionWithStatus();
    if (!mounted) return;
    setState(() {
      _locating = false;
      _me = fix.lat != null && fix.lon != null
          ? LatLng(fix.lat!, fix.lon!)
          : null;
    });
    if (_me != null) {
      _mapController.move(_me!, 16);
      return;
    }
    const reason = {
      'off': 'Turn on location to show where you are.',
      'denied': 'Allow location for kormiDotHRM to show where you are.',
    };
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(
          reason[fix.gps] ?? 'Your location is not available right now.',
        ),
      ),
    );
  }

  @override
  void initState() {
    super.initState();
    _load();
  }

  static String _ymd(DateTime d) =>
      '${d.year.toString().padLeft(4, '0')}-'
      '${d.month.toString().padLeft(2, '0')}-'
      '${d.day.toString().padLeft(2, '0')}';

  Future<void> _load() async {
    setState(() => _loading = true);
    final today = DateTime.now();
    final result = await KormiApi.geoOverview(
      from: _ymd(today.subtract(Duration(days: _days - 1))),
      to: _ymd(today),
      team: _team,
    );
    if (!mounted) return;
    setState(() {
      _result = result;
      _loading = false;
    });
    // The camera only follows `initialCameraFit` on the first build, so a
    // reload or a filter change has to move it explicitly.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) _fitToData();
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Attendance map'),
        actions: [
          IconButton(
            tooltip: 'Refresh',
            icon: const Icon(Icons.refresh_rounded),
            onPressed: _loading ? null : _load,
          ),
        ],
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
            child: Wrap(
              spacing: 8,
              runSpacing: 8,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                for (final option in const [
                  (1, 'Today'),
                  (7, '7 days'),
                  (30, '30 days'),
                ])
                  ChoiceChip(
                    label: Text(option.$2),
                    selected: _days == option.$1,
                    onSelected: (_) {
                      _days = option.$1;
                      _load();
                    },
                  ),
                if (_canSeeTeam)
                  SegmentedButton<bool>(
                    segments: const [
                      ButtonSegment(value: false, label: Text('Me')),
                      ButtonSegment(value: true, label: Text('Team')),
                    ],
                    selected: {_team},
                    onSelectionChanged: (value) {
                      _team = value.first;
                      _load();
                    },
                  ),
              ],
            ),
          ),
          if (_loading) const LinearProgressIndicator(minHeight: 2),
          Expanded(child: _body(context)),
        ],
      ),
    );
  }

  Widget _body(BuildContext context) {
    final result = _result;
    if (result == null) return const SizedBox();
    if (!result.ok) {
      return KormiEmpty(
        icon: Icons.location_off_outlined,
        title: 'Map unavailable',
        body: result.message ?? 'Unable to load locations.',
      );
    }
    final data = result.data;
    final fences = (data['fences'] as List? ?? []).cast<Map>();
    final points = (data['points'] as List? ?? []).cast<Map>();
    final canEdit = data['can_edit'] == true;
    return Column(
      children: [
        SizedBox(height: 280, child: _map(fences, points)),
        Expanded(
          child: points.isEmpty
              ? const KormiEmpty(
                  icon: Icons.map_outlined,
                  title: 'No check-ins in this period',
                  body: 'Check-ins and check-outs with a location appear here.',
                )
              : ListView.separated(
                  padding: const EdgeInsets.fromLTRB(16, 12, 16, 24),
                  itemCount: points.length,
                  separatorBuilder: (_, _) => const SizedBox(height: 8),
                  itemBuilder: (context, i) => _PointTile(
                    point: Map<String, dynamic>.from(points[i]),
                    showName: _team,
                    dotColor: _employeeColor(points[i]['employee_id']),
                    onTap: () =>
                        _details(Map<String, dynamic>.from(points[i]), canEdit),
                  ),
                ),
        ),
      ],
    );
  }

  Widget _map(List<Map> fences, List<Map> points) {
    LatLng? at(Map? place) => _at(place);
    final coordinates = _coordinates();
    final map = FlutterMap(
      mapController: _mapController,
      options: MapOptions(
        initialCenter: coordinates.isNotEmpty
            ? coordinates.first
            : const LatLng(23.8103, 90.4125),
        initialZoom: 15,
        initialCameraFit: coordinates.length > 1
            ? CameraFit.coordinates(
                coordinates: coordinates,
                padding: const EdgeInsets.all(48),
                maxZoom: 17,
              )
            : null,
      ),
      children: [
        TileLayer(
          urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
          userAgentPackageName: 'com.dotbdsolutions.kormihr',
        ),
        CircleLayer(
          circles: [
            for (final f in fences)
              if (at(f) != null)
                CircleMarker(
                  point: at(f)!,
                  radius: (f['radius'] as num? ?? 0).toDouble(),
                  useRadiusInMeter: true,
                  color: KormiColors.accent.withValues(alpha: 0.18),
                  borderColor: KormiColors.success,
                  borderStrokeWidth: 2,
                ),
          ],
        ),
        MarkerLayer(
          markers: [
            // Colour says WHO, the icon says in or out.
            for (final p in points) ...[
              if (at(p['in'] as Map?) != null)
                Marker(
                  point: at(p['in'] as Map?)!,
                  width: 30,
                  height: 30,
                  child: _Pin(
                    color: _employeeColor(p['employee_id']),
                    icon: Icons.login_rounded,
                  ),
                ),
              if (at(p['out'] as Map?) != null)
                Marker(
                  point: at(p['out'] as Map?)!,
                  width: 30,
                  height: 30,
                  child: _Pin(
                    color: _employeeColor(p['employee_id']),
                    icon: Icons.logout_rounded,
                  ),
                ),
            ],
            if (_me != null)
              Marker(point: _me!, width: 26, height: 26, child: const _MeDot()),
          ],
        ),
        // OpenStreetMap's tile policy requires visible attribution.
        const Align(
          alignment: Alignment.bottomRight,
          child: Padding(
            padding: EdgeInsets.all(4),
            child: DecoratedBox(
              decoration: BoxDecoration(color: Color(0xCCFFFFFF)),
              child: Padding(
                padding: EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                child: Text(
                  '© OpenStreetMap contributors',
                  style: TextStyle(fontSize: 10),
                ),
              ),
            ),
          ),
        ),
      ],
    );

    return Stack(
      children: [
        Positioned.fill(child: map),
        Positioned(
          right: 8,
          top: 8,
          child: Column(
            children: [
              _MapButton(
                tooltip: 'Show where I am',
                icon: Icons.my_location_rounded,
                busy: _locating,
                onPressed: _locating ? null : _locate,
              ),
              const SizedBox(height: 8),
              _MapButton(
                tooltip: 'Fit all check-ins',
                icon: Icons.center_focus_strong_rounded,
                onPressed: coordinates.isEmpty ? null : _fitToData,
              ),
            ],
          ),
        ),
      ],
    );
  }

  Future<void> _details(Map<String, dynamic> point, bool canEdit) async {
    await showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (sheetContext) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                '${point['employee_name']}',
                style: Theme.of(sheetContext).textTheme.titleLarge,
              ),
              const SizedBox(height: 12),
              _PlaceDetail(
                label: 'Check in',
                time: point['check_in'],
                place: point['in'],
              ),
              const SizedBox(height: 8),
              _PlaceDetail(
                label: 'Check out',
                time: point['check_out'],
                place: point['out'],
              ),
              const SizedBox(height: 16),
              for (final kind in const ['in', 'out'])
                if ((point[kind] as Map?)?['maps_url'] is String)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: OutlinedButton.icon(
                      icon: const Icon(Icons.map_outlined),
                      label: Text(
                        'Open check-${kind == 'in' ? 'in' : 'out'} in Google Maps',
                      ),
                      onPressed: () => launchUrl(
                        Uri.parse((point[kind] as Map)['maps_url'] as String),
                        mode: LaunchMode.externalApplication,
                      ),
                    ),
                  ),
              if (canEdit)
                FilledButton.icon(
                  icon: const Icon(Icons.edit_outlined),
                  label: const Text('Correct this attendance'),
                  onPressed: () async {
                    Navigator.pop(sheetContext);
                    await Navigator.push(
                      context,
                      MaterialPageRoute(
                        builder: (_) => BlocProvider(
                          create: (_) => AttendanceFormBloc(),
                          child: AttendanceFormPage(
                            attendanceId: point['attendance_id'] as int,
                            workingHours: '',
                          ),
                        ),
                      ),
                    );
                    if (mounted) _load();
                  },
                ),
            ],
          ),
        ),
      ),
    );
  }
}

String _clock(Object? serverTime) {
  if (serverTime is! String || serverTime.isEmpty) return '—';
  final parsed = DateTime.tryParse('${serverTime.replaceFirst(' ', 'T')}Z');
  if (parsed == null) return serverTime;
  return kormiShortDateTime(parsed.toLocal());
}

String _where(Map? place) {
  if (place == null || place['lat'] == null) return 'No location';
  final inside = place['inside'];
  final site = place['site'];
  if (inside == true) return 'Inside $site';
  if (inside == false) {
    final metres = (place['distance_m'] as num?)?.round();
    return '$metres m from $site';
  }
  return 'Location recorded';
}

class _PointTile extends StatelessWidget {
  const _PointTile({
    required this.point,
    required this.showName,
    required this.onTap,
    required this.dotColor,
  });

  final Map<String, dynamic> point;
  final bool showName;
  final VoidCallback onTap;

  /// The colour this employee's pins use on the map above.
  final Color dotColor;

  @override
  Widget build(BuildContext context) {
    final inPlace = point['in'] as Map?;
    final outside = inPlace?['inside'] == false;
    return KormiCard(
      onTap: onTap,
      child: Row(
        children: [
          _Pin(
            color: outside ? KormiColors.danger : KormiColors.success,
            icon: outside
                ? Icons.wrong_location_outlined
                : Icons.place_outlined,
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    if (showName) ...[
                      Container(
                        width: 10,
                        height: 10,
                        decoration: BoxDecoration(
                          color: dotColor,
                          shape: BoxShape.circle,
                        ),
                      ),
                      const SizedBox(width: 6),
                    ],
                    Flexible(
                      child: Text(
                        showName
                            ? '${point['employee_name']}'
                            : _clock(point['check_in']),
                        style: Theme.of(context).textTheme.titleSmall,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 2),
                Text(
                  '${showName ? '${_clock(point['check_in'])} · ' : ''}${_where(inPlace)}',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ],
            ),
          ),
          const Icon(Icons.chevron_right_rounded),
        ],
      ),
    );
  }
}

class _PlaceDetail extends StatelessWidget {
  const _PlaceDetail({
    required this.label,
    required this.time,
    required this.place,
  });

  final String label;
  final Object? time;
  final Object? place;

  @override
  Widget build(BuildContext context) {
    final map = place is Map ? place as Map : null;
    final ip = map?['ip'];
    return Text(
      '$label  ${_clock(time)}\n${_where(map)}${ip != null ? ' · IP $ip' : ''}',
      style: Theme.of(context).textTheme.bodyMedium,
    );
  }
}

class _Pin extends StatelessWidget {
  const _Pin({required this.color, required this.icon});

  final Color color;
  final IconData icon;

  @override
  Widget build(BuildContext context) => Container(
    width: 30,
    height: 30,
    decoration: BoxDecoration(
      color: color,
      shape: BoxShape.circle,
      border: Border.all(color: Colors.white, width: 2),
    ),
    child: Icon(icon, size: 16, color: Colors.white),
  );
}

/// The phone's own position: a blue dot, the convention people expect.
class _MeDot extends StatelessWidget {
  const _MeDot();

  @override
  Widget build(BuildContext context) => DecoratedBox(
    decoration: BoxDecoration(
      color: const Color(0xFF1E88E5),
      shape: BoxShape.circle,
      border: Border.all(color: Colors.white, width: 3),
      boxShadow: const [BoxShadow(color: Color(0x33000000), blurRadius: 6)],
    ),
  );
}

class _MapButton extends StatelessWidget {
  const _MapButton({
    required this.tooltip,
    required this.icon,
    required this.onPressed,
    this.busy = false,
  });

  final String tooltip;
  final IconData icon;
  final VoidCallback? onPressed;
  final bool busy;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Material(
      color: scheme.surface,
      shape: const CircleBorder(),
      elevation: 3,
      child: IconButton(
        tooltip: tooltip,
        onPressed: onPressed,
        icon: busy
            ? SizedBox.square(
                dimension: 18,
                child: CircularProgressIndicator(
                  strokeWidth: 2,
                  color: scheme.primary,
                ),
              )
            : Icon(icon, size: 20, color: scheme.onSurface),
      ),
    );
  }
}
