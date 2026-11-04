import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:kormi_hr/core/design/kormi_person_avatar.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/api/kormi_api.dart';
import '../manager/manager_employee_form/page/employee_form_page.dart';
import '../manager/manager_employee_form/bloc/employee_form_bloc.dart';
import '../../core/utils/late_text.dart';

/// Tells every board on screen to reload — the Overview's pull-to-refresh
/// bumps it.
class TeamBoardBus {
  TeamBoardBus._();
  static final ValueNotifier<int> tick = ValueNotifier<int>(0);
  static void refresh() => tick.value++;
}

/// Colour and icon for each bucket, after the design the owner picked:
/// every status its own outlined card.
const _style = <String, (Color, IconData)>{
  'not_in': (Color(0xFFE5484D), Icons.person_off_outlined),
  'in': (Color(0xFF3B82F6), Icons.login_rounded),
  'break': (Color(0xFF22A06B), Icons.coffee_outlined),
  'back': (Color(0xFFF5A524), Icons.replay_rounded),
  'out': (Color(0xFF8E4EC6), Icons.logout_rounded),
  'leave': (Color(0xFF6B7280), Icons.beach_access_outlined),
  'overtime_in': (Color(0xFF0EA5B7), Icons.more_time_rounded),
  'overtime_out': (Color(0xFF8B5A2B), Icons.timer_off_outlined),
};

Color _avatarColor(String name) {
  const palette = [
    Color(0xFFEF4444),
    Color(0xFFF59E0B),
    Color(0xFF10B981),
    Color(0xFF3B82F6),
    Color(0xFF8B5CF6),
    Color(0xFFEC4899),
    Color(0xFF14B8A6),
    Color(0xFF6366F1),
  ];
  return palette[name.codeUnits.fold<int>(0, (a, b) => a + b) % palette.length];
}

String _initials(String name) {
  final parts = name.trim().split(RegExp(r'\s+')).where((p) => p.isNotEmpty);
  return parts.take(2).map((p) => p[0].toUpperCase()).join();
}

class _Avatar extends StatelessWidget {
  const _Avatar(this.name, {this.size = 30, this.employeeId});
  final String name;
  final double size;

  /// With it, the person's photo covers the initials once it loads.
  final int? employeeId;

  @override
  Widget build(BuildContext context) => KormiInitialsPhoto(
    initials: _initials(name),
    color: _avatarColor(name),
    size: size,
    employeeId: employeeId,
  );
}

int? _id(Object? v) => v is num ? v.toInt() : null;

/// Today at a glance for the whole team: who has not come in, who is in, on
/// a break, back, gone home, on leave, or working overtime — then four trend
/// cards and hours worked this week.
class TeamStatusBoard extends StatefulWidget {
  const TeamStatusBoard({super.key});

  @override
  State<TeamStatusBoard> createState() => _TeamStatusBoardState();
}

class _TeamStatusBoardState extends State<TeamStatusBoard> {
  Map<String, Object?>? _data;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    TeamBoardBus.tick.addListener(_load);
    _load();
  }

  @override
  void dispose() {
    TeamBoardBus.tick.removeListener(_load);
    super.dispose();
  }

  Future<void> _load() async {
    final result = await KormiApi.workforceBoard();
    if (!mounted) return;
    setState(() {
      _loading = false;
      if (result.ok) _data = result.data;
    });
  }

  List<Map<String, Object?>> _list(Object? raw) => (raw as List? ?? const [])
      .whereType<Map>()
      .map((e) => Map<String, Object?>.from(e))
      .toList();

  @override
  Widget build(BuildContext context) {
    if (_loading && _data == null) {
      return const Padding(
        padding: EdgeInsets.symmetric(vertical: 24),
        child: Center(child: CircularProgressIndicator()),
      );
    }
    final data = _data;
    // An older server without the route: show nothing rather than a broken
    // block; the rest of Overview still works.
    if (data == null) return const SizedBox.shrink();
    final theme = Theme.of(context);
    final buckets = _list(data['buckets']);
    final trends = _list(data['trends']);
    final week = _list(data['week']);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text('Today', style: theme.textTheme.titleMedium),
        const SizedBox(height: 10),
        LayoutBuilder(
          builder: (context, box) {
            final columns = box.maxWidth >= 700 ? 4 : 2;
            final width = (box.maxWidth - 10 * (columns - 1)) / columns;
            return Wrap(
              spacing: 10,
              runSpacing: 10,
              children: [
                for (final b in buckets)
                  SizedBox(
                    width: width,
                    child: _BucketCard(bucket: b, people: _list(b['people'])),
                  ),
              ],
            );
          },
        ),
        if (trends.isNotEmpty) ...[
          const SizedBox(height: 18),
          Text('This month', style: theme.textTheme.titleMedium),
          const SizedBox(height: 10),
          GridView.count(
            crossAxisCount: 2,
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            mainAxisSpacing: 10,
            crossAxisSpacing: 10,
            childAspectRatio: 1.9,
            children: [for (final t in trends) _TrendCard(trend: t)],
          ),
        ],
        if (week.isNotEmpty) ...[
          const SizedBox(height: 18),
          _WeekHours(rows: week),
        ],
      ],
    );
  }
}

class _BucketCard extends StatelessWidget {
  const _BucketCard({required this.bucket, required this.people});
  final Map<String, Object?> bucket;
  final List<Map<String, Object?>> people;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final key = '${bucket['key']}';
    final (color, icon) =
        _style[key] ?? (theme.colorScheme.primary, Icons.people);
    final shown = people.take(5).toList();
    final more = people.length - shown.length;

    return Material(
      color: theme.colorScheme.surface,
      borderRadius: BorderRadius.circular(16),
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: people.isEmpty
            ? null
            : () => Navigator.push(
                context,
                MaterialPageRoute(
                  builder: (_) => _BucketPage(
                    bucketKey: key,
                    title: '${bucket['label']} (${people.length})',
                    people: people,
                  ),
                ),
              ),
        child: Container(
          constraints: const BoxConstraints(minHeight: 96),
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(16),
            border: Border.all(
              color: color.withValues(alpha: 0.75),
              width: 1.5,
            ),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Icon(icon, size: 16, color: color),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Text(
                      '${bucket['label']} (${people.length})',
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: theme.textTheme.labelLarge,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 10),
              if (people.isEmpty)
                Text(
                  'Nobody',
                  style: theme.textTheme.bodySmall?.copyWith(
                    color: theme.colorScheme.onSurfaceVariant,
                  ),
                )
              else
                Wrap(
                  spacing: 4,
                  runSpacing: 4,
                  children: [
                    for (final p in shown)
                      _Avatar('${p['name']}', employeeId: _id(p['id'])),
                    if (more > 0)
                      CircleAvatar(
                        radius: 15,
                        backgroundColor: color.withValues(alpha: 0.15),
                        child: Text(
                          '+$more',
                          style: TextStyle(
                            fontSize: 11,
                            fontWeight: FontWeight.w700,
                            color: color,
                          ),
                        ),
                      ),
                  ],
                ),
            ],
          ),
        ),
      ),
    );
  }
}

class _TrendCard extends StatelessWidget {
  const _TrendCard({required this.trend});
  final Map<String, Object?> trend;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final change = (trend['change'] as num?)?.toDouble();
    final goodUp = trend['good_when'] == 'up';
    final up = (change ?? 0) >= 0;
    final good = change == null ? null : (up == goodUp);
    final tone = good == null
        ? theme.colorScheme.onSurfaceVariant
        : (good ? const Color(0xFF22A06B) : const Color(0xFFE5484D));

    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: theme.colorScheme.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: theme.colorScheme.outlineVariant),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Row(
            children: [
              Text(
                '${trend['value']}',
                style: theme.textTheme.titleLarge?.copyWith(
                  fontWeight: FontWeight.w700,
                ),
              ),
              const Spacer(),
              if (change != null) ...[
                Icon(
                  up ? Icons.trending_up_rounded : Icons.trending_down_rounded,
                  size: 18,
                  color: tone,
                ),
                const SizedBox(width: 2),
                Text(
                  '${change.abs().toStringAsFixed(1)}%',
                  style: theme.textTheme.labelMedium?.copyWith(color: tone),
                ),
              ],
            ],
          ),
          Text('${trend['label']}', style: theme.textTheme.labelLarge),
          Text(
            change == null
                ? 'Nothing to compare yet'
                : '${up ? 'Up' : 'Down'} vs same days last month',
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: theme.textTheme.labelSmall?.copyWith(
              color: theme.colorScheme.onSurfaceVariant,
            ),
          ),
        ],
      ),
    );
  }
}

class _WeekHours extends StatefulWidget {
  const _WeekHours({required this.rows});
  final List<Map<String, Object?>> rows;

  @override
  State<_WeekHours> createState() => _WeekHoursState();
}

class _WeekHoursState extends State<_WeekHours> {
  bool _all = false;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final rows = _all ? widget.rows : widget.rows.take(8).toList();
    final top = widget.rows.fold<double>(
      1,
      (m, r) => ((r['hours'] as num?)?.toDouble() ?? 0) > m
          ? (r['hours'] as num).toDouble()
          : m,
    );
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: theme.colorScheme.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: theme.colorScheme.outlineVariant),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text('Working hours · this week', style: theme.textTheme.titleSmall),
          const SizedBox(height: 12),
          for (final r in rows)
            Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: Row(
                children: [
                  _Avatar('${r['name']}', size: 26, employeeId: _id(r['id'])),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          '${r['name']}',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: theme.textTheme.labelMedium,
                        ),
                        const SizedBox(height: 4),
                        ClipRRect(
                          borderRadius: BorderRadius.circular(4),
                          child: LinearProgressIndicator(
                            minHeight: 6,
                            value:
                                ((r['hours'] as num?)?.toDouble() ?? 0) / top,
                            backgroundColor:
                                theme.colorScheme.surfaceContainerHighest,
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 10),
                  Text('${r['hours']} h', style: theme.textTheme.labelMedium),
                ],
              ),
            ),
          if (widget.rows.length > 8)
            TextButton(
              onPressed: () => setState(() => _all = !_all),
              child: Text(
                _all ? 'Show fewer' : 'Show all ${widget.rows.length}',
              ),
            ),
        ],
      ),
    );
  }
}

/// Everyone in one bucket. Clocked-in people show how long they have been
/// in, ticking; people who have not come in get call and message buttons.
class _BucketPage extends StatefulWidget {
  const _BucketPage({
    required this.bucketKey,
    required this.title,
    required this.people,
  });

  final String bucketKey;
  final String title;
  final List<Map<String, Object?>> people;

  @override
  State<_BucketPage> createState() => _BucketPageState();
}

class _BucketPageState extends State<_BucketPage> {
  Timer? _tick;

  bool get _live =>
      const {'in', 'back', 'overtime_in'}.contains(widget.bucketKey);

  @override
  void initState() {
    super.initState();
    if (_live) {
      _tick = Timer.periodic(const Duration(seconds: 1), (_) {
        if (mounted) setState(() {});
      });
    }
  }

  @override
  void dispose() {
    _tick?.cancel();
    super.dispose();
  }

  String _since(Object? iso) {
    final t = iso is String ? DateTime.tryParse(iso) : null;
    if (t == null) return '';
    final d = DateTime.now().toUtc().difference(t.toUtc());
    String two(int n) => n.toString().padLeft(2, '0');
    return '${two(d.inHours)}:${two(d.inMinutes % 60)}:${two(d.inSeconds % 60)}';
  }

  String _hours(Object? seconds) {
    final s = (seconds as num?)?.toInt() ?? 0;
    return '${(s / 3600).toStringAsFixed(1)} h';
  }

  Future<void> _launch(Uri uri) async {
    if (!await launchUrl(uri) && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('No app on this phone can open that.')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(widget.title)),
      body: ListView.separated(
        padding: const EdgeInsets.symmetric(vertical: 8),
        itemCount: widget.people.length,
        separatorBuilder: (_, __) => const Divider(height: 1, indent: 72),
        itemBuilder: (context, i) {
          final p = widget.people[i];
          final phone = '${p['phone'] ?? ''}';
          final email = '${p['email'] ?? ''}';
          Widget? trailing;
          if (_live) {
            trailing = Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  _since(p['since']),
                  style: theme.textTheme.titleSmall?.copyWith(
                    fontFeatures: const [FontFeature.tabularFigures()],
                  ),
                ),
                const Icon(Icons.chevron_right_rounded),
              ],
            );
          } else if (widget.bucketKey == 'not_in') {
            trailing = Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                IconButton(
                  tooltip: 'Message',
                  onPressed: phone.isEmpty && email.isEmpty
                      ? null
                      : () => _launch(
                          phone.isNotEmpty
                              ? Uri(scheme: 'sms', path: phone)
                              : Uri(scheme: 'mailto', path: email),
                        ),
                  icon: const Icon(Icons.chat_bubble_outline_rounded),
                ),
                IconButton(
                  tooltip: 'Call',
                  onPressed: phone.isEmpty
                      ? null
                      : () => _launch(Uri(scheme: 'tel', path: phone)),
                  icon: const Icon(Icons.call_outlined),
                ),
              ],
            );
          } else if (widget.bucketKey == 'leave') {
            trailing = Text(
              '${p['leave'] ?? 'Time off'}',
              style: theme.textTheme.labelMedium,
            );
          } else {
            trailing = Text(
              _hours(p['worked_seconds']),
              style: theme.textTheme.titleSmall,
            );
          }
          final late = (p['late_minutes'] as num?)?.toInt() ?? 0;
          final lateActual = (p['late_actual_minutes'] as num?)?.toInt() ?? 0;
          final subtitle = [
            if ('${p['job']}'.isNotEmpty) '${p['job']}',
            if (late > 0) kormiLateText(lateActual, late),
          ].join(' · ');
          return ListTile(
            leading: _Avatar(
              '${p['name']}',
              size: 44,
              employeeId: _id(p['id']),
            ),
            title: Text(
              '${p['name']}',
              style: const TextStyle(fontWeight: FontWeight.w600),
            ),
            subtitle: subtitle.isEmpty ? null : Text(subtitle),
            trailing: trailing,
            onTap: () => Navigator.push(
              context,
              MaterialPageRoute(
                builder: (_) => BlocProvider(
                  create: (_) => EmployeeFormBloc(),
                  child: EmployeeFormPage(
                    employeeId: (p['id'] as num).toInt(),
                    employeeName: '${p['name']}',
                  ),
                ),
              ),
            ),
          );
        },
      ),
    );
  }
}
