import 'package:material_ui/material_ui.dart';

import '../../core/api/kormi_api.dart';
import '../../core/design/kormi_tokens.dart';
import '../../core/design/kormi_type.dart';
import '../../core/design/kormi_ui.dart';
import '../../core/design/kormi_widgets.dart';

/// My timesheets: this week's hours day by day, recent entries, and a way to
/// log time from the phone.
///
/// Only reachable when the server reports `features.timesheets` — the
/// Timesheets app installed and the Kormi setting on — so a database without
/// it never shows this screen at all.

String kormiHours(Object? value) {
  final hours = value is num ? value.toDouble() : 0.0;
  final whole = hours.truncate();
  final minutes = ((hours - whole) * 60).round();
  if (minutes == 60) return '${whole + 1}h';
  if (minutes == 0) return '${whole}h';
  return whole == 0 ? '${minutes}m' : '${whole}h ${minutes}m';
}

String _ref(Object? value) =>
    value is List && value.length > 1 ? '${value[1]}' : '';

const _weekdays = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

class TimesheetsPage extends StatefulWidget {
  const TimesheetsPage({super.key});

  @override
  State<TimesheetsPage> createState() => _TimesheetsPageState();
}

class _TimesheetsPageState extends State<TimesheetsPage> {
  late Future<KormiResult> _future = KormiApi.timesheets();

  Future<void> _reload() async {
    setState(() {
      _future = KormiApi.timesheets();
    });
    await _future;
  }

  Future<void> _logTime() async {
    final saved = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => const _LogTimeSheet(),
    );
    if (saved == true && mounted) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(const SnackBar(content: Text('Time logged')));
      _reload();
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('My timesheets')),
    floatingActionButton: FloatingActionButton.extended(
      onPressed: _logTime,
      icon: const Icon(Icons.add_rounded),
      label: const Text('Log time'),
    ),
    body: FutureBuilder<KormiResult>(
      future: _future,
      builder: (context, snapshot) {
        if (snapshot.connectionState != ConnectionState.done) {
          return const Center(child: CircularProgressIndicator());
        }
        final result = snapshot.data!;
        if (!result.ok) {
          return KormiEmpty(
            icon: Icons.timer_outlined,
            title: 'Timesheets unavailable',
            body: result.displayMessage,
            action: KormiButton(
              label: 'Try again',
              fullWidth: false,
              onPressed: _reload,
            ),
          );
        }
        final week = Map<String, dynamic>.from(
          result.data['week'] as Map? ?? {},
        );
        final byDay = Map<String, dynamic>.from(week['by_day'] as Map? ?? {});
        final start = DateTime.tryParse('${week['from']}');
        final rows = result.records
            .map((e) => Map<String, dynamic>.from(e))
            .toList();

        // Group entries under their day, newest first (the server sorts).
        final days = <String, List<Map<String, dynamic>>>{};
        for (final row in rows) {
          days.putIfAbsent('${row['date']}', () => []).add(row);
        }
        final dayMax = byDay.values.fold<double>(
          8,
          (m, v) => v is num && v > m ? v.toDouble() : m,
        );

        return RefreshIndicator(
          onRefresh: _reload,
          child: ListView(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 96),
            physics: const AlwaysScrollableScrollPhysics(),
            children: [
              KormiHeroPanel(
                label: 'THIS WEEK',
                title: kormiHours(week['hours']),
                subtitle: start == null
                    ? 'Logged this week'
                    : 'Logged since Monday ${start.day}/${start.month}',
                stats: [
                  KormiHeroStat(
                    value: '${result.data['total'] ?? rows.length}',
                    label: 'Entries',
                  ),
                  KormiHeroStat(
                    value: kormiHours(result.data['hours']),
                    label: 'On this page',
                  ),
                ],
              ),
              const SizedBox(height: KormiSpace.lg),
              if (start != null) ...[
                const KormiSectionHeader(title: 'Day by day'),
                const SizedBox(height: KormiSpace.sm),
                for (var i = 0; i < 7; i++)
                  Padding(
                    padding: const EdgeInsets.only(bottom: KormiSpace.xs),
                    child: Builder(
                      builder: (_) {
                        final day = start.add(Duration(days: i));
                        final key =
                            '${day.year.toString().padLeft(4, '0')}-'
                            '${day.month.toString().padLeft(2, '0')}-'
                            '${day.day.toString().padLeft(2, '0')}';
                        final hours = byDay[key] is num
                            ? (byDay[key] as num).toDouble()
                            : 0.0;
                        return KormiMeter(
                          label: '${_weekdays[i]} ${day.day}',
                          value: dayMax == 0 ? 0 : hours / dayMax,
                          valueLabel: kormiHours(hours),
                        );
                      },
                    ),
                  ),
                const SizedBox(height: KormiSpace.lg),
              ],
              const KormiSectionHeader(title: 'Recent entries'),
              const SizedBox(height: KormiSpace.sm),
              if (rows.isEmpty)
                const KormiEmpty(
                  icon: Icons.timer_outlined,
                  title: 'Nothing logged yet',
                  body: 'Tap "Log time" to record work on a project.',
                )
              else
                for (final entry in days.entries) ...[
                  Padding(
                    padding: const EdgeInsets.only(
                      top: KormiSpace.sm,
                      bottom: KormiSpace.xs,
                    ),
                    child: Text(
                      '${entry.key} · ${kormiHours(entry.value.fold<double>(0, (s, r) => s + ((r['unit_amount'] as num?)?.toDouble() ?? 0)))}',
                      style: KormiType.captionStrong(),
                    ),
                  ),
                  for (final row in entry.value)
                    Padding(
                      padding: const EdgeInsets.only(bottom: KormiSpace.sm),
                      child: KormiCard(
                        padding: const EdgeInsets.all(KormiSpace.md),
                        child: Row(
                          children: [
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    [
                                      _ref(row['project_id']),
                                      _ref(row['task_id']),
                                    ].where((e) => e.isNotEmpty).join(' · '),
                                    style: KormiType.bodyStrong(),
                                  ),
                                  if ('${row['name'] ?? ''}'.isNotEmpty &&
                                      row['name'] != '/')
                                    Text(
                                      '${row['name']}',
                                      style: KormiType.caption(),
                                    ),
                                ],
                              ),
                            ),
                            Text(
                              kormiHours(row['unit_amount']),
                              style: KormiType.bodyStrong(),
                            ),
                          ],
                        ),
                      ),
                    ),
                ],
            ],
          ),
        );
      },
    ),
  );
}

class _LogTimeSheet extends StatefulWidget {
  const _LogTimeSheet();

  @override
  State<_LogTimeSheet> createState() => _LogTimeSheetState();
}

class _LogTimeSheetState extends State<_LogTimeSheet> {
  final _hours = TextEditingController(text: '1');
  final _description = TextEditingController();
  List<Map<String, dynamic>> _projects = const [];
  int? _projectId;
  DateTime _date = DateUtils.dateOnly(DateTime.now());
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    KormiApi.timesheetProjects().then((result) {
      if (!mounted) return;
      setState(() {
        _projects = result.records
            .map((e) => Map<String, dynamic>.from(e))
            .toList();
        if (!result.ok) _error = result.displayMessage;
      });
    });
  }

  @override
  void dispose() {
    _hours.dispose();
    _description.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    final hours = double.tryParse(_hours.text.replaceAll(',', '.'));
    if (_projectId == null || hours == null || hours <= 0) {
      setState(() => _error = 'Pick a project and enter the hours.');
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    final result = await KormiApi.timesheetRecord(
      projectId: _projectId!,
      hours: hours,
      description: _description.text,
      date:
          '${_date.year.toString().padLeft(4, '0')}-'
          '${_date.month.toString().padLeft(2, '0')}-'
          '${_date.day.toString().padLeft(2, '0')}',
    );
    if (!mounted) return;
    if (result.ok) {
      Navigator.pop(context, true);
    } else {
      setState(() {
        _busy = false;
        _error = result.displayMessage;
      });
    }
  }

  @override
  Widget build(BuildContext context) => Padding(
    padding: EdgeInsets.fromLTRB(
      16,
      0,
      16,
      16 + MediaQuery.of(context).viewInsets.bottom,
    ),
    child: Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text('Log time', style: KormiType.title()),
        const SizedBox(height: KormiSpace.md),
        DropdownButtonFormField<int>(
          value: _projectId,
          isExpanded: true,
          decoration: const InputDecoration(labelText: 'Project'),
          items: [
            for (final project in _projects)
              DropdownMenuItem(
                value: project['id'] as int,
                child: Text(
                  '${project['name']}',
                  overflow: TextOverflow.ellipsis,
                ),
              ),
          ],
          onChanged: (value) => setState(() => _projectId = value),
        ),
        const SizedBox(height: KormiSpace.sm),
        Row(
          children: [
            Expanded(
              child: TextField(
                controller: _hours,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                decoration: const InputDecoration(labelText: 'Hours'),
              ),
            ),
            const SizedBox(width: KormiSpace.sm),
            Expanded(
              child: OutlinedButton.icon(
                icon: const Icon(Icons.event_outlined),
                label: Text('${_date.day}/${_date.month}/${_date.year}'),
                onPressed: () async {
                  final picked = await showDatePicker(
                    context: context,
                    initialDate: _date,
                    firstDate: DateTime(_date.year - 1),
                    lastDate: DateTime(_date.year + 1),
                  );
                  if (picked != null) setState(() => _date = picked);
                },
              ),
            ),
          ],
        ),
        const SizedBox(height: KormiSpace.sm),
        TextField(
          controller: _description,
          decoration: const InputDecoration(labelText: 'What did you work on?'),
        ),
        if (_error != null) ...[
          const SizedBox(height: KormiSpace.sm),
          Text(_error!, style: KormiType.caption(color: KormiColors.danger)),
        ],
        const SizedBox(height: KormiSpace.md),
        KormiButton(label: 'Save', busy: _busy, onPressed: _save),
      ],
    ),
  );
}
