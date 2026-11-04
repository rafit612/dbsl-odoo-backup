import 'package:kormi_hr/core/events/workday_refresh_bus.dart';
import 'dart:async';
import 'package:material_ui/material_ui.dart';
import 'package:kormi_hr/core/design/kormi_person_avatar.dart';
import '../../core/api/kormi_api.dart';
import '../../core/design/kormi_widgets.dart';
import '../../core/services/connectivity_service.dart';

class LiveWorkdays extends StatefulWidget {
  const LiveWorkdays({super.key, this.team = false});
  final bool team;
  @override
  State<LiveWorkdays> createState() => _LiveWorkdaysState();
}

class _LiveWorkdaysState extends State<LiveWorkdays>
    with WidgetsBindingObserver {
  List<Map<String, dynamic>> _rows = [];
  String? _error;
  bool _loading = false;
  bool _saved = false;
  Timer? _ticker, _refresh;
  StreamSubscription<void>? _workdaySub;
  StreamSubscription<void>? _reconnect;
  String _filter = 'All';
  int _total = 0;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _load();
    _ticker = Timer.periodic(const Duration(seconds: 1), (_) {
      if (mounted && ConnectivityService.instance.online.value) setState(() {});
    });
    _refresh = Timer.periodic(const Duration(seconds: 30), (_) {
      if (ConnectivityService.instance.online.value) _load();
    });
    _reconnect = ConnectivityService.instance.onReconnected.listen(
      (_) => _load(),
    );
    ConnectivityService.instance.online.addListener(_connectionChanged);
    // A check-in/out just happened: show it now, not at the next poll.
    _workdaySub = WorkdayRefreshBus.stream.listen((_) => _load());
  }

  void _connectionChanged() {
    if (!mounted) return;
    setState(() {
      if (!ConnectivityService.instance.online.value) _saved = true;
    });
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) _load();
  }

  Future<void> _load({bool more = false}) async {
    if (_loading) return;
    setState(() => _loading = true);
    final result = await KormiApi.liveWorkdays(
      team: widget.team,
      offset: more ? _rows.length : 0,
    );
    if (!mounted) return;
    setState(() {
      _loading = false;
      _error = result.ok
          ? null
          : result.message ?? 'Workday information is unavailable.';
      if (result.error == 'access_denied' || result.error == 'no_grant') {
        _rows = [];
        _total = 0;
      }
      if (result.ok) {
        final records = (result.data['records'] as List? ?? [])
            .map(
              (v) => {
                ...Map<String, dynamic>.from(v as Map),
                '_receivedAt': DateTime.now(),
              },
            )
            .toList();
        _rows = more ? [..._rows, ...records] : records;
        _saved = !ConnectivityService.instance.online.value;
        _total = (result.data['total'] as num?)?.toInt() ?? _rows.length;
      }
    });
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    ConnectivityService.instance.online.removeListener(_connectionChanged);
    _workdaySub?.cancel();
    _ticker?.cancel();
    _refresh?.cancel();
    _reconnect?.cancel();
    super.dispose();
  }

  String _duration(int seconds) {
    final duration = Duration(seconds: seconds.clamp(0, 999999));
    return '${duration.inHours.toString().padLeft(2, '0')}:${(duration.inMinutes % 60).toString().padLeft(2, '0')}:${(duration.inSeconds % 60).toString().padLeft(2, '0')}';
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final offline = _saved || !ConnectivityService.instance.online.value;
    final filtered = _rows.where(
      (r) =>
          _filter == 'All' ||
          (_filter == 'Late'
              ? r['late'] == true
              : r['status'] == _filter.toLowerCase()),
    );
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        // No refresh button: this reloads every 30 seconds, on reconnect and
        // after every check-in or out, and the page pulls to refresh.
        Text(
          widget.team ? 'Live team workdays' : 'Your working time',
          style: theme.textTheme.titleLarge,
        ),
        Text(
          offline
              ? 'Saved workday · reconnect for live updates'
              : 'Updates every 30 seconds · schedule in each employee’s timezone',
          style: theme.textTheme.bodySmall,
        ),
        if (widget.team)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 12),
            child: Wrap(
              spacing: 8,
              children: [
                for (final value in ['All', 'Present', 'Absent', 'Late'])
                  ChoiceChip(
                    label: Text(value),
                    selected: _filter == value,
                    onSelected: (_) => setState(() => _filter = value),
                  ),
              ],
            ),
          ),
        if (_loading) const LinearProgressIndicator(),
        if (_error != null)
          Padding(padding: const EdgeInsets.all(12), child: Text(_error!)),
        for (final row in filtered)
          Builder(
            builder: (context) {
              final now = DateTime.now();
              final serverNow = DateTime.tryParse(row['server_now'] ?? '');
              final end = DateTime.tryParse(
                row['clock_boundary'] ?? row['day_end'] ?? '',
              );
              final delta = row['counting'] == true && !offline
                  ? now.difference(row['_receivedAt'] as DateTime).inSeconds
                  : 0;
              final remaining = serverNow != null && end != null
                  ? end.difference(serverNow).inSeconds.clamp(0, 86400)
                  : 0;
              final seconds =
                  (row['worked_seconds'] as num? ?? 0).toInt() +
                  delta.clamp(0, remaining);
              final planned = (row['planned_seconds'] as num? ?? 0).toInt();
              final overtime = seconds > planned && seconds > 0;
              final color = overtime
                  ? theme.colorScheme.error
                  : theme.colorScheme.secondary;
              return Padding(
                padding: const EdgeInsets.only(top: 12),
                child: KormiCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      KormiPersonLabel(
                        name: '${row['name'] ?? ''}',
                        employeeId: (row['employee_id'] as num?)?.toInt(),
                        size: 32,
                        style: theme.textTheme.titleMedium,
                      ),
                      const SizedBox(height: 8),
                      Text(
                        _duration(seconds),
                        style: theme.textTheme.headlineLarge?.copyWith(
                          color: color,
                          fontFeatures: const [FontFeature.tabularFigures()],
                        ),
                      ),
                      Text(
                        '${overtime
                            ? 'Overtime'
                            : row['running'] == true
                            ? 'Working'
                            : 'Not checked in'} · Scheduled ${_duration(planned)}',
                      ),
                      Text(
                        '${row['date']} · ${row['timezone']}${_lateText(row)}',
                        style: theme.textTheme.bodySmall,
                      ),
                    ],
                  ),
                ),
              );
            },
          ),
        if (!_loading && _rows.isEmpty && _error == null)
          const Padding(
            padding: EdgeInsets.all(16),
            child: Text('No workdays are available for your account.'),
          ),
        if (widget.team && _total > _rows.length)
          TextButton(
            onPressed: _loading ? null : () => _load(more: true),
            child: Text('Load more (${_rows.length} of $_total)'),
          ),
      ],
    );
  }
}

class LiveWorkdaysPage extends StatelessWidget {
  const LiveWorkdaysPage({super.key});
  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Working today')),
    body: const SingleChildScrollView(
      padding: EdgeInsets.all(20),
      child: LiveWorkdays(team: true),
    ),
  );
}

/// " · Late 25 min", from the server's own count (the attendance suite's
/// rules when installed). Older servers only say late or not.
String _lateText(Map row) {
  if (row['late'] != true) return '';
  final minutes = (row['late_minutes'] as num?)?.toInt();
  if (minutes == null || minutes <= 0) return ' · Late';
  final h = minutes ~/ 60;
  final m = minutes % 60;
  return h > 0 ? ' · Late ${h}h ${m}m' : ' · Late $m min';
}
