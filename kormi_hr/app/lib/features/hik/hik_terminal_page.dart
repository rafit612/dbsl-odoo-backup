import 'dart:convert';
import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:material_ui/material_ui.dart';

import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:kormi_hr/core/design/kormi_type.dart';
import 'package:kormi_hr/core/design/kormi_widgets.dart';
import 'hik_people_pages.dart';
import 'hik_schedule_page.dart';
import 'hik_service.dart';
import 'hik_ui.dart';

/// One terminal, every tab of the web "Terminal control" screen: overview (now, waiting changes), people, punches,
/// time and check-in, who may enter when, departments, network, security and privacy, door, and the tools
/// (backup, restore, people from a file, push, ISUP page, log, clear, reset).
class HikTerminalPage extends StatelessWidget {
  const HikTerminalPage({super.key, required this.id, required this.name});
  final int id;
  final String name;

  static const _tabs = [
    'Overview',
    'People',
    'Punches',
    'Time and check-in',
    'Who may enter when',
    'Departments',
    'Network',
    'Security',
    'Door',
    'Tools',
  ];

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: _tabs.length,
      child: Scaffold(
        appBar: AppBar(
          title: Text(name, overflow: TextOverflow.ellipsis),
          bottom: TabBar(
            isScrollable: true,
            tabAlignment: TabAlignment.start,
            tabs: [for (final t in _tabs) Tab(text: t)],
          ),
        ),
        body: TabBarView(
          children: [
            _Overview(id: id, name: name),
            HikTerminalPeople(id: id),
            _Punches(id: id),
            _TimeTab(id: id),
            HikSchedulesTab(id: id),
            _Departments(id: id),
            _Network(id: id),
            _Security(id: id),
            _Door(id: id),
            _Tools(id: id, name: name),
          ],
        ),
      ),
    );
  }
}

Widget _pad(List<Widget> children, {Future<void> Function()? onRefresh}) {
  final list = ListView(padding: const EdgeInsets.all(16), children: children);
  return onRefresh == null ? list : RefreshIndicator(onRefresh: onRefresh, child: list);
}

String _flat(dynamic v) {
  if (v == null || v == false) return '';
  if (v is Map) {
    return v.entries
        .where((e) => e.value != null && e.value is! Map && e.value is! List)
        .map((e) => '${hikLabel('${e.key}')}: ${e.value}')
        .join(', ');
  }
  if (v is List) return v.map(_flat).join('; ');
  return '$v';
}

// ------------------------------------------------------------------ overview
class _Overview extends StatelessWidget {
  const _Overview({required this.id, required this.name});
  final int id;
  final String name;

  @override
  Widget build(BuildContext context) {
    return HikLoader<List<dynamic>>(
      load: () => Future.wait([
        HikService.dev(id, 'hik_control_overview'),
        HikService.dev(id, 'hik_device_now').catchError((_) => <String, dynamic>{}),
        HikService.dev(id, 'hik_commands').catchError((_) => <dynamic>[]),
      ]),
      refreshEvery: const Duration(seconds: 15),
      builder: (context, d, reload) {
        final o = d[0] is Map ? Map<String, dynamic>.from(d[0] as Map) : <String, dynamic>{};
        final now = d[1] is Map ? Map<String, dynamic>.from(d[1] as Map) : <String, dynamic>{};
        final cmds = HikService.rows(d[2]);
        final waiting = cmds.where((c) => c['state'] == 'waiting' || c['state'] == 'failed').toList();
        final cap = o['capacity'] is Map ? Map<String, dynamic>.from(o['capacity'] as Map) : <String, dynamic>{};
        final ok = o['reachable'] == true;
        return _pad(onRefresh: reload, [
          HikSection(
            title: ok ? 'The terminal answers' : 'The terminal does not answer',
            trailing: HikDot(on: ok, size: 12),
            hint: ok
                ? null
                : '${o['error'] ?? 'Is it on and on the network?'} Changes you make wait for it and are done when it is back.',
            children: [
              HikKeyValue('Model', '${o['model'] is String ? o['model'] : ''}'),
              HikKeyValue('Serial number', '${o['serial'] is String ? o['serial'] : ''}'),
              HikKeyValue('Firmware', '${o['firmware'] is String ? o['firmware'] : ''}'),
              HikKeyValue('Connection', '${o['mode'] ?? ''}'.toUpperCase()),
              if (o['isup_ip'] is String) HikKeyValue('Calls from', '${o['isup_ip']}'),
              if (o['valid_punches'] != null) HikKeyValue('Valid punches (recognised)', '${o['valid_punches']}'),
              if (o['total_punches'] != null) HikKeyValue('All punches (unknown too)', '${o['total_punches']}'),
              for (final e in cap.entries)
                if (!e.key.endsWith('_max') && e.value != null)
                  HikKeyValue(
                    hikLabel(e.key),
                    cap['${e.key}_max'] == null ? '${e.value}' : '${e.value} of ${cap['${e.key}_max']}',
                  ),
            ],
          ),
          if (now.isNotEmpty)
            HikSection(
              title: 'The terminal now',
              hint: 'Door, lock, sensor, tamper, power.',
              children: [
                for (final e in now.entries)
                  if (e.key != 'raw') HikKeyValue(hikLabel(e.key), _flat(e.value)),
              ],
            ),
          HikSection(
            title: 'Changes waiting (${waiting.length})',
            hint: 'Changes for a terminal that was away. They run by themselves when it is back.',
            trailing: waiting.isEmpty
                ? null
                : TextButton(
                    onPressed: () async {
                      await hikRun(
                        context,
                        () => HikService.dev(id, 'hik_commands', [], {'run': true}),
                        done: 'Tried again.',
                      );
                      await reload();
                    },
                    child: const Text('Run again'),
                  ),
            children: [
              if (cmds.isEmpty) Text('Nothing waiting.', style: KormiType.caption(color: KormiColors.inkMuted)),
              for (final c in cmds.take(15))
                HikKeyValue(
                  '${c['action']} ${c['person']}',
                  '${c['state']}${'${c['result']}'.isEmpty ? '' : ': ${c['result']}'}',
                ),
            ],
          ),
          HikSection(
            title: 'Do now',
            children: [
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  _act(
                    context,
                    Icons.sync_rounded,
                    'Download today',
                    () => HikService.dev(id, 'action_download_attendance', [], {'download_mode': 'today'}),
                    'Punches of today downloaded.',
                  ),
                  _act(
                    context,
                    Icons.date_range_rounded,
                    'This week',
                    () => HikService.dev(id, 'action_download_attendance', [], {'download_mode': 'weekly'}),
                    'Punches of this week downloaded.',
                  ),
                  _act(
                    context,
                    Icons.calendar_month_rounded,
                    'This month',
                    () => HikService.dev(id, 'action_download_attendance', [], {'download_mode': 'current_month'}),
                    'Punches of this month downloaded.',
                  ),
                  _act(
                    context,
                    Icons.schedule_rounded,
                    'Set the clock now',
                    () => HikService.dev(id, 'action_set_timezone'),
                    'Clock and time zone set.',
                  ),
                  _act(
                    context,
                    Icons.wifi_tethering_rounded,
                    'Test connection',
                    () => HikService.dev(id, 'action_test_connection'),
                    'Connection tested.',
                  ),
                  _act(
                    context,
                    Icons.notifications_active_outlined,
                    'Send a test alert',
                    () => HikService.dev(id, 'hik_test_alert'),
                    'Test alert sent.',
                  ),
                  _act(context, Icons.edit_outlined, 'Name on the terminal', () async {
                    final r = await hikAsk(
                      context,
                      'Name shown on the terminal',
                      fields: [HikAskField('n', 'Name', initial: name)],
                    );
                    if (r == null || r['n']!.isEmpty) return null;
                    return HikService.dev(id, 'hik_rename_on_device', [r['n']]);
                  }, 'Name changed on the terminal.'),
                  _act(
                    context,
                    Icons.restart_alt_rounded,
                    'Restart',
                    () => HikService.dev(id, 'hik_restart'),
                    'The terminal restarts (about a minute).',
                    confirm: 'The terminal restarts and is away for about a minute.',
                  ),
                ],
              ),
            ],
          ),
        ]);
      },
    );
  }
}

Widget _act(
  BuildContext context,
  IconData icon,
  String label,
  Future<dynamic> Function() job,
  String done, {
  String? confirm,
}) {
  return OutlinedButton.icon(
    icon: Icon(icon, size: 18),
    label: Text(label),
    onPressed: () async {
      if (confirm != null && !await hikConfirm(context, '$label?', confirm, ok: label)) return;
      if (!context.mounted) return;
      await hikRun(context, job, done: done);
    },
  );
}

// ------------------------------------------------------------------ punches and the terminal's own events
class _Punches extends StatefulWidget {
  const _Punches({required this.id});
  final int id;
  @override
  State<_Punches> createState() => _PunchesState();
}

class _PunchesState extends State<_Punches> {
  String _from = _day(-7);
  String _to = _day(0);
  String _result = '';
  String _person = '';
  bool _events = false;
  int _kind = 0;
  int _n = 0;

  static String _day(int add) {
    final d = DateTime.now().add(Duration(days: add));
    return '${d.year}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 0),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              SegmentedButton<bool>(
                segments: const [
                  ButtonSegment(value: false, label: Text('Punches')),
                  ButtonSegment(value: true, label: Text('Terminal events')),
                ],
                selected: {_events},
                showSelectedIcon: false,
                onSelectionChanged: (s) => setState(() {
                  _events = s.first;
                  _n++;
                }),
              ),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                runSpacing: 4,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  ActionChip(
                    avatar: const Icon(Icons.event_rounded, size: 16),
                    label: Text('From $_from'),
                    onPressed: () async {
                      final d = await hikPickDate(context, initial: _from);
                      if (d != null) {
                        setState(() {
                          _from = d;
                          _n++;
                        });
                      }
                    },
                  ),
                  ActionChip(
                    avatar: const Icon(Icons.event_rounded, size: 16),
                    label: Text('To $_to'),
                    onPressed: () async {
                      final d = await hikPickDate(context, initial: _to);
                      if (d != null) {
                        setState(() {
                          _to = d;
                          _n++;
                        });
                      }
                    },
                  ),
                  if (!_events)
                    DropdownButton<String>(
                      value: _result,
                      items: const [
                        DropdownMenuItem(value: '', child: Text('Every result')),
                        DropdownMenuItem(value: 'saved', child: Text('Saved')),
                        DropdownMenuItem(value: 'again', child: Text('Already in')),
                        DropdownMenuItem(value: 'repeat', child: Text('Repeat ignored')),
                        DropdownMenuItem(value: 'unknown', child: Text('No employee')),
                      ],
                      onChanged: (v) => setState(() {
                        _result = v ?? '';
                        _n++;
                      }),
                    )
                  else
                    DropdownButton<int>(
                      value: _kind,
                      items: const [
                        DropdownMenuItem(value: 0, child: Text('Everything')),
                        DropdownMenuItem(value: 5, child: Text('Punches and door')),
                        DropdownMenuItem(value: 1, child: Text('Alarms')),
                        DropdownMenuItem(value: 2, child: Text('Problems')),
                        DropdownMenuItem(value: 3, child: Text('Operations')),
                      ],
                      onChanged: (v) => setState(() {
                        _kind = v ?? 0;
                        _n++;
                      }),
                    ),
                  SizedBox(
                    width: 150,
                    child: TextField(
                      decoration: const InputDecoration(isDense: true, hintText: 'Person ID'),
                      onSubmitted: (v) => setState(() {
                        _person = v.trim();
                        _n++;
                      }),
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
        Expanded(
          child: HikLoader<dynamic>(
            key: ValueKey(_n),
            load: () => _events
                ? HikService.dev(widget.id, 'hik_search_events', [_from, _to, _kind, _person])
                : HikService.dev(widget.id, 'hik_punch_log', [], {
                    'date_from': _from,
                    'date_to': _to,
                    if (_result.isNotEmpty) 'result': _result,
                    if (_person.isNotEmpty) 'employee_no': _person,
                  }),
            refreshEvery: _events ? null : const Duration(seconds: 10),
            builder: (context, v, reload) {
              final rows = _events ? HikService.rows(v) : HikService.rows(v is Map ? v['rows'] : v);
              if (rows.isEmpty) {
                return const KormiEmpty(
                  icon: Icons.fingerprint_rounded,
                  title: 'Nothing found',
                  body: 'Choose other dates or another filter.',
                );
              }
              return RefreshIndicator(
                onRefresh: reload,
                child: ListView.separated(
                  padding: const EdgeInsets.all(16),
                  itemCount: rows.length,
                  separatorBuilder: (_, _) => const Divider(height: 1),
                  itemBuilder: (context, i) {
                    final r = rows[i];
                    if (_events) {
                      final t = DateTime.fromMillisecondsSinceEpoch(((r['epoch'] ?? 0) as num).toInt() * 1000);
                      return ListTile(
                        dense: true,
                        leading: Icon(
                          r['alert'] == true
                              ? Icons.warning_amber_rounded
                              : (r['punch'] == true ? Icons.fingerprint_rounded : Icons.info_outline_rounded),
                          color: r['alert'] == true ? KormiColors.danger : KormiColors.brand,
                        ),
                        title: Text('${r['label'] ?? r['kind']}'),
                        subtitle: Text(
                          '${t.toString().substring(0, 19)}  ${r['employee_no'] ?? ''} ${r['name'] ?? ''}',
                        ),
                      );
                    }
                    final res = '${r['result']}';
                    final tone = res == 'saved'
                        ? KormiColors.success
                        : (res == 'unknown' || res == 'failed' ? KormiColors.danger : KormiColors.warning);
                    return ListTile(
                      dense: true,
                      leading: Icon(Icons.circle, size: 12, color: tone),
                      title: Text(
                        '${r['employee']}'.isEmpty
                            ? 'ID ${r['employee_no']}'
                            : '${r['employee']} (${r['employee_no']})',
                      ),
                      subtitle: Text(
                        '${r['time']}  ·  ${r['direction']}  ·  ${r['method']}  ·  ${r['came_by']}\n${r['result_text']}${'${r['note']}'.isEmpty ? '' : ': ${r['note']}'}',
                      ),
                      isThreeLine: true,
                    );
                  },
                ),
              );
            },
          ),
        ),
      ],
    );
  }
}

// ------------------------------------------------------------------ time and check-in
class _TimeTab extends StatelessWidget {
  const _TimeTab({required this.id});
  final int id;
  @override
  Widget build(BuildContext context) {
    return HikLoader<Map<String, dynamic>>(
      load: () => HikService.map(HikService.dev(id, 'hik_time_and_mode')),
      builder: (context, t, reload) {
        final modes = t['modes'] is Map ? Map<String, dynamic>.from(t['modes'] as Map) : <String, dynamic>{};
        final ci = t['check_in'] is Map ? Map<String, dynamic>.from(t['check_in'] as Map) : <String, dynamic>{};
        final ntp = t['ntp'] is Map ? Map<String, dynamic>.from(t['ntp'] as Map) : <String, dynamic>{};
        final clock = t['clock'] is Map ? Map<String, dynamic>.from(t['clock'] as Map) : <String, dynamic>{};
        return _pad(onRefresh: reload, [
          HikSection(
            title: 'Check-in keys on the terminal',
            hint: 'How people tell the terminal In or Out.',
            children: [
              for (final m in modes.entries)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  dense: true,
                  leading: Icon(
                    ci['mode'] == m.key ? Icons.radio_button_checked_rounded : Icons.radio_button_off_rounded,
                    color: ci['mode'] == m.key ? KormiColors.brand : KormiColors.inkFaint,
                  ),
                  title: Text('${m.value}'),
                  onTap: () async {
                    await hikRun(
                      context,
                      () => HikService.dev(id, 'hik_set_check_in_mode', [m.key]),
                      done: 'Check-in mode changed.',
                    );
                    await reload();
                  },
                ),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: const Text('The person must choose In or Out'),
                value: ci['required'] == true,
                onChanged: ci['mode'] == null
                    ? null
                    : (v) async {
                        await hikRun(
                          context,
                          () => HikService.dev(id, 'hik_set_check_in_mode', [ci['mode'], v]),
                          done: 'Changed.',
                        );
                        await reload();
                      },
              ),
            ],
          ),
          HikSection(
            title: 'Clock',
            children: [
              HikKeyValue('Time on the terminal', '${clock['local_time'] ?? ''}'),
              HikKeyValue('Time zone', '${clock['time_zone'] ?? ''}'),
              HikKeyValue('Time comes from', '${t['sync_method'] ?? ''}'),
              HikKeyValue('In / Out of punches (${HikService.system})', '${t['module_mode'] ?? ''}'),
              const SizedBox(height: 8),
              KormiButton(
                label: 'Set the clock from ${HikService.system} now',
                icon: Icons.schedule_rounded,
                kind: KormiButtonKind.secondary,
                onPressed: () async {
                  await hikRun(context, () => HikService.dev(id, 'action_set_timezone'), done: 'Clock set.');
                  await reload();
                },
              ),
            ],
          ),
          HikSection(
            title: 'Time server (NTP)',
            children: [
              HikKeyValue('Server', '${ntp['host'] ?? ''}'),
              HikKeyValue('Every (minutes)', '${ntp['interval_minutes'] ?? ntp['interval'] ?? ''}'),
              const SizedBox(height: 8),
              KormiButton(
                label: 'Change the time server',
                icon: Icons.dns_outlined,
                kind: KormiButtonKind.secondary,
                onPressed: () async {
                  final r = await hikAsk(
                    context,
                    'Time server',
                    fields: [
                      HikAskField('host', 'Server', initial: '${ntp['host'] ?? 'pool.ntp.org'}'),
                      HikAskField('port', 'Port', initial: '${ntp['port'] ?? 123}', number: true),
                      HikAskField(
                        'every',
                        'Every (minutes)',
                        initial: '${ntp['interval_minutes'] ?? 60}',
                        number: true,
                      ),
                    ],
                  );
                  if (r == null || !context.mounted) return;
                  await hikRun(
                    context,
                    () => HikService.dev(id, 'hik_set_ntp', [
                      r['host'],
                      int.tryParse(r['port']!) ?? 123,
                      int.tryParse(r['every']!) ?? 60,
                    ]),
                    done: 'Time server saved.',
                  );
                  await reload();
                },
              ),
            ],
          ),
          if (HikService.current?.has('device_fields') == true) _DeviceFields(id: id),
        ]);
      },
    );
  }
}

/// The terminal's own settings record: In / Out of the readers, repeat window, attendance mode, auto departments.
class _DeviceFields extends StatelessWidget {
  const _DeviceFields({required this.id});
  final int id;
  static const _f = ['attendance_mode', 'reader1_direction', 'reader2_direction', 'duplicate_threshold'];
  @override
  Widget build(BuildContext context) {
    return HikLoader<Map<String, dynamic>>(
      load: () async {
        final meta = await HikService.map(
          HikService.devs('fields_get', [], {
            'attributes': ['type', 'string', 'selection'],
          }),
        );
        final have = _f.where(meta.containsKey).toList();
        final rows = HikService.rows(
          await HikService.devs('read', [
            [id],
            have,
          ]),
        );
        return {'meta': meta, 'row': rows.isEmpty ? <String, dynamic>{} : rows.first, 'have': have};
      },
      builder: (context, d, reload) {
        final meta = d['meta'] as Map<String, dynamic>;
        final row = d['row'] as Map<String, dynamic>;
        final have = (d['have'] as List).cast<String>();
        if (have.isEmpty) return const SizedBox.shrink();
        return HikSection(
          title: 'Entry and exit',
          hint: 'How punches become In or Out, per reader; repeats ignored within the seconds below.',
          children: [
            for (final f in have)
              if (meta[f]['type'] == 'selection')
                DropdownButtonFormField<String>(
                  initialValue: row[f] is String ? row[f] as String : null,
                  isExpanded: true,
                  decoration: InputDecoration(labelText: '${meta[f]['string']}'),
                  items: [
                    for (final o in (meta[f]['selection'] as List))
                      DropdownMenuItem(
                        value: '${(o as List)[0]}',
                        child: Text('${o[1]}', overflow: TextOverflow.ellipsis),
                      ),
                  ],
                  onChanged: (v) => hikRun(
                    context,
                    () => HikService.devs('write', [
                      [id],
                      {f: v},
                    ]),
                    done: 'Saved.',
                  ),
                )
              else
                TextFormField(
                  initialValue: '${row[f] ?? ''}',
                  keyboardType: TextInputType.number,
                  decoration: InputDecoration(labelText: '${meta[f]['string']}'),
                  onFieldSubmitted: (v) => hikRun(
                    context,
                    () => HikService.devs('write', [
                      [id],
                      {f: int.tryParse(v) ?? 0},
                    ]),
                    done: 'Saved.',
                  ),
                ),
          ],
        );
      },
    );
  }
}

// ------------------------------------------------------------------ departments
class _Departments extends StatelessWidget {
  const _Departments({required this.id});
  final int id;
  @override
  Widget build(BuildContext context) {
    return HikLoader<dynamic>(
      load: () => HikService.dev(id, 'hik_departments'),
      builder: (context, v, reload) {
        final rows = HikService.rows(v);
        return _pad(onRefresh: reload, [
          HikSection(
            title: 'Departments on the terminal (${rows.length})',
            trailing: IconButton(
              tooltip: 'Add',
              icon: const Icon(Icons.add_rounded),
              onPressed: () async {
                final r = await hikAsk(
                  context,
                  'New department',
                  fields: const [HikAskField('n', 'Name (up to 32 letters)')],
                );
                if (r == null || r['n']!.isEmpty || !context.mounted) return;
                await hikRun(
                  context,
                  () => HikService.dev(id, 'hik_department_save', [r['n']]),
                  done: 'Department added.',
                );
                await reload();
              },
            ),
            children: [
              if (rows.isEmpty) Text('None yet.', style: KormiType.caption(color: KormiColors.inkMuted)),
              for (final g in rows)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  dense: true,
                  leading: const Icon(Icons.apartment_rounded, color: KormiColors.brand),
                  title: Text('${g['name']}'),
                  trailing: PopupMenuButton<String>(
                    onSelected: (a) async {
                      if (a == 'rename') {
                        final r = await hikAsk(
                          context,
                          'Rename department',
                          fields: [HikAskField('n', 'Name', initial: '${g['name']}')],
                        );
                        if (r == null || r['n']!.isEmpty || !context.mounted) return;
                        await hikRun(
                          context,
                          () => HikService.dev(id, 'hik_department_save', [r['n'], g['id']]),
                          done: 'Renamed.',
                        );
                      } else {
                        if (!await hikConfirm(
                          context,
                          'Delete ${g['name']}?',
                          'People in it stay on the terminal, without a department.',
                          ok: 'Delete',
                          danger: true,
                        )) {
                          return;
                        }
                        if (!context.mounted) return;
                        await hikRun(
                          context,
                          () => HikService.dev(id, 'hik_department_delete', [g['id']]),
                          done: 'Deleted.',
                        );
                      }
                      await reload();
                    },
                    itemBuilder: (_) => const [
                      PopupMenuItem(value: 'rename', child: Text('Rename')),
                      PopupMenuItem(value: 'delete', child: Text('Delete')),
                    ],
                  ),
                ),
            ],
          ),
          HikSection(
            title: 'Match with ${HikService.system}',
            hint: 'Creates the company\'s departments on the terminal and puts each linked person in theirs.',
            children: [
              KormiButton(
                label: 'Match departments',
                icon: Icons.merge_type_rounded,
                kind: KormiButtonKind.secondary,
                onPressed: () async {
                  final r = await hikRun(context, () => HikService.dev(id, 'hik_match_departments'));
                  if (r is Map && context.mounted)
                    hikSnack(context, '${r['created']} created, ${r['placed']} people placed.');
                  await reload();
                },
              ),
            ],
          ),
        ]);
      },
    );
  }
}

// ------------------------------------------------------------------ network
class _Network extends StatelessWidget {
  const _Network({required this.id});
  final int id;
  @override
  Widget build(BuildContext context) {
    return HikLoader<Map<String, dynamic>>(
      load: () => HikService.map(HikService.dev(id, 'hik_network')),
      builder: (context, n, reload) {
        final nics = HikService.rows(n['interfaces']);
        final wifi = n['wifi'] is Map ? Map<String, dynamic>.from(n['wifi'] as Map) : <String, dynamic>{};
        final services = n['services'] is Map ? Map<String, dynamic>.from(n['services'] as Map) : <String, dynamic>{};
        const warn =
            'A wrong address can cut the terminal off the network. Over ISUP it calls back by itself after the change.';
        return _pad(onRefresh: reload, [
          for (final nic in nics)
            HikSection(
              title: nic['wifi'] == true || nic['id'] == 2 ? 'Wi-Fi card' : 'Cable card',
              children: [
                HikMapEditor(
                  data: Map<String, dynamic>.from(nic)..remove('id'),
                  readOnly: const {'mac', 'type', 'ssid', 'security', 'wifi', 'speed', 'duplex', 'auto_negotiation'},
                  skip: const {'wifi', 'speed', 'duplex', 'auto_negotiation'},
                  labels: const {
                    'dhcp': 'Get the address automatically (DHCP)',
                    'ip': 'IP address',
                    'mask': 'Subnet mask',
                    'gateway': 'Gateway',
                    'dns1': 'DNS 1',
                    'dns2': 'DNS 2',
                    'dns_enabled': 'DNS automatically',
                    'mac': 'MAC address (fixed)',
                  },
                  confirm: warn,
                  onSave: (c) async {
                    await hikRun(
                      context,
                      () => HikService.dev(id, 'hik_set_ipv4', [nic['id'], c]),
                      done: 'Network card changed.',
                    );
                    await reload();
                  },
                ),
              ],
            ),
          HikSection(
            title: 'Wi-Fi',
            hint: wifi.isEmpty
                ? 'This terminal has no Wi-Fi.'
                : 'Now: ${wifi['ssid'] ?? ''} (${wifi['status'] ?? ''}) ${wifi['ip'] ?? ''}',
            children: [
              KormiButton(
                label: 'Find Wi-Fi networks',
                icon: Icons.wifi_find_rounded,
                kind: KormiButtonKind.secondary,
                onPressed: () async {
                  final list = await hikRun(
                    context,
                    () => HikService.dev(id, 'hik_wifi_scan'),
                    working: 'The terminal is looking for networks…',
                  );
                  if (list == null || !context.mounted) return;
                  final nets = HikService.rows(list);
                  final pick = await showModalBottomSheet<Map<String, dynamic>>(
                    context: context,
                    builder: (c) => ListView(
                      children: [
                        for (final w in nets)
                          ListTile(
                            leading: Icon(w['connected'] == true ? Icons.wifi_rounded : Icons.wifi_2_bar_rounded),
                            title: Text('${w['ssid']}'),
                            subtitle: Text('Signal ${w['signal']}  ·  ${w['security']}'),
                            onTap: () => Navigator.pop(c, w),
                          ),
                      ],
                    ),
                  );
                  if (pick == null || !context.mounted) return;
                  final r = await hikAsk(
                    context,
                    'Join ${pick['ssid']}',
                    body: warn,
                    fields: const [HikAskField('pw', 'Wi-Fi password', secret: true)],
                    ok: 'Join',
                  );
                  if (r == null || !context.mounted) return;
                  await hikRun(
                    context,
                    () => HikService.dev(id, 'hik_set_wifi', [
                      pick['ssid'],
                      r['pw'],
                      '${pick['security'] ?? 'WPA2-personal'}',
                    ]),
                    done: 'The terminal joins ${pick['ssid']}.',
                  );
                  await reload();
                },
              ),
            ],
          ),
          if (services.isNotEmpty)
            HikSection(
              title: 'Services (HTTP, HTTPS, SSH)',
              children: [
                for (final p in HikService.rows(services['ports']))
                  SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    title: Text('${p['protocol']} port ${p['port']}'),
                    value: p['enabled'] == true,
                    onChanged: (v) async {
                      if (!await hikConfirm(context, 'Change ${p['protocol']}?', warn, ok: 'Change')) return;
                      if (!context.mounted) return;
                      await hikRun(
                        context,
                        () => HikService.dev(id, 'hik_set_services', [
                          {
                            'ports': [
                              {...p, 'enabled': v},
                            ],
                          },
                        ]),
                        done: 'Saved.',
                      );
                      await reload();
                    },
                  ),
                if (services['ssh'] is bool)
                  SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    title: const Text('SSH'),
                    value: services['ssh'] == true,
                    onChanged: (v) async {
                      await hikRun(
                        context,
                        () => HikService.dev(id, 'hik_set_services', [
                          {'ssh': v},
                        ]),
                        done: 'Saved.',
                      );
                      await reload();
                    },
                  ),
              ],
            ),
        ]);
      },
    );
  }
}

// ------------------------------------------------------------------ security, privacy, language, password
class _Security extends StatelessWidget {
  const _Security({required this.id});
  final int id;
  @override
  Widget build(BuildContext context) {
    return HikLoader<List<dynamic>>(
      load: () => Future.wait([
        HikService.dev(id, 'hik_security'),
        HikService.dev(id, 'hik_acs_switches').catchError((_) => <dynamic>[]),
        HikService.dev(id, 'hik_language').catchError((_) => <String, dynamic>{}),
      ]),
      builder: (context, d, reload) {
        final sec = d[0] is Map ? Map<String, dynamic>.from(d[0] as Map) : <String, dynamic>{};
        final sw = HikService.rows(d[1]);
        final lang = d[2] is Map ? Map<String, dynamic>.from(d[2] as Map) : <String, dynamic>{};
        final options = lang['options'] is List ? (lang['options'] as List).map((e) => '$e').toList() : <String>[];
        return _pad(onRefresh: reload, [
          HikSection(
            title: 'Security',
            hint: 'Fingerprint level, alarm after failed tries, tamper, PIN mode, screen off.',
            children: [
              HikMapEditor(
                data: {...sec}..remove('accounts'),
                skip: const {'levels'},
                confirm: 'The terminal\'s security changes for everyone.',
                labels: const {
                  'reader': 'Reader',
                  'fp_level': 'Fingerprint level',
                  'default_verify': 'Default way to verify',
                  'fail_alarm': 'Alarm after failed tries',
                  'max_fails': 'Failed tries before the alarm (1-10)',
                  'tamper': 'Tamper alarm',
                  'pin_mode': 'PINs are set',
                  'screen': 'Screen',
                  'enabled': 'Screen off when idle',
                  'seconds': 'Screen off after (seconds)',
                },
                choices: {
                  'default_verify': hikVerifyModes,
                  'pin_mode': const {
                    'platform': 'By the admin (here or in the app)',
                    'local': 'By each person on the terminal',
                  },
                  if (sec['reader'] is Map &&
                      (sec['reader'] as Map)['levels'] is List &&
                      ((sec['reader'] as Map)['levels'] as List).isNotEmpty)
                    'fp_level': {
                      for (final l in ((sec['reader'] as Map)['levels'] as List).whereType<Map>())
                        '${l['value']}': '${l['label']}',
                    },
                },
                onSave: (c) async {
                  await hikRun(context, () => HikService.dev(id, 'hik_set_security', [c]), done: 'Security changed.');
                  await reload();
                },
              ),
            ],
          ),
          if (sw.isNotEmpty)
            HikSection(
              title: 'Privacy and screen',
              hint: 'What the terminal shows and keeps.',
              children: [
                for (final s in sw)
                  SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    title: Text('${s['label']}'),
                    value: s['on'] == true,
                    onChanged: (v) async {
                      await hikRun(
                        context,
                        () => HikService.dev(id, 'hik_set_acs_switches', [
                          {s['key']: v},
                        ]),
                        done: 'Saved.',
                      );
                      await reload();
                    },
                  ),
              ],
            ),
          if (options.isNotEmpty)
            HikSection(
              title: 'Language of the terminal',
              children: [
                DropdownButtonFormField<String>(
                  initialValue: options.contains(lang['language']) ? '${lang['language']}' : null,
                  isExpanded: true,
                  items: [for (final o in options) DropdownMenuItem(value: o, child: Text(o))],
                  onChanged: (v) async {
                    final r = await hikRun(
                      context,
                      () => HikService.dev(id, 'hik_set_language', [v]),
                      done: 'Language changed.',
                    );
                    if (r is Map &&
                        r['reboot_required'] == true &&
                        context.mounted &&
                        await hikConfirm(
                          context,
                          'Restart the terminal?',
                          'The new language shows after a restart (about a minute).',
                          ok: 'Restart',
                        )) {
                      if (context.mounted)
                        await hikRun(context, () => HikService.dev(id, 'hik_restart'), done: 'Restarting.');
                    }
                  },
                ),
              ],
            ),
          HikSection(
            title: 'The terminal\'s admin password',
            hint: 'Typed and sent once; never kept in the app.',
            children: [
              KormiButton(
                label: 'Change the admin password',
                icon: Icons.password_rounded,
                kind: KormiButtonKind.secondary,
                onPressed: () async {
                  final r = await hikAsk(
                    context,
                    'Admin password',
                    fields: const [
                      HikAskField('cur', 'Current password', secret: true),
                      HikAskField('new', 'New password', secret: true),
                      HikAskField('again', 'New password again', secret: true),
                    ],
                  );
                  if (r == null || !context.mounted) return;
                  if (r['new'] != r['again'] || r['new']!.length < 8) {
                    hikSnack(context, 'The new passwords differ or are shorter than 8 characters.', error: true);
                    return;
                  }
                  await hikRun(
                    context,
                    () => HikService.dev(id, 'hik_set_admin_password', [r['cur'], r['new']]),
                    done: 'Password changed.',
                  );
                },
              ),
            ],
          ),
        ]);
      },
    );
  }
}

// ------------------------------------------------------------------ door
class _Door extends StatelessWidget {
  const _Door({required this.id});
  final int id;
  @override
  Widget build(BuildContext context) {
    return HikLoader<Map<String, dynamic>>(
      load: () => HikService.map(HikService.dev(id, 'hik_door')),
      builder: (context, door, reload) => _pad(onRefresh: reload, [
        HikSection(
          title: 'Open the door now',
          children: [
            KormiButton(
              label: 'Open the door',
              icon: Icons.door_front_door_outlined,
              onPressed: () async {
                if (!await hikConfirm(context, 'Open the door?', 'The lock opens for its open time.', ok: 'Open'))
                  return;
                if (context.mounted)
                  await hikRun(context, () => HikService.dev(id, 'action_unlock_door'), done: 'Door opened.');
              },
            ),
          ],
        ),
        HikSection(
          title: 'Door settings',
          hint: 'How long the lock stays open, the sensor and exit button wiring, and the held-open alarm.',
          children: [
            HikMapEditor(
              data: door,
              confirm: 'The door works differently after this.',
              labels: const {
                'name': 'Door name',
                'open_seconds': 'Stays open (seconds)',
                'disabled_open_seconds': 'Stays open for disabled people (seconds)',
                'sensor': 'Door sensor',
                'exit_button': 'Exit button',
                'alarm_after_seconds': 'Alarm when held open after (seconds, 0 = off)',
              },
              choices: const {
                'sensor': {'alwaysClose': 'Normally closed', 'alwaysOpen': 'Normally open'},
                'exit_button': {'alwaysClose': 'Normally closed', 'alwaysOpen': 'Normally open'},
              },
              onSave: (c) async {
                await hikRun(context, () => HikService.dev(id, 'hik_set_door', [c]), done: 'Door settings saved.');
                await reload();
              },
            ),
          ],
        ),
      ]),
    );
  }
}

// ------------------------------------------------------------------ tools
class _Tools extends StatelessWidget {
  const _Tools({required this.id, required this.name});
  final int id;
  final String name;

  Future<void> _backup(BuildContext context) async {
    final people = <dynamic>[];
    var pos = 0;
    final ok = await hikRun(context, () async {
      while (true) {
        final r = await HikService.map(HikService.dev(id, 'hik_backup', [pos, 5, true]));
        final got = (r['people'] as List?) ?? const [];
        people.addAll(got);
        pos = ((r['next'] ?? pos + got.length) as num).toInt();
        if (got.isEmpty || pos >= ((r['total'] ?? 0) as num).toInt()) return true;
      }
    }, working: 'Reading everyone with fingers, cards and faces…');
    if (ok != true || !context.mounted) return;
    final bytes = utf8.encode(
      jsonEncode({
        'format': 'hrtime-hikvision-people',
        'version': 1,
        'device': {'name': name},
        'people': people,
      }),
    );
    final path = await FilePicker.saveFile(
      fileName: 'hikvision_${name.replaceAll(' ', '_')}.json',
      bytes: Uint8List.fromList(bytes),
      mimeType: 'application/json',
    );
    if (context.mounted) hikSnack(context, path == null ? 'Not saved.' : '${people.length} people saved to the file.');
  }

  Future<void> _restore(BuildContext context) async {
    final f = await FilePicker.pickFile(type: FileType.custom, allowedExtensions: ['json']);
    if (f == null) return;
    final data = await f.readAsBytes();
    if (!context.mounted) return;
    final people = (jsonDecode(utf8.decode(data))['people'] as List?) ?? const [];
    if (!await hikConfirm(
      context,
      'Restore ${people.length} people?',
      'They are put on $name with their fingers, cards and faces. Nobody is removed.',
      ok: 'Restore',
    )) {
      return;
    }
    if (!context.mounted) return;
    await hikRun(
      context,
      () async {
        for (var i = 0; i < people.length; i += 5) {
          await HikService.dev(id, 'hik_restore', [people.sublist(i, i + 5 > people.length ? people.length : i + 5)]);
        }
      },
      done: '${people.length} people restored.',
      working: 'Putting people on the terminal…',
    );
  }

  Future<void> _csv(BuildContext context) async {
    final f = await FilePicker.pickFile(type: FileType.custom, allowedExtensions: ['csv', 'txt']);
    if (f == null) return;
    final data = await f.readAsBytes();
    if (!context.mounted) return;
    final check = hikCheckCsv(utf8.decode(data));
    if (!context.mounted) return;
    final go = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: Text('${check.people.length} people ready'),
        content: SingleChildScrollView(
          child: Text(
            check.problems.isEmpty
                ? 'Every line is fine.'
                : 'These lines are left out:\n\n${check.problems.join('\n')}',
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
          TextButton(
            onPressed: check.people.isEmpty ? null : () => Navigator.pop(c, true),
            child: const Text('Put them on'),
          ),
        ],
      ),
    );
    if (go != true || !context.mounted) return;
    await hikRun(
      context,
      () async {
        for (var i = 0; i < check.people.length; i += 10) {
          await HikService.dev(id, 'hik_import_people', [
            check.people.sublist(i, i + 10 > check.people.length ? check.people.length : i + 10),
          ]);
        }
      },
      done: '${check.people.length} people put on $name.',
      working: 'Putting people on the terminal…',
    );
  }

  @override
  Widget build(BuildContext context) {
    return _pad([
      HikSection(
        title: 'Several terminals',
        hint: 'Copy or move people: open People, tick them, then Copy / move.',
        children: [
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              OutlinedButton.icon(
                icon: const Icon(Icons.save_alt_rounded, size: 18),
                label: const Text('Backup to a file'),
                onPressed: () => _backup(context),
              ),
              OutlinedButton.icon(
                icon: const Icon(Icons.restore_rounded, size: 18),
                label: const Text('Restore from a file'),
                onPressed: () => _restore(context),
              ),
              OutlinedButton.icon(
                icon: const Icon(Icons.table_view_rounded, size: 18),
                label: const Text('People from a CSV file'),
                onPressed: () => _csv(context),
              ),
              _act(
                context,
                Icons.group_add_outlined,
                'Send all employees',
                () => HikService.dev(id, 'action_sync_users_to_device'),
                'Employees sent.',
                confirm: 'Every employee with a Device User ID is put on $name.',
              ),
              _act(
                context,
                Icons.person_search_outlined,
                'Employees from the terminal',
                () => HikService.dev(id, 'action_import_employees_from_device'),
                'Employees made for the people on the terminal.',
                confirm: 'An employee is created for each person on $name that has none.',
              ),
            ],
          ),
        ],
      ),
      HikSection(
        title: 'Push and ISUP',
        hint: 'Push: the terminal sends each punch to the server as it happens.',
        children: [
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              _act(
                context,
                Icons.cloud_upload_outlined,
                'Set up push',
                () => HikService.dev(id, 'action_configure_push'),
                'Push set up on the terminal.',
              ),
              _act(
                context,
                Icons.fact_check_outlined,
                'Check push',
                () => HikService.dev(id, 'action_check_push_config'),
                'Push checked.',
              ),
              _act(
                context,
                Icons.lan_outlined,
                'Check server ports',
                () => HikService.dev(id, 'action_check_server_ports'),
                'Ports checked.',
              ),
              OutlinedButton.icon(
                icon: const Icon(Icons.settings_input_antenna_rounded, size: 18),
                label: const Text('ISUP page of the terminal'),
                onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => _IsupPage(id: id))),
              ),
            ],
          ),
        ],
      ),
      HikSection(
        title: 'The log',
        hint: 'Clear and Reset ask for the terminal\'s admin password; a wrong one changes nothing.',
        children: [
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              OutlinedButton.icon(
                icon: const Icon(Icons.delete_sweep_outlined, size: 18),
                label: const Text('Clear the whole log'),
                onPressed: () async {
                  final pw = await hikAskPassword(
                    context,
                    'Every event on the terminal goes (new punches are downloaded first).',
                  );
                  if (pw == null || !context.mounted) return;
                  final r = await hikRun(
                    context,
                    () => HikService.dev(id, 'hik_clear_log', [pw]),
                    working: 'Clearing the log…',
                  );
                  if (r is Map && context.mounted)
                    hikSnack(context, 'Cleared: ${r['before']} events before, ${r['after']} left.');
                },
              ),
              OutlinedButton.icon(
                style: OutlinedButton.styleFrom(foregroundColor: KormiColors.danger),
                icon: const Icon(Icons.restart_alt_rounded, size: 18),
                label: const Text('Reset (people and log)'),
                onPressed: () async {
                  if (!await hikConfirm(
                    context,
                    'Reset $name?',
                    'Every person and the whole log are removed from the terminal. Its settings stay.',
                    ok: 'Reset',
                    danger: true,
                  )) {
                    return;
                  }
                  if (!context.mounted) return;
                  final pw = await hikAskPassword(context, 'Everyone and the log go.');
                  if (pw == null || !context.mounted) return;
                  await hikRun(
                    context,
                    () => HikService.dev(id, 'hik_reset', [pw]),
                    done: 'The terminal was reset.',
                    working: 'Resetting…',
                  );
                },
              ),
            ],
          ),
        ],
      ),
    ]);
  }
}

class _IsupPage extends StatelessWidget {
  const _IsupPage({required this.id});
  final int id;
  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('ISUP page of the terminal')),
    body: HikLoader<Map<String, dynamic>>(
      load: () => HikService.map(HikService.dev(id, 'hik_isup_page')),
      builder: (context, p, reload) => _pad([
        HikSection(
          title: 'What the terminal has',
          hint: 'Written on the terminal: it then calls this server. Leave the key empty to keep the one it has.',
          children: [
            HikMapEditor(
              data: {...p}
                ..remove('key')
                ..remove('raw'),
              readOnly: const {'registered', 'has_key', 'version'},
              confirm: 'The terminal calls the new server; a wrong value cuts it off until fixed on the terminal.',
              onSave: (c) async {
                final all = {...p, ...c};
                String? key;
                if (context.mounted) {
                  final r = await hikAsk(
                    context,
                    'New key (optional)',
                    fields: const [HikAskField('k', 'Encryption key, 8-16 characters', secret: true)],
                    ok: 'Write',
                  );
                  if (r == null) return;
                  key = r['k']!.isEmpty ? null : r['k'];
                }
                if (!context.mounted) return;
                await hikRun(
                  context,
                  () => HikService.dev(
                    id,
                    'hik_set_isup_page',
                    [all['host'], all['port'], all['device_id']],
                    {'key': key, 'enabled': all['enabled'] ?? true},
                  ),
                  done: 'ISUP page written.',
                );
                await reload();
              },
            ),
          ],
        ),
      ]),
    ),
  );
}

/// A CSV of people, checked line by line before anything is sent: IDs, names, real dates, roles, the same ID twice.
class HikCsvCheck {
  HikCsvCheck(this.people, this.problems);
  final List<Map<String, dynamic>> people;
  final List<String> problems;
}

HikCsvCheck hikCheckCsv(String text) {
  final lines = const LineSplitter().convert(text).where((l) => l.trim().isNotEmpty).toList();
  final people = <Map<String, dynamic>>[];
  final problems = <String>[];
  if (lines.isEmpty) return HikCsvCheck(people, ['The file is empty.']);
  final head = lines.first.split(',').map((h) => h.trim().toLowerCase()).toList();
  int col(String n) => head.indexWhere((h) => h.startsWith(n));
  final cId = col('id'),
      cName = col('name'),
      cCards = col('card'),
      cDept = col('dep'),
      cRole = col('role'),
      cValid = col('valid');
  if (cId < 0)
    return HikCsvCheck(people, ['The first line needs an "ID" column (ID,Name,Cards,Department,Role,Valid until).']);
  final seen = <String>{};
  for (var i = 1; i < lines.length; i++) {
    final c = lines[i].split(',').map((x) => x.trim()).toList();
    String at(int k) => k >= 0 && k < c.length ? c[k] : '';
    final no = at(cId);
    final line = 'Line ${i + 1}';
    if (!RegExp(r'^[0-9A-Za-z]{1,32}$').hasMatch(no)) {
      problems.add('$line: the ID "$no" is not letters and digits.');
      continue;
    }
    if (!seen.add(no)) {
      problems.add('$line: ID $no is in the file twice.');
      continue;
    }
    final role = at(cRole).isEmpty ? 'normal' : at(cRole).toLowerCase();
    if (!{'normal', 'visitor', 'blocklist', 'blacklist'}.contains(role)) {
      problems.add('$line: role "$role" is not normal, visitor or blocklist.');
      continue;
    }
    final valid = at(cValid);
    if (valid.isNotEmpty) {
      final d = DateTime.tryParse(valid);
      if (d == null || '${d.year}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}' != valid) {
        problems.add('$line: "$valid" is not a real date (YYYY-MM-DD).');
        continue;
      }
    }
    final cards = at(cCards).split('|').where((x) => x.isNotEmpty).toList();
    final bad = cards.where((x) => !RegExp(r'^[0-9A-Za-z]{1,20}$').hasMatch(x)).toList();
    if (bad.isNotEmpty) {
      problems.add('$line: card "${bad.first}" is not letters and digits.');
      continue;
    }
    people.add({
      'employee_no': no,
      'name': at(cName).isEmpty ? no : at(cName),
      'cards': cards,
      'department': at(cDept),
      'user_type': role == 'blocklist' || role == 'blacklist' ? 'blackList' : role,
      'valid_end': valid,
    });
  }
  return HikCsvCheck(people, problems);
}
