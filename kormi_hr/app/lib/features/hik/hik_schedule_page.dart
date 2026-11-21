import 'package:material_ui/material_ui.dart';

import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:kormi_hr/core/design/kormi_type.dart';
import 'package:kormi_hr/core/design/kormi_widgets.dart';
import 'hik_people_pages.dart';
import 'hik_service.dart';
import 'hik_ui.dart';

const hikWeekDays = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];

/// Puts Odoo departments or working schedules on the terminals the admin ticks (the web "Add to terminals").
Future<void> hikPushToTerminals(BuildContext context, String model, List<int> ids, String what) async {
  final to = await hikPickTerminals(context, title: 'Put $what on which terminals?');
  if (to == null || !context.mounted) return;
  final r = await hikRun(context, () async {
    final wiz = await HikService.call(
      'hikvision.push.wizard',
      'create',
      args: [
        {
          'res_model': model,
          'res_ids': ids.join(','),
          'device_ids': [
            [6, 0, to],
          ],
        },
      ],
    );
    await HikService.call('hikvision.push.wizard', 'action_apply', ids: [wiz]);
    final rows = HikService.rows(
      await HikService.call(
        'hikvision.push.wizard',
        'read',
        args: [
          [wiz],
          ['result'],
        ],
      ),
    );
    return rows.isEmpty ? '' : '${rows.first['result'] ?? ''}';
  }, working: 'Putting $what on the terminals…');
  if (r != null && context.mounted) hikSnack(context, r.isEmpty ? 'Done.' : r);
}

/// Who may enter when: the terminal's schedules (2-16; 1 is "Always"). Hours with time pickers (up to 8 periods a
/// day), closed days with date pickers, filled from an Odoo working schedule (hours and public holidays).
class HikSchedulesTab extends StatefulWidget {
  const HikSchedulesTab({super.key, required this.id});
  final int id;
  @override
  State<HikSchedulesTab> createState() => _HikSchedulesTabState();
}

class _HikSchedulesTabState extends State<HikSchedulesTab> {
  int _n = 0;
  int get id => widget.id;

  Future<void> _edit(Map<String, dynamic>? s) async {
    final saved = await Navigator.push<bool>(
      context,
      MaterialPageRoute(
        builder: (_) => HikScheduleEditor(id: id, schedule: s),
      ),
    );
    if (saved == true) setState(() => _n++);
  }

  @override
  Widget build(BuildContext context) {
    final odoo = HikService.current?.has('calendars') == true;
    return HikLoader<List<dynamic>>(
      key: ValueKey(_n),
      load: () => Future.wait([
        HikService.dev(id, 'hik_schedules'),
        if (odoo)
          HikService.call(
            'resource.calendar',
            'search_read',
            kwargs: {
              'fields': ['name', 'hik_terminals'],
              'order': 'name',
            },
          ).catchError((_) => <dynamic>[]),
      ]),
      builder: (context, d, reload) {
        final rows = HikService.rows(d[0]);
        final cals = d.length > 1 ? HikService.rows(d[1]) : const <Map<String, dynamic>>[];
        return ListView(
          padding: const EdgeInsets.all(16),
          children: [
            HikSection(
              title: 'Schedules on the terminal (${rows.length})',
              hint:
                  '"Always" (1) needs no schedule. Deleting a schedule gives its people "Always", so nobody is locked out.',
              trailing: IconButton(
                tooltip: 'New schedule',
                icon: const Icon(Icons.add_rounded),
                onPressed: () => _edit(null),
              ),
              children: [
                if (rows.isEmpty)
                  Text(
                    'None yet: everyone may enter at any time.',
                    style: KormiType.caption(color: KormiColors.inkMuted),
                  ),
                for (final s in rows)
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    leading: CircleAvatar(radius: 16, child: Text('${s['no']}')),
                    title: Text('${s['name']}'),
                    subtitle: Text(_summary(s)),
                    onTap: () => _edit(s),
                    trailing: IconButton(
                      icon: const Icon(Icons.delete_outline_rounded),
                      onPressed: () async {
                        if (!await hikConfirm(
                          context,
                          'Delete ${s['name']}?',
                          'Its people get "Always".',
                          ok: 'Delete',
                          danger: true,
                        ))
                          return;
                        if (!context.mounted) return;
                        final moved = await hikRun(context, () => HikService.dev(id, 'hik_delete_schedule', [s['no']]));
                        if (moved != null && context.mounted)
                          hikSnack(context, 'Deleted; $moved people set to "Always".');
                        await reload();
                      },
                    ),
                  ),
              ],
            ),
            if (odoo) ...[
              HikSection(
                title: 'Working schedules of ${HikService.system}',
                hint:
                    'Put a working schedule on terminals (hours and public holidays), or give each linked person their own.',
                children: [
                  for (final c in cals)
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      dense: true,
                      leading: const Icon(Icons.event_note_rounded, color: KormiColors.odoo),
                      title: Text('${c['name']}'),
                      subtitle: Text(
                        c['hik_terminals'] is String && '${c['hik_terminals']}'.isNotEmpty
                            ? 'On ${c['hik_terminals']}'
                            : 'Not on a terminal',
                      ),
                      trailing: TextButton(
                        onPressed: () async {
                          await hikPushToTerminals(context, 'resource.calendar', [c['id'] as int], '${c['name']}');
                          await reload();
                        },
                        child: const Text('Add to terminals'),
                      ),
                    ),
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      OutlinedButton.icon(
                        icon: const Icon(Icons.people_alt_outlined, size: 18),
                        label: const Text('Each person: their own schedule'),
                        onPressed: () async {
                          await hikRun(
                            context,
                            () => HikService.dev(id, 'hik_sync_schedules_from_odoo'),
                            done: 'Every linked person has their working schedule.',
                            working: 'Giving people their working schedules…',
                          );
                          await reload();
                        },
                      ),
                      OutlinedButton.icon(
                        icon: const Icon(Icons.beach_access_outlined, size: 18),
                        label: const Text('Sync public holidays'),
                        onPressed: () => hikRun(
                          context,
                          () => HikService.call('resource.calendar.leaves', 'action_hik_sync_holidays', ids: [0]),
                          done: 'Public holidays sent to the terminals.',
                          working: 'Sending public holidays…',
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ],
          ],
        );
      },
    );
  }

  String _summary(Map<String, dynamic> s) {
    final days = s['days'] is Map ? Map<String, dynamic>.from(s['days'] as Map) : <String, dynamic>{};
    final open = hikWeekDays
        .where((d) => (days[d] as List?)?.isNotEmpty == true)
        .map((d) => d.substring(0, 3))
        .join(' ');
    final hol = (s['holidays'] as List?)?.length ?? 0;
    return '${open.isEmpty ? 'No day open' : open}${hol > 0 ? '  ·  $hol closed periods' : ''}';
  }
}

class HikScheduleEditor extends StatefulWidget {
  const HikScheduleEditor({super.key, required this.id, this.schedule});
  final int id;
  final Map<String, dynamic>? schedule;
  @override
  State<HikScheduleEditor> createState() => _HikScheduleEditorState();
}

class _HikScheduleEditorState extends State<HikScheduleEditor> {
  late final _name = TextEditingController(text: '${widget.schedule?['name'] ?? ''}');
  final Map<String, List<List<String>>> _days = {for (final d in hikWeekDays) d: []};
  final List<List<String>> _holidays = [];
  List<Map<String, dynamic>> _cals = const [];
  List<List<String>> _mandatory = const [];
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    final s = widget.schedule;
    if (s != null) {
      final days = s['days'] is Map ? Map<String, dynamic>.from(s['days'] as Map) : <String, dynamic>{};
      for (final d in hikWeekDays) {
        _days[d] = [
          for (final p in (days[d] as List? ?? const [])) [for (final x in p as List) '$x'],
        ];
      }
      _holidays.addAll([
        for (final h in (s['holidays'] as List? ?? const [])) [for (final x in h as List) '$x'],
      ]);
    }
    if (HikService.current?.has('calendars') == true) {
      HikService.dev(widget.id, 'hik_odoo_calendars')
          .then((v) {
            if (mounted) setState(() => _cals = HikService.rows(v));
          })
          .catchError((_) {});
    }
  }

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  void _fill(Map<String, dynamic> c) => setState(() {
    if (_name.text.isEmpty) _name.text = '${c['name']}';
    final days = Map<String, dynamic>.from(c['days'] as Map);
    for (final d in hikWeekDays) {
      _days[d] = [
        for (final p in (days[d] as List? ?? const [])) [for (final x in p as List) '$x'],
      ];
    }
    _holidays
      ..clear()
      ..addAll([
        for (final h in (c['holidays'] as List? ?? const []).take(8)) [for (final x in (h as List).take(2)) '$x'],
      ]);
    _mandatory = [
      for (final m in (c['mandatory'] as List? ?? const [])) [for (final x in m as List) '$x'],
    ];
  });

  Future<void> _save() async {
    final name = _name.text.trim();
    if (name.isEmpty) {
      hikSnack(context, 'Give the schedule a name.', error: true);
      return;
    }
    for (final d in hikWeekDays) {
      for (final p in _days[d]!) {
        if (p[0].compareTo(p[1]) >= 0) {
          hikSnack(context, '$d: the end ${p[1]} must be after the start ${p[0]}.', error: true);
          return;
        }
      }
    }
    for (final h in _holidays) {
      if (h[0].compareTo(h[1]) > 0) {
        hikSnack(context, 'Closed days: ${h[1]} is before ${h[0]}.', error: true);
        return;
      }
    }
    setState(() => _busy = true);
    final r = await hikRun(
      context,
      () => HikService.dev(widget.id, 'hik_save_schedule', [widget.schedule?['no'] ?? 0, name, _days, _holidays]),
      done: 'Schedule "$name" saved on the terminal.',
    );
    if (!mounted) return;
    setState(() => _busy = false);
    if (r != null) Navigator.pop(context, true);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(widget.schedule == null ? 'New schedule' : 'Schedule ${widget.schedule!['no']}')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          KormiField(label: 'Name (up to 32 letters)', controller: _name, icon: Icons.label_outline_rounded),
          const SizedBox(height: 12),
          if (_cals.isNotEmpty)
            HikSection(
              title: 'Fill from a working schedule of ${HikService.system}',
              hint: 'Its hours and public holidays. Mandatory days stay open.',
              children: [
                DropdownButtonFormField<int>(
                  isExpanded: true,
                  decoration: const InputDecoration(labelText: 'Working schedule'),
                  items: [for (final c in _cals) DropdownMenuItem(value: c['id'] as int, child: Text('${c['name']}'))],
                  onChanged: (v) => _fill(_cals.firstWhere((c) => c['id'] == v)),
                ),
                for (final m in _mandatory)
                  Text(
                    'Mandatory day (stays open): ${m[0]} ${m.length > 2 ? m[2] : ''}',
                    style: KormiType.caption(color: KormiColors.info),
                  ),
              ],
            ),
          HikSection(
            title: 'Hours people may enter',
            hint: 'Up to 8 periods a day. A day with none is closed.',
            children: [for (final d in hikWeekDays) _day(d)],
          ),
          HikSection(
            title: 'Closed days (${_holidays.length} of 8)',
            hint: 'Nobody with this schedule may enter on these dates.',
            trailing: _holidays.length >= 8
                ? null
                : IconButton(
                    icon: const Icon(Icons.add_rounded),
                    onPressed: () async {
                      final a = await hikPickDate(context);
                      if (a == null || !context.mounted) return;
                      final b = await hikPickDate(context, initial: a);
                      if (b == null) return;
                      setState(() => _holidays.add([a, b]));
                    },
                  ),
            children: [
              for (var i = 0; i < _holidays.length; i++)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  dense: true,
                  leading: const Icon(Icons.event_busy_rounded, color: KormiColors.warning),
                  title: Text(
                    _holidays[i][0] == _holidays[i][1] ? _holidays[i][0] : '${_holidays[i][0]} to ${_holidays[i][1]}',
                  ),
                  trailing: IconButton(
                    icon: const Icon(Icons.close_rounded),
                    onPressed: () => setState(() => _holidays.removeAt(i)),
                  ),
                ),
            ],
          ),
          KormiButton(label: 'Save on the terminal', icon: Icons.save_rounded, busy: _busy, onPressed: _save),
          const SizedBox(height: 24),
        ],
      ),
    );
  }

  Widget _day(String d) {
    final periods = _days[d]!;
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 104,
            child: Padding(
              padding: const EdgeInsets.only(top: 10),
              child: Text(d, maxLines: 1, softWrap: false, overflow: TextOverflow.fade, style: KormiType.body()),
            ),
          ),
          Expanded(
            child: Wrap(
              spacing: 6,
              runSpacing: 4,
              children: [
                for (var i = 0; i < periods.length; i++)
                  InputChip(
                    label: Text('${periods[i][0]} - ${periods[i][1]}'),
                    onPressed: () async {
                      final a = await hikPickTime(context, initial: periods[i][0]);
                      if (a == null || !mounted) return;
                      final b = await hikPickTime(context, initial: periods[i][1]);
                      if (b == null) return;
                      setState(() => periods[i] = [a, b]);
                    },
                    onDeleted: () => setState(() => periods.removeAt(i)),
                  ),
                if (periods.length < 8)
                  ActionChip(
                    avatar: const Icon(Icons.add_rounded, size: 16),
                    label: const Text('Add hours'),
                    onPressed: () async {
                      final a = await hikPickTime(context, initial: '08:00');
                      if (a == null || !mounted) return;
                      final b = await hikPickTime(context, initial: '17:00');
                      if (b == null) return;
                      setState(() => periods.add([a, b]));
                    },
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
