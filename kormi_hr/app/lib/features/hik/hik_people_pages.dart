import 'dart:convert';

import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';

import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:kormi_hr/core/design/kormi_type.dart';
import 'package:kormi_hr/core/design/kormi_widgets.dart';
import 'hik_hands.dart';
import 'hik_service.dart';
import 'hik_ui.dart';

String _count(dynamic n, String what) => '${n ?? 0} $what${(n ?? 0) == 1 ? '' : 's'}';

bool _isId(dynamic v) => v != null && v != false && '$v'.isNotEmpty;

const hikVerifyModes = {
  '': 'As the terminal decides',
  'cardOrFpOrPw': 'Card, finger or PIN',
  'fp': 'Finger only',
  'card': 'Card only',
  'fpOrCard': 'Finger or card',
  'fpAndCard': 'Finger and card',
  'fpAndPw': 'Finger and PIN',
  'cardAndPw': 'Card and PIN',
  'fpAndCardAndPw': 'Finger, card and PIN',
};

const _roles = {'normal': 'Normal', 'visitor': 'Visitor', 'blackList': 'Blocked'};

/// Ask which terminals (other than [except]); null when cancelled.
Future<List<int>?> hikPickTerminals(BuildContext context, {int? except, String title = 'Which terminals?'}) async {
  final all = HikService.rows(await HikService.devs('hik_health')).where((d) => d['id'] != except).toList();
  if (!context.mounted) return null;
  final chosen = <int>{};
  return showDialog<List<int>>(
    context: context,
    builder: (c) => StatefulBuilder(
      builder: (c, set) => AlertDialog(
        title: Text(title),
        content: SizedBox(
          width: 360,
          child: ListView(
            shrinkWrap: true,
            children: [
              if (all.isEmpty) const Text('There is no other terminal.'),
              for (final d in all)
                CheckboxListTile(
                  value: chosen.contains(d['id']),
                  title: Text('${d['name']}'),
                  subtitle: Text(
                    [
                      d['online'] == true ? 'Online' : 'Away',
                      if ('${d['group'] ?? ''}'.isNotEmpty) '${d['group']}',
                    ].join('  ·  '),
                  ),
                  onChanged: (v) => set(() => v == true ? chosen.add(d['id'] as int) : chosen.remove(d['id'])),
                ),
            ],
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c), child: const Text('Cancel')),
          TextButton(
            onPressed: chosen.isEmpty ? null : () => Navigator.pop(c, chosen.toList()),
            child: const Text('Continue'),
          ),
        ],
      ),
    ),
  );
}

/// Everyone on one terminal: linked or not, role, admin, fingers / cards / face. Link, unlink, create the employee,
/// role, remove, remove everywhere, copy or move ticked people, compare with the company.
class HikTerminalPeople extends StatefulWidget {
  const HikTerminalPeople({super.key, required this.id});
  final int id;
  @override
  State<HikTerminalPeople> createState() => _HikTerminalPeopleState();
}

class _HikTerminalPeopleState extends State<HikTerminalPeople> {
  bool _refresh = true;
  String _search = '';
  String _show = 'all';
  final Set<String> _ticked = {};
  int _n = 0;

  int get id => widget.id;

  Future<void> _again() async => setState(() {
    _refresh = false;
    _n++;
  });

  Future<void> _personMenu(Map<String, dynamic> p, List<Map<String, dynamic>> unlinked) async {
    final no = '${p['employee_no']}';
    final linked = _isId(p['employee_id']);
    final a = await showModalBottomSheet<String>(
      context: context,
      builder: (c) => SafeArea(
        child: ListView(
          shrinkWrap: true,
          children: [
            ListTile(
              title: Text('${p['name']} (ID $no)', style: KormiType.bodyStrong()),
              subtitle: Text(linked ? 'Linked to ${p['employee']}' : 'Not linked to an employee'),
            ),
            if (linked)
              ListTile(
                leading: const Icon(Icons.fingerprint_rounded),
                title: const Text('Fingers, cards, face and access'),
                onTap: () => Navigator.pop(c, 'open'),
              ),
            if (!linked)
              ListTile(
                leading: const Icon(Icons.link_rounded),
                title: const Text('Link to an employee'),
                onTap: () => Navigator.pop(c, 'link'),
              ),
            if (!linked)
              ListTile(
                leading: const Icon(Icons.person_add_alt_rounded),
                title: const Text('Create the employee'),
                onTap: () => Navigator.pop(c, 'create'),
              ),
            if (linked)
              ListTile(
                leading: const Icon(Icons.link_off_rounded),
                title: const Text('Unlink'),
                onTap: () => Navigator.pop(c, 'unlink'),
              ),
            for (final r in _roles.entries)
              if (p['user_type'] != r.key)
                ListTile(
                  leading: const Icon(Icons.badge_outlined),
                  title: Text('Make ${r.value}'),
                  onTap: () => Navigator.pop(c, 'role:${r.key}'),
                ),
            ListTile(
              leading: const Icon(Icons.admin_panel_settings_outlined),
              title: Text(p['admin'] == true ? 'Not a terminal admin' : 'Make terminal admin'),
              onTap: () => Navigator.pop(c, 'admin'),
            ),
            ListTile(
              leading: const Icon(Icons.copy_all_rounded),
              title: const Text('Copy to other terminals'),
              onTap: () => Navigator.pop(c, 'copy'),
            ),
            ListTile(
              leading: const Icon(Icons.person_remove_outlined, color: KormiColors.danger),
              title: const Text('Remove from this terminal'),
              onTap: () => Navigator.pop(c, 'remove'),
            ),
            ListTile(
              leading: const Icon(Icons.delete_forever_outlined, color: KormiColors.danger),
              title: const Text('Remove from every terminal'),
              onTap: () => Navigator.pop(c, 'everywhere'),
            ),
          ],
        ),
      ),
    );
    if (a == null || !mounted) return;
    switch (a) {
      case 'open':
        await Navigator.push(
          context,
          MaterialPageRoute(
            builder: (_) => HikPersonPage(employeeId: p['employee_id'] as Object, name: '${p['employee']}'),
          ),
        );
      case 'link':
        final emp = await _chooseEmployee(unlinked);
        if (emp == null || !mounted) return;
        await hikRun(context, () => HikService.dev(id, 'hik_people_link', [no, emp]), done: 'Linked.');
      case 'create':
        await hikRun(
          context,
          () => HikService.dev(id, 'hik_people_create_employee', [no]),
          done: 'Employee created and linked.',
        );
      case 'unlink':
        if (!await hikConfirm(
          context,
          'Unlink ${p['employee']}?',
          'The person stays on the terminal; their punches no longer go to this employee.',
          ok: 'Unlink',
        )) {
          return;
        }
        if (mounted) await hikRun(context, () => HikService.dev(id, 'hik_people_unlink', [no]), done: 'Unlinked.');
      case 'admin':
        await hikRun(
          context,
          () => HikService.dev(id, 'hik_people_role', [no], {'admin': p['admin'] != true}),
          done: 'Changed.',
        );
      case 'copy':
        await _transfer([no], false);
      case 'remove':
        if (!await hikConfirm(
          context,
          'Remove ${p['name']}?',
          'They are removed from this terminal with their fingers, cards and face.',
          ok: 'Remove',
          danger: true,
        )) {
          return;
        }
        if (mounted) {
          await hikRun(
            context,
            () => HikService.dev(id, 'hik_people_delete', [
              [no],
            ]),
            done: 'Removed.',
          );
        }
      case 'everywhere':
        if (!await hikConfirm(
          context,
          'Remove ${p['name']} everywhere?',
          'They are removed from every terminal.',
          ok: 'Remove everywhere',
          danger: true,
        )) {
          return;
        }
        if (mounted)
          await hikRun(
            context,
            () => HikService.dev(id, 'hik_people_delete_everywhere', [no]),
            done: 'Removed from every terminal.',
          );
      default:
        if (a.startsWith('role:')) {
          await hikRun(
            context,
            () => HikService.dev(id, 'hik_people_role', [no], {'user_type': a.substring(5)}),
            done: 'Role changed.',
          );
        }
    }
    await _again();
  }

  Future<Object?> _chooseEmployee(List<Map<String, dynamic>> unlinked) async {
    var q = '';
    return showDialog<Object>(
      context: context,
      builder: (c) => StatefulBuilder(
        builder: (c, set) {
          final rows = unlinked.where((e) => '${e['name']}'.toLowerCase().contains(q.toLowerCase())).take(60).toList();
          return AlertDialog(
            title: const Text('Which employee?'),
            content: SizedBox(
              width: 360,
              height: 420,
              child: Column(
                children: [
                  TextField(
                    decoration: const InputDecoration(prefixIcon: Icon(Icons.search_rounded), hintText: 'Search'),
                    onChanged: (v) => set(() => q = v),
                  ),
                  Expanded(
                    child: ListView(
                      children: [
                        if (rows.isEmpty)
                          const Padding(
                            padding: EdgeInsets.all(12),
                            child: Text('Every employee already has a Device User ID.'),
                          ),
                        for (final e in rows)
                          ListTile(title: Text('${e['name']}'), onTap: () => Navigator.pop(c, e['id'] as Object)),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }

  Future<void> _transfer(List<String> nos, bool move) async {
    final targets = await hikPickTerminals(
      context,
      except: id,
      title: move ? 'Move to which terminals?' : 'Copy to which terminals?',
    );
    if (targets == null || !mounted) return;
    final r = await hikRun(
      context,
      () => HikService.dev(id, 'hik_people_transfer', [nos, targets], {'move': move}),
      working: 'Copying people with fingers, cards and face…',
    );
    if (r == null || !mounted) return;
    final lines = HikService.rows(r);
    await showDialog<void>(
      context: context,
      builder: (c) => AlertDialog(
        title: Text(move ? 'Moved' : 'Copied'),
        content: SingleChildScrollView(
          child: Text(
            lines.isEmpty
                ? 'Done.'
                : lines
                      .map(
                        (l) => '${l['name'] ?? l['employee_no']} › ${l['device'] ?? ''}: ${l['text'] ?? l['status']}',
                      )
                      .join('\n'),
          ),
        ),
        actions: [TextButton(onPressed: () => Navigator.pop(c), child: const Text('OK'))],
      ),
    );
  }

  Future<void> _compare() async {
    final r = await hikRun(context, () => HikService.map(HikService.dev(id, 'hik_compare')), working: 'Comparing…');
    if (r == null || !mounted) return;
    List<Map<String, dynamic>> g(String k) => HikService.rows(r[k]);
    final missing = g('not_on_it');
    await showDialog<void>(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('Compare with the company'),
        content: SingleChildScrollView(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              for (final s in [
                ('left_still_on', 'Left the company, still on it'),
                ('no_employee', 'No employee'),
                ('not_on_it', 'Should be on it (their department), but are not'),
              ]) ...[
                Text('${s.$2} (${g(s.$1).length})', style: KormiType.bodyStrong()),
                for (final p in g(s.$1)) Text('  ${p['employee_no']}  ${p['name'] ?? ''}'),
                const SizedBox(height: 10),
              ],
            ],
          ),
        ),
        actions: [
          if (missing.isNotEmpty)
            TextButton(
              onPressed: () async {
                Navigator.pop(c);
                await hikRun(
                  context,
                  () => HikService.dev(id, 'hik_add_missing'),
                  done: '${missing.length} people put on the terminal.',
                );
                await _again();
              },
              child: const Text('Put the missing on'),
            ),
          TextButton(onPressed: () => Navigator.pop(c), child: const Text('Close')),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return HikLoader<Map<String, dynamic>>(
      key: ValueKey(_n),
      load: () async {
        try {
          return await HikService.map(HikService.dev(id, 'hik_people', [], {'refresh': _refresh}));
        } catch (_) {
          if (!_refresh) rethrow;
          // The terminal is away: show the saved list.
          final saved = await HikService.map(HikService.dev(id, 'hik_people', [], {'refresh': false}));
          return {...saved, 'offline': true};
        }
      },
      builder: (context, d, reload) {
        final people = HikService.rows(d['people']);
        final unlinked = HikService.rows(d['unlinked_employees']);
        final rows = people.where((p) {
          if (_show == 'linked' && !_isId(p['employee_id'])) return false;
          if (_show == 'unlinked' && _isId(p['employee_id'])) return false;
          if (_show == 'blocked' && p['user_type'] != 'blackList') return false;
          return _search.isEmpty ||
              '${p['employee_no']} ${p['name']} ${p['employee']}'.toLowerCase().contains(_search.toLowerCase());
        }).toList();
        return Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 0),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if (d['offline'] == true)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Text(
                        'The terminal is away: this is the list read last time.',
                        style: KormiType.caption(color: KormiColors.warning),
                      ),
                    ),
                  Text(
                    '${d['total'] ?? people.length} people, ${d['linked'] ?? 0} linked',
                    style: KormiType.caption(color: KormiColors.inkMuted),
                  ),
                  const SizedBox(height: 6),
                  TextField(
                    decoration: const InputDecoration(
                      isDense: true,
                      prefixIcon: Icon(Icons.search_rounded),
                      hintText: 'Search ID or name',
                    ),
                    onChanged: (v) => setState(() => _search = v.trim()),
                  ),
                  const SizedBox(height: 6),
                  SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Row(
                      children: [
                        for (final f in const [
                          ('all', 'All'),
                          ('linked', 'Linked'),
                          ('unlinked', 'Not linked'),
                          ('blocked', 'Blocked'),
                        ])
                          Padding(
                            padding: const EdgeInsets.only(right: 6),
                            child: ChoiceChip(
                              label: Text(f.$2),
                              selected: _show == f.$1,
                              onSelected: (_) => setState(() => _show = f.$1),
                            ),
                          ),
                        IconButton(
                          tooltip: 'Compare with the company',
                          icon: const Icon(Icons.compare_arrows_rounded),
                          onPressed: _compare,
                        ),
                        IconButton(
                          tooltip: 'Read the terminal again',
                          icon: const Icon(Icons.refresh_rounded),
                          onPressed: () => setState(() {
                            _refresh = true;
                            _n++;
                          }),
                        ),
                      ],
                    ),
                  ),
                  if (_ticked.isNotEmpty)
                    Wrap(
                      spacing: 8,
                      children: [
                        FilledButton.tonal(
                          onPressed: () => _transfer(_ticked.toList(), false),
                          child: Text('Copy ${_ticked.length}'),
                        ),
                        FilledButton.tonal(
                          onPressed: () async {
                            await _transfer(_ticked.toList(), true);
                            await _again();
                          },
                          child: Text('Move ${_ticked.length}'),
                        ),
                        TextButton(
                          style: TextButton.styleFrom(foregroundColor: KormiColors.danger),
                          onPressed: () async {
                            if (!await hikConfirm(
                              context,
                              'Remove ${_ticked.length} people?',
                              'They are removed from this terminal.',
                              ok: 'Remove',
                              danger: true,
                            )) {
                              return;
                            }
                            if (!context.mounted) return;
                            await hikRun(
                              context,
                              () => HikService.dev(id, 'hik_people_delete', [_ticked.toList()]),
                              done: 'Removed.',
                            );
                            _ticked.clear();
                            await _again();
                          },
                          child: const Text('Remove'),
                        ),
                      ],
                    ),
                ],
              ),
            ),
            Expanded(
              child: rows.isEmpty
                  ? const KormiEmpty(
                      icon: Icons.group_outlined,
                      title: 'Nobody here',
                      body: 'Change the filter, or put people on the terminal.',
                    )
                  : ListView.builder(
                      padding: const EdgeInsets.fromLTRB(8, 8, 8, 24),
                      itemCount: rows.length,
                      itemBuilder: (context, i) {
                        final p = rows[i];
                        final no = '${p['employee_no']}';
                        final linked = _isId(p['employee_id']);
                        return ListTile(
                          leading: Checkbox(
                            value: _ticked.contains(no),
                            onChanged: (v) => setState(() => v == true ? _ticked.add(no) : _ticked.remove(no)),
                          ),
                          title: Text('${p['name']}', overflow: TextOverflow.ellipsis),
                          subtitle: Text(
                            [
                              'ID $no',
                              linked ? 'linked: ${p['employee']}' : 'not linked',
                              if (p['user_type'] != 'normal') _roles[p['user_type']] ?? '${p['user_type']}',
                              if (p['admin'] == true) 'terminal admin',
                              '${_count(p['fingers'], 'finger')}, ${_count(p['cards'], 'card')}${p['face'] == true ? ', face' : ''}',
                            ].join('  ·  '),
                          ),
                          trailing: Icon(
                            linked ? Icons.link_rounded : Icons.link_off_rounded,
                            color: linked ? KormiColors.success : KormiColors.warning,
                          ),
                          onTap: () => _personMenu(p, unlinked),
                        );
                      },
                    ),
            ),
          ],
        );
      },
    );
  }
}

/// One person (an employee): a card per terminal, on it or not; ten fingers on two hands, cards, face, access,
/// Same as in Odoo, copy to other terminals.
class HikPersonPage extends StatefulWidget {
  const HikPersonPage({super.key, required this.employeeId, required this.name});
  final Object employeeId;
  final String name;
  @override
  State<HikPersonPage> createState() => _HikPersonPageState();
}

class _HikPersonPageState extends State<HikPersonPage> {
  int? _device;
  int _n = 0;
  // The hand drawing: chosen finger, the one the terminal waits for, just added, went wrong.
  int? _fSel, _fCap, _fAdded, _fErr;
  String _fStatus = '';

  Object get emp => widget.employeeId;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(widget.name, overflow: TextOverflow.ellipsis)),
      body: HikLoader<Map<String, dynamic>>(
        load: () => HikService.map(HikService.emp(emp, 'hik_panel_devices')),
        builder: (context, info, reload) {
          final devices = HikService.rows(info['devices']);
          if ('${info['employee_no'] ?? ''}'.isEmpty) {
            return const KormiEmpty(
              icon: Icons.tag_rounded,
              title: 'No Device User ID',
              body: 'Give this employee a Device User ID first (the number on the terminal).',
            );
          }
          if (devices.isEmpty)
            return const KormiEmpty(
              icon: Icons.router_outlined,
              title: 'No terminals',
              body: 'Connect a terminal first.',
            );
          _device ??= devices.first['id'] as int;
          return Column(
            children: [
              SizedBox(
                height: 56,
                child: ListView(
                  scrollDirection: Axis.horizontal,
                  padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                  children: [
                    for (final d in devices)
                      Padding(
                        padding: const EdgeInsets.only(right: 6),
                        child: ChoiceChip(
                          avatar: HikDot(on: d['online'] == true),
                          label: Text('${d['name']}'),
                          selected: _device == d['id'],
                          onSelected: (_) => setState(() {
                            _device = d['id'] as int;
                            _fSel = _fCap = _fAdded = _fErr = null;
                            _fStatus = '';
                          }),
                        ),
                      ),
                  ],
                ),
              ),
              Expanded(
                child: HikLoader<Map<String, dynamic>>(
                  key: ValueKey('$_device-$_n'),
                  load: () => HikService.map(HikService.emp(emp, 'hik_panel_state', [_device])),
                  builder: (context, st, again) => _state(context, info, devices, st),
                ),
              ),
            ],
          );
        },
      ),
    );
  }

  void _reload() => setState(() => _n++);

  Future<void> _do(Future<dynamic> Function() job, String done, {String working = 'Working on the terminal…'}) async {
    await hikRun(context, job, done: done, working: working);
    if (mounted) _reload();
  }

  Widget _state(
    BuildContext context,
    Map<String, dynamic> info,
    List<Map<String, dynamic>> devices,
    Map<String, dynamic> st,
  ) {
    final dev = _device!;
    final model = '${devices.firstWhere((d) => d['id'] == dev, orElse: () => {})['model'] ?? ''}';
    if (st['reachable'] != true) {
      return KormiEmpty(
        icon: Icons.cloud_off_rounded,
        title: 'The terminal does not answer',
        body: '${st['error'] ?? 'Is it on and on the network?'}',
      );
    }
    if (st['on_device'] != true) {
      return KormiEmpty(
        icon: Icons.person_add_alt_rounded,
        title: 'Not on this terminal',
        body: '${widget.name} is not on it yet.',
        action: KormiButton(
          label: 'Add to this terminal',
          icon: Icons.add_rounded,
          fullWidth: false,
          onPressed: () => _do(() => HikService.emp(emp, 'hik_panel_add', [dev]), 'Added.'),
        ),
      );
    }
    final fingers = ((st['fingers'] as List?) ?? const [])
        .map((e) => e is Map ? (e['no'] ?? e['finger_no']) : e)
        .map((e) => int.tryParse('$e') ?? 0)
        .toSet();
    final cards = ((st['cards'] as List?) ?? const [])
        .map((e) => e is Map ? '${e['no'] ?? e['card_no']}' : '$e')
        .toList();
    final names = info['fingers'] is Map ? Map<String, dynamic>.from(info['fingers'] as Map) : <String, dynamic>{};
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        HikSection(
          title: 'Fingers (${fingers.length})',
          hint: 'Tap a finger on the hands. Green = on the terminal.',
          children: [_hands(fingers, names, dev)],
        ),
        HikSection(
          title: 'Cards (${cards.length})',
          children: [
            for (final c in cards)
              ListTile(
                contentPadding: EdgeInsets.zero,
                dense: true,
                leading: const Icon(Icons.credit_card_rounded, color: KormiColors.brand),
                title: Text(c),
                trailing: IconButton(
                  icon: const Icon(Icons.delete_outline_rounded),
                  onPressed: () async {
                    if (!await hikConfirm(
                      context,
                      'Remove card $c?',
                      'It no longer opens the door.',
                      ok: 'Remove',
                      danger: true,
                    ))
                      return;
                    await _do(() => HikService.emp(emp, 'hik_panel_card_delete', [dev, c]), 'Card removed.');
                  },
                ),
              ),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                OutlinedButton.icon(
                  icon: const Icon(Icons.keyboard_rounded, size: 18),
                  label: const Text('Type the number'),
                  onPressed: () async {
                    final r = await hikAsk(
                      context,
                      'Card number',
                      fields: const [HikAskField('c', 'Number on the card', number: true)],
                      ok: 'Add',
                    );
                    if (r == null || r['c']!.isEmpty) return;
                    await _do(() => HikService.emp(emp, 'hik_panel_card', [dev, r['c']]), 'Card added.');
                  },
                ),
                OutlinedButton.icon(
                  icon: const Icon(Icons.contactless_outlined, size: 18),
                  label: const Text('Read on the terminal'),
                  onPressed: () => _do(
                    () => HikService.emp(emp, 'hik_panel_card', [dev, null]),
                    'Card added.',
                    working: 'Hold the card on the terminal now…',
                  ),
                ),
              ],
            ),
          ],
        ),
        HikSection(
          title: 'Face',
          hint: st['face'] == true
              ? 'A face is on the terminal.'
              : model.isEmpty
              ? 'No face yet. Fingerprint-only terminals cannot take a face.'
              : 'No face yet. Fingerprint-only models ($model) cannot take a face.',
          trailing: st['face'] == true
              ? IconButton(
                  icon: const Icon(Icons.delete_outline_rounded),
                  onPressed: () async {
                    if (!await hikConfirm(
                      context,
                      'Remove the face?',
                      'The person can no longer use their face here.',
                      ok: 'Remove',
                      danger: true,
                    )) {
                      return;
                    }
                    await _do(() => HikService.emp(emp, 'hik_panel_face_delete', [dev]), 'Face removed.');
                  },
                )
              : null,
          children: [
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                OutlinedButton.icon(
                  icon: const Icon(Icons.videocam_outlined, size: 18),
                  label: const Text('Terminal camera'),
                  onPressed: () => _do(
                    () => HikService.emp(emp, 'hik_panel_face', [dev, null, true]),
                    'Face added.',
                    working: 'Look at the terminal now…',
                  ),
                ),
                OutlinedButton.icon(
                  icon: const Icon(Icons.photo_camera_outlined, size: 18),
                  label: const Text('Phone camera'),
                  onPressed: () => _photo(dev, ImageSource.camera),
                ),
                OutlinedButton.icon(
                  icon: const Icon(Icons.photo_library_outlined, size: 18),
                  label: const Text('A photo'),
                  onPressed: () => _photo(dev, ImageSource.gallery),
                ),
                if (info['has_photo'] == true)
                  OutlinedButton.icon(
                    icon: const Icon(Icons.account_box_outlined, size: 18),
                    label: const Text('Employee photo'),
                    onPressed: () => _do(
                      () => HikService.emp(emp, 'hik_panel_face', [dev, null, false]),
                      'Face added from the employee photo.',
                    ),
                  ),
              ],
            ),
          ],
        ),
        _Access(emp: emp, dev: dev, st: st, info: info, onDone: _reload),
        HikSection(
          title: 'This terminal and others',
          children: [
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                OutlinedButton.icon(
                  icon: const Icon(Icons.copy_all_rounded, size: 18),
                  label: const Text('Copy to other terminals'),
                  onPressed: () async {
                    final to = await hikPickTerminals(context, except: dev);
                    if (to == null) return;
                    await _do(
                      () => HikService.emp(emp, 'hik_panel_copy', [dev, to]),
                      'Copied with fingers, cards and face.',
                    );
                  },
                ),
                OutlinedButton.icon(
                  style: OutlinedButton.styleFrom(foregroundColor: KormiColors.danger),
                  icon: const Icon(Icons.person_remove_outlined, size: 18),
                  label: const Text('Remove from this terminal'),
                  onPressed: () async {
                    if (!await hikConfirm(
                      context,
                      'Remove ${widget.name}?',
                      'Removed from this terminal with fingers, cards and face.',
                      ok: 'Remove',
                      danger: true,
                    )) {
                      return;
                    }
                    await _do(() => HikService.emp(emp, 'hik_panel_remove', [dev]), 'Removed.');
                  },
                ),
              ],
            ),
          ],
        ),
      ],
    );
  }

  Future<void> _photo(int dev, ImageSource src) async {
    final x = await ImagePicker().pickImage(
      source: src,
      maxWidth: 640,
      maxHeight: 640,
      imageQuality: 85,
      preferredCameraDevice: CameraDevice.front,
    );
    if (x == null) return;
    final b64 = base64Encode(await x.readAsBytes());
    await _do(() => HikService.emp(emp, 'hik_panel_face', [dev, b64, false]), 'Face added.');
  }

  String _fName(int n, Map<String, dynamic> names) => '${names['$n'] ?? HikHands.fingerNames[n] ?? 'Finger $n'}';

  Widget _hands(Set<int> have, Map<String, dynamic> names, int dev) {
    final sel = _fSel;
    final busy = _fCap != null;
    final label = sel == null ? '' : _fName(sel, names);
    final status = _fStatus.isNotEmpty
        ? _fStatus
        : sel == null
        ? 'Choose a finger in the picture.'
        : have.contains(sel)
        ? 'The ${label.toLowerCase()} finger is on the terminal.'
        : 'The ${label.toLowerCase()} finger is not on the terminal yet.';
    final tone = busy
        ? const Color(0xFFF59E0B)
        : _fErr != null
        ? KormiColors.danger
        : _fAdded != null
        ? KormiColors.success
        : KormiColors.inkMuted;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        HikHands(
          have: have,
          names: {
            for (final e in names.entries)
              if (int.tryParse(e.key) != null) int.parse(e.key): '${e.value}',
          },
          selected: sel,
          capturing: _fCap,
          justAdded: _fAdded,
          failed: _fErr,
          onTap: (n) {
            if (busy) return;
            setState(() {
              _fSel = n;
              _fAdded = _fErr = null;
              _fStatus = '';
            });
          },
        ),
        const SizedBox(height: 10),
        AnimatedContainer(
          duration: KormiMotion.base,
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
          decoration: BoxDecoration(
            color: tone.withValues(alpha: .08),
            borderRadius: KormiRadius.allMd,
            border: Border.all(color: tone.withValues(alpha: .45)),
          ),
          child: Row(
            children: [
              Icon(
                busy
                    ? Icons.fingerprint_rounded
                    : _fErr != null
                    ? Icons.error_outline_rounded
                    : _fAdded != null
                    ? Icons.check_circle_outline_rounded
                    : Icons.touch_app_outlined,
                size: 20,
                color: tone,
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Text(status, style: KormiType.caption(color: KormiColors.inkBody)),
              ),
            ],
          ),
        ),
        if (sel != null) ...[
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              FilledButton.icon(
                icon: const Icon(Icons.fingerprint_rounded, size: 18),
                label: Text(have.contains(sel) ? 'Add again' : 'Add the ${label.toLowerCase()} finger'),
                onPressed: busy ? null : () => _fingerAdd(sel, label, dev),
              ),
              if (have.contains(sel))
                OutlinedButton.icon(
                  style: OutlinedButton.styleFrom(foregroundColor: KormiColors.danger),
                  icon: const Icon(Icons.delete_outline_rounded, size: 18),
                  label: const Text('Remove'),
                  onPressed: busy ? null : () => _fingerRemove(sel, label, dev),
                ),
            ],
          ),
        ],
      ],
    );
  }

  Future<void> _fingerAdd(int n, String label, int dev) async {
    if (!await hikConfirm(
      context,
      'Add the $label finger',
      'When you press Start, the terminal asks for the finger. Place it up to 3 times.',
      ok: 'Start',
    )) {
      return;
    }
    if (!mounted) return;
    setState(() {
      _fCap = n;
      _fAdded = _fErr = null;
      _fStatus = 'Place the ${label.toLowerCase()} finger on the terminal now…';
    });
    var ok = false;
    await hikRun(
      context,
      () async {
        final r = await HikService.emp(emp, 'hik_panel_finger', [dev, n]);
        ok = true;
        return r;
      },
      done: '$label finger added.',
      working: 'Place the $label finger on the terminal now…',
    );
    if (!mounted) return;
    setState(() {
      _fCap = null;
      _fAdded = ok ? n : null;
      _fErr = ok ? null : n;
      _fStatus = ok
          ? 'The ${label.toLowerCase()} finger is on the terminal.'
          : 'The ${label.toLowerCase()} finger was not added. Try again.';
    });
    if (ok) _reload();
  }

  Future<void> _fingerRemove(int n, String label, int dev) async {
    if (!await hikConfirm(
      context,
      'Remove the $label finger?',
      'It no longer opens the door here.',
      ok: 'Remove',
      danger: true,
    ))
      return;
    if (!mounted) return;
    var ok = false;
    await hikRun(context, () async {
      final r = await HikService.emp(emp, 'hik_panel_finger_delete', [dev, n]);
      ok = true;
      return r;
    }, done: 'Finger removed.');
    if (!mounted) return;
    setState(() {
      _fAdded = null;
      _fErr = ok ? null : n;
      _fStatus = ok ? 'The ${label.toLowerCase()} finger was removed.' : '';
    });
    if (ok) _reload();
  }
}

class _Access extends StatefulWidget {
  const _Access({required this.emp, required this.dev, required this.st, required this.info, required this.onDone});
  final Object emp;
  final int dev;
  final Map<String, dynamic> st;
  final Map<String, dynamic> info;
  final VoidCallback onDone;
  @override
  State<_Access> createState() => _AccessState();
}

class _AccessState extends State<_Access> {
  late String _type = '${widget.st['user_type'] ?? 'normal'}';
  late String _verify = '${widget.st['verify_mode'] ?? ''}';
  late String _schedule = '${widget.st['schedule'] ?? 1}';
  late String _group = widget.st['group_id'] == null ? '' : '${widget.st['group_id']}';
  late bool _admin = widget.st['local_ui_right'] == true;
  // The terminal stores "no end" as 2037-01-01 (or later): that is "Always".
  late String _until = () {
    final d = '${widget.st['valid_end'] ?? ''}';
    final day = d.length >= 10 ? d.substring(0, 10) : '';
    return (int.tryParse(day.split('-').first) ?? 0) >= 2037 ? '' : day;
  }();
  final _pin = TextEditingController();

  @override
  void dispose() {
    _pin.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final st = widget.st;
    final verify = widget.info['verify_modes'] is Map
        ? Map<String, dynamic>.from(widget.info['verify_modes'] as Map)
        : <String, dynamic>{};
    final scheds = <String, String>{'1': 'Always'};
    for (final s in HikService.rows(st['schedules'])) {
      scheds['${s['no']}'] = '${s['name']}';
    }
    for (final s in HikService.rows(st['odoo_calendars'])) {
      scheds['${s['no']}'] = '${s['name']} (from ${HikService.system})';
    }
    final groups = <String, String>{'': 'No department'};
    for (final g in HikService.rows(st['departments'])) {
      groups['${g['id']}'] = '${g['name']}';
    }
    for (final g in HikService.rows(st['odoo_departments'])) {
      groups['${g['id']}'] = '${g['name']} (from ${HikService.system})';
    }
    if (!scheds.containsKey(_schedule)) scheds[_schedule] = 'Schedule $_schedule';
    if (!groups.containsKey(_group)) groups[_group] = 'Department $_group';
    if (!verify.containsKey(_verify)) verify[_verify] = _verify.isEmpty ? 'As the terminal decides' : _verify;
    Widget pick(String label, String value, Map<String, dynamic> items, ValueChanged<String> on) => Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: DropdownButtonFormField<String>(
        initialValue: value,
        isExpanded: true,
        decoration: InputDecoration(labelText: label),
        items: [
          for (final e in items.entries)
            DropdownMenuItem(
              value: e.key,
              child: Text('${e.value}', overflow: TextOverflow.ellipsis),
            ),
        ],
        onChanged: (v) => setState(() => on(v ?? '')),
      ),
    );
    final own = st['own'] is Map ? Map<String, dynamic>.from(st['own'] as Map) : null;
    return HikSection(
      title: 'Access',
      hint: 'Role, how they verify, when they may enter, department, PIN, valid until.',
      children: [
        pick('Role', _type, _roles, (v) => _type = v),
        pick('Verifies by', _verify, verify, (v) => _verify = v),
        pick('May enter', _schedule, scheds, (v) => _schedule = v),
        pick('Department', _group, groups, (v) => _group = v),
        SwitchListTile(
          contentPadding: EdgeInsets.zero,
          title: const Text('Terminal admin'),
          value: _admin,
          onChanged: (v) => setState(() => _admin = v),
        ),
        TextField(
          controller: _pin,
          obscureText: true,
          keyboardType: TextInputType.number,
          decoration: InputDecoration(
            labelText: st['has_pin'] == true ? 'New PIN (4-8 digits; empty keeps it)' : 'PIN (4-8 digits, optional)',
          ),
        ),
        const SizedBox(height: 8),
        Row(
          children: [
            Expanded(child: Text(_until.isEmpty ? 'Valid: always' : 'Valid until $_until', style: KormiType.body())),
            TextButton(
              onPressed: () async {
                final d = await hikPickDate(context, initial: _until);
                if (d != null) setState(() => _until = d);
              },
              child: const Text('Choose date'),
            ),
            if (_until.isNotEmpty)
              TextButton(onPressed: () => setState(() => _until = ''), child: const Text('Always')),
          ],
        ),
        const SizedBox(height: 8),
        KormiButton(
          label: 'Save access',
          icon: Icons.save_rounded,
          onPressed: () async {
            final pin = _pin.text.trim();
            if (pin.isNotEmpty && !RegExp(r'^\d{4,8}$').hasMatch(pin)) {
              hikSnack(context, 'The PIN is 4 to 8 digits.', error: true);
              return;
            }
            final access = <String, dynamic>{
              'user_type': _type,
              'verify_mode': _verify,
              'schedule': int.tryParse(_schedule) ?? _schedule,
              if (_group.isNotEmpty) 'group_id': int.tryParse(_group) ?? _group,
              'local_ui_right': _admin,
              'valid_end': _until,
              if (pin.isNotEmpty) 'pin': pin,
            };
            await hikRun(
              context,
              () => HikService.emp(widget.emp, 'hik_panel_access', [widget.dev, access]),
              done: 'Access saved on the terminal.',
            );
            widget.onDone();
          },
        ),
        if (own != null && HikService.current?.has('align') == true) ...[
          const SizedBox(height: 8),
          KormiButton(
            label: 'Same as in ${HikService.system}',
            icon: Icons.sync_alt_rounded,
            kind: KormiButtonKind.secondary,
            onPressed: () async {
              await hikRun(
                context,
                () => HikService.emp(widget.emp, 'hik_panel_align', [widget.dev]),
                done: 'Department ${own['department']} and schedule ${own['calendar']} put on the terminal.',
              );
              widget.onDone();
            },
          ),
        ],
      ],
    );
  }
}

/// Employees and their terminals: on a terminal or not, which ones, role; link, unlink, block, unblock; find
/// everyone on the terminals by Device User ID. (Odoo: the employee list fields; TimeTrex: the plugin's search.)
class HikEmployeesPage extends StatefulWidget {
  const HikEmployeesPage({super.key});
  @override
  State<HikEmployeesPage> createState() => _HikEmployeesPageState();
}

class _HikEmployeesPageState extends State<HikEmployeesPage> {
  String _q = '';
  String _show = 'all';
  int _n = 0;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Employees on terminals'),
        actions: [
          IconButton(
            tooltip: 'Find everyone on the terminals',
            icon: const Icon(Icons.travel_explore_rounded),
            onPressed: () async {
              await hikRun(
                context,
                () => HikService.call('hr.employee', 'action_hik_find_on_terminals', ids: [0]),
                done: 'Everyone found on the terminals was linked.',
                working: 'Reading every terminal…',
              );
              setState(() => _n++);
            },
          ),
        ],
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
            child: Column(
              children: [
                TextField(
                  decoration: const InputDecoration(
                    prefixIcon: Icon(Icons.search_rounded),
                    hintText: 'Search employees',
                  ),
                  onSubmitted: (v) => setState(() {
                    _q = v.trim();
                    _n++;
                  }),
                ),
                const SizedBox(height: 6),
                Row(
                  children: [
                    for (final f in const [('all', 'All'), ('on', 'On a terminal'), ('off', 'Not on any')])
                      Padding(
                        padding: const EdgeInsets.only(right: 6),
                        child: ChoiceChip(
                          label: Text(f.$2),
                          selected: _show == f.$1,
                          onSelected: (_) => setState(() {
                            _show = f.$1;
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
              load: () => HikService.call(
                'hr.employee',
                'search_read',
                kwargs: {
                  'domain': [
                    if (_q.isNotEmpty) ['name', 'ilike', _q],
                    if (_show == 'on') ['hik_linked', '=', true],
                    if (_show == 'off') ['hik_linked', '=', false],
                  ],
                  'fields': [
                    'name',
                    'device_id_num',
                    'hik_linked',
                    'hik_terminals',
                    'hik_role',
                    'hik_admin',
                    'department_id',
                  ],
                  'limit': 200,
                  'order': 'name',
                },
              ),
              builder: (context, v, reload) {
                final rows = HikService.rows(v);
                if (rows.isEmpty) {
                  return const KormiEmpty(
                    icon: Icons.people_outline_rounded,
                    title: 'Nobody found',
                    body: 'Change the search or the filter.',
                  );
                }
                return RefreshIndicator(
                  onRefresh: reload,
                  child: ListView.builder(
                    itemCount: rows.length,
                    itemBuilder: (context, i) {
                      final e = rows[i];
                      final on = e['hik_linked'] == true;
                      final dept = e['department_id'] is List ? '${(e['department_id'] as List)[1]}' : '';
                      return ListTile(
                        leading: Icon(
                          on ? Icons.link_rounded : Icons.link_off_rounded,
                          color: on ? KormiColors.success : KormiColors.inkFaint,
                        ),
                        title: Text('${e['name']}'),
                        subtitle: Text(
                          [
                            if (e['device_id_num'] is String) 'ID ${e['device_id_num']}' else 'no Device User ID',
                            if (e['hik_terminals'] is String && '${e['hik_terminals']}'.isNotEmpty)
                              '${e['hik_terminals']}',
                            if (e['hik_role'] is String && e['hik_role'] != 'normal')
                              _roles['${e['hik_role']}'] ?? '${e['hik_role']}',
                            if (e['hik_admin'] == true) 'terminal admin',
                            if (dept.isNotEmpty) dept,
                          ].join('  ·  '),
                        ),
                        onTap: () => Navigator.push(
                          context,
                          MaterialPageRoute(
                            builder: (_) => HikPersonPage(employeeId: e['id'] as Object, name: '${e['name']}'),
                          ),
                        ),
                        trailing: HikService.current?.has('employees') != true
                            ? null
                            : PopupMenuButton<String>(
                                onSelected: (a) async {
                                  if (a == 'action_hik_block' &&
                                      !await hikConfirm(
                                        context,
                                        'Block ${e['name']}?',
                                        'They stay on the terminals but can no longer get in.',
                                        ok: 'Block',
                                        danger: true,
                                      )) {
                                    return;
                                  }
                                  if (!context.mounted) return;
                                  await hikRun(
                                    context,
                                    () => HikService.call('hr.employee', a, ids: [e['id']]),
                                    done: 'Done.',
                                  );
                                  await reload();
                                },
                                itemBuilder: (_) => [
                                  if (!on)
                                    const PopupMenuItem(
                                      value: 'action_hik_link',
                                      child: Text('Link (put on the terminals)'),
                                    ),
                                  if (on) const PopupMenuItem(value: 'action_hik_unlink', child: Text('Unlink')),
                                  if (e['hik_role'] != 'blackList')
                                    const PopupMenuItem(value: 'action_hik_block', child: Text('Block')),
                                  if (e['hik_role'] == 'blackList')
                                    const PopupMenuItem(value: 'action_hik_unblock', child: Text('Unblock')),
                                ],
                              ),
                      );
                    },
                  ),
                );
              },
            ),
          ),
        ],
      ),
    );
  }
}
