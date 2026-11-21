import 'package:material_ui/material_ui.dart';

import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:kormi_hr/core/design/kormi_type.dart';
import 'package:kormi_hr/core/design/kormi_widgets.dart';
import 'hik_people_pages.dart';
import 'hik_service.dart';
import 'hik_terminal_page.dart';
import 'hik_ui.dart';

/// Hikvision terminals: every terminal with its live status and what needs attention, grouped by branch; connect a
/// new terminal (ISUP first: no public IP needed), approve terminals that called in, add one by hand.
class HikHomePage extends StatefulWidget {
  const HikHomePage({super.key});
  @override
  State<HikHomePage> createState() => _HikHomePageState();
}

class _HikHomePageState extends State<HikHomePage> {
  String _search = '';
  String _filter = 'all';

  Future<Map<String, dynamic>> _load() async {
    final health = HikService.rows(await HikService.devs('hik_health'));
    List<Map<String, dynamic>> pending = const [];
    try {
      pending = HikService.rows(
        await HikService.call(
          'hikvision.isup.pending',
          'search_read',
          kwargs: {
            'fields': ['isup_device_id', 'ip', 'model', 'serial', 'firmware', 'last_seen', 'attempts', 'name'],
          },
        ),
      );
    } catch (_) {}
    return {'health': health, 'pending': pending};
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Hikvision terminals'),
        actions: [
          IconButton(
            tooltip: 'People and employees',
            icon: const Icon(Icons.badge_outlined),
            onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const HikEmployeesPage())),
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        icon: const Icon(Icons.add_link_rounded),
        label: const Text('Connect a terminal'),
        onPressed: () => Navigator.push(
          context,
          MaterialPageRoute(builder: (_) => const HikConnectPage()),
        ).then((_) => setState(() {})),
      ),
      body: HikLoader<Map<String, dynamic>>(
        key: const ValueKey('home'),
        load: _load,
        refreshEvery: const Duration(seconds: 10),
        builder: (context, data, reload) {
          final all = data['health'] as List<Map<String, dynamic>>;
          final pending = data['pending'] as List<Map<String, dynamic>>;
          final rows = all.where((d) {
            if (_filter == 'online' && d['online'] != true) return false;
            if (_filter == 'offline' && d['online'] == true) return false;
            if (_filter == 'attention' && (d['problems'] as List? ?? const []).isEmpty) return false;
            return _search.isEmpty || '${d['name']} ${d['group']}'.toLowerCase().contains(_search.toLowerCase());
          }).toList();
          final groups = <String, List<Map<String, dynamic>>>{};
          for (final d in rows) {
            groups.putIfAbsent('${d['group'] ?? ''}'.isEmpty ? 'No group' : '${d['group']}', () => []).add(d);
          }
          final online = all.where((d) => d['online'] == true).length;
          final attention = all.where((d) => (d['problems'] as List? ?? const []).isNotEmpty).length;
          return RefreshIndicator(
            onRefresh: reload,
            child: ListView(
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 96),
              children: [
                Row(
                  children: [
                    _Stat('${all.length}', 'Terminals', KormiColors.brand),
                    const SizedBox(width: 8),
                    _Stat('$online', 'Online', KormiColors.success),
                    const SizedBox(width: 8),
                    _Stat('$attention', 'Attention', attention > 0 ? KormiColors.warning : KormiColors.inkMuted),
                  ],
                ),
                const SizedBox(height: 16),
                if (pending.isNotEmpty)
                  HikSection(
                    title: 'Waiting for your approval (${pending.length})',
                    hint: 'These terminals called the server over ISUP. Approve the ones you know; dismiss the rest.',
                    children: [for (final p in pending) _PendingRow(p, reload)],
                  ),
                TextField(
                  decoration: const InputDecoration(
                    prefixIcon: Icon(Icons.search_rounded),
                    hintText: 'Search terminals or groups',
                  ),
                  onSubmitted: (v) => setState(() => _search = v.trim()),
                ),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 8,
                  children: [
                    for (final f in const [
                      ('all', 'All'),
                      ('online', 'Online'),
                      ('offline', 'Away'),
                      ('attention', 'Need attention'),
                    ])
                      ChoiceChip(
                        label: Text(f.$2),
                        selected: _filter == f.$1,
                        onSelected: (_) => setState(() => _filter = f.$1),
                      ),
                  ],
                ),
                const SizedBox(height: 12),
                if (rows.isEmpty)
                  const KormiEmpty(
                    icon: Icons.router_outlined,
                    title: 'No terminals here',
                    body: 'Connect a terminal with the button below.',
                  ),
                for (final g in groups.entries) ...[
                  Padding(
                    padding: const EdgeInsets.only(top: 8, bottom: 6, left: 4),
                    child: Text(g.key.toUpperCase(), style: KormiType.captionStrong(color: KormiColors.inkMuted)),
                  ),
                  for (final d in g.value) _TerminalRow(d, reload),
                ],
              ],
            ),
          );
        },
      ),
    );
  }
}

class _Stat extends StatelessWidget {
  const _Stat(this.value, this.label, this.tone);
  final String value;
  final String label;
  final Color tone;
  @override
  Widget build(BuildContext context) => Expanded(
    child: KormiCard(
      padding: const EdgeInsets.all(12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            value,
            style: KormiType.numeric(24, color: tone, weight: FontWeight.w700),
          ),
          Text(
            label,
            style: KormiType.caption(color: KormiColors.inkMuted),
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
          ),
        ],
      ),
    ),
  );
}

String hikModeName(String? m) => switch (m) {
  'isup' => 'ISUP',
  'push' => 'Push',
  'hybrid' => 'Hybrid',
  'direct' => 'Direct',
  _ => m ?? '',
};

class _TerminalRow extends StatelessWidget {
  const _TerminalRow(this.d, this.reload);
  final Map<String, dynamic> d;
  final Future<void> Function() reload;
  @override
  Widget build(BuildContext context) {
    final problems = (d['problems'] as List? ?? const []).map((e) => '$e').toList();
    final on = d['online'] == true;
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: KormiCard(
        padding: const EdgeInsets.all(14),
        accent: problems.isNotEmpty ? KormiColors.warning : (on ? KormiColors.success : KormiColors.inkFaint),
        onTap: () => Navigator.push(
          context,
          MaterialPageRoute(
            builder: (_) => HikTerminalPage(id: d['id'] as int, name: '${d['name']}'),
          ),
        ).then((_) => reload()),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                HikDot(on: on),
                const SizedBox(width: 8),
                Expanded(
                  child: Text('${d['name']}', style: KormiType.bodyStrong(), overflow: TextOverflow.ellipsis),
                ),
                KormiStatusPill(label: hikModeName('${d['mode']}'), tone: KormiTone.info),
                const SizedBox(width: 4),
                const Icon(Icons.chevron_right_rounded, color: KormiColors.inkFaint),
              ],
            ),
            const SizedBox(height: 6),
            Text(
              [
                on ? 'Online' : 'Away',
                if ('${d['last_seen'] ?? ''}'.isNotEmpty) 'last contact ${d['last_seen']}',
                if (d['storage'] != null) 'storage ${d['storage']}%',
              ].join('  ·  '),
              style: KormiType.caption(color: KormiColors.inkMuted),
            ),
            for (final p in problems)
              Padding(
                padding: const EdgeInsets.only(top: 4),
                child: Row(
                  children: [
                    const Icon(Icons.error_outline_rounded, size: 16, color: KormiColors.warning),
                    const SizedBox(width: 6),
                    Expanded(
                      child: Text(p, style: KormiType.caption(color: KormiColors.warning)),
                    ),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class _PendingRow extends StatelessWidget {
  const _PendingRow(this.p, this.reload);
  final Map<String, dynamic> p;
  final Future<void> Function() reload;
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 10),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('Device ID ${p['isup_device_id']}', style: KormiType.bodyStrong()),
        Text(
          [
            if ('${p['model'] ?? ''}'.isNotEmpty && p['model'] != false) '${p['model']}',
            if (p['serial'] is String) 'serial ${p['serial']}',
            if (p['ip'] is String) 'from ${p['ip']}',
            '${p['attempts'] ?? 1} calls',
          ].join('  ·  '),
          style: KormiType.caption(color: KormiColors.inkMuted),
        ),
        const SizedBox(height: 6),
        Wrap(
          spacing: 8,
          runSpacing: 6,
          children: [
            FilledButton.icon(
              icon: const Icon(Icons.check_rounded, size: 18),
              label: const Text('Approve'),
              onPressed: () async {
                final r = await hikAsk(
                  context,
                  'Approve this terminal',
                  body: 'Give it a name people know, for example "Main gate".',
                  fields: [HikAskField('name', 'Name', initial: p['name'] is String ? '${p['name']}' : '')],
                  ok: 'Approve',
                );
                if (r == null || r['name']!.isEmpty || !context.mounted) return;
                await hikRun(context, () async {
                  await HikService.call(
                    'hikvision.isup.pending',
                    'write',
                    ids: [p['id']],
                    args: [
                      {'name': r['name']},
                    ],
                  );
                  return HikService.call('hikvision.isup.pending', 'action_approve', ids: [p['id']]);
                }, done: '${r['name']} approved. It shows as online within a minute.');
                await reload();
              },
            ),
            OutlinedButton(
              onPressed: () async {
                if (!await hikConfirm(
                  context,
                  'Dismiss this terminal?',
                  'It is removed from the waiting list. If it calls again it comes back.',
                  ok: 'Dismiss',
                )) {
                  return;
                }
                if (!context.mounted) return;
                await hikRun(
                  context,
                  () => HikService.call('hikvision.isup.pending', 'action_dismiss', ids: [p['id']]),
                  done: 'Dismissed.',
                );
                await reload();
              },
              child: const Text('Dismiss'),
            ),
          ],
        ),
      ],
    ),
  );
}

/// Connect a terminal: the ISUP card (server, port, a free Device ID, the key), then by hand (ISUP / Direct / Push /
/// Hybrid). The key and passwords are typed, sent and never shown back.
class HikConnectPage extends StatefulWidget {
  const HikConnectPage({super.key});
  @override
  State<HikConnectPage> createState() => _HikConnectPageState();
}

class _HikConnectPageState extends State<HikConnectPage> {
  String _mode = 'isup';
  final _name = TextEditingController();
  final _devId = TextEditingController();
  final _key = TextEditingController();
  final _ip = TextEditingController();
  final _port = TextEditingController(text: '80');
  final _user = TextEditingController(text: 'admin');
  final _pw = TextEditingController();
  bool _https = false;
  bool _busy = false;

  @override
  void dispose() {
    for (final c in [_name, _devId, _key, _ip, _port, _user, _pw]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<Map<String, dynamic>> _howto() async {
    final v = await HikService.call(
      'hikvision.isup.howto',
      'default_get',
      args: [
        ['server_host', 'server_port', 'new_key', 'gateway_state', 'device_id_example'],
      ],
    );
    final m = v is Map ? Map<String, dynamic>.from(v) : <String, dynamic>{};
    if (_devId.text.isEmpty && m['device_id_example'] is String) _devId.text = '${m['device_id_example']}';
    return m;
  }

  Future<void> _save() async {
    if (_name.text.trim().isEmpty) {
      hikSnack(context, 'Type a name for the terminal.', error: true);
      return;
    }
    final vals = <String, dynamic>{'name': _name.text.trim(), 'connection_mode': _mode};
    if (_mode == 'isup') {
      if (!RegExp(r'^[A-Za-z0-9]{1,32}$').hasMatch(_devId.text.trim())) {
        hikSnack(context, 'The Device ID is letters and digits only, for example GATE02.', error: true);
        return;
      }
      vals['isup_device_id'] = _devId.text.trim();
      if (_key.text.isNotEmpty) vals['isup_key'] = _key.text;
    } else {
      if (_ip.text.trim().isEmpty) {
        hikSnack(context, 'Type the terminal\'s IP address.', error: true);
        return;
      }
      vals.addAll({
        'device_ip': _ip.text.trim(),
        'port_number': int.tryParse(_port.text) ?? 80,
        'device_username': _user.text.trim(),
        'use_https': _https,
        if (_pw.text.isNotEmpty) 'device_password': _pw.text,
      });
    }
    setState(() => _busy = true);
    final id = await hikRun(context, () => HikService.devs('create', [vals]), done: '${_name.text.trim()} added.');
    if (!mounted) return;
    setState(() => _busy = false);
    if (id is int) {
      if (_mode != 'isup')
        await hikRun(context, () => HikService.dev(id, 'action_test_connection'), done: 'Connection tested.');
      if (mounted) Navigator.pop(context);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Connect a terminal')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          HikLoader<Map<String, dynamic>>(
            load: _howto,
            builder: (context, h, reload) => HikSection(
              title: 'On the terminal: Network › Device Access › ISUP',
              hint:
                  'No public IP needed: the terminal calls the server. Type these on the terminal, then approve it when it shows as waiting.',
              children: [
                HikKeyValue('Server address', '${h['server_host'] ?? ''}'),
                HikKeyValue('Port', '${h['server_port'] ?? 7660}'),
                HikKeyValue('Device ID (free)', '${h['device_id_example'] ?? 'GATE01'}'),
                HikSecretValue('Encryption key', '${h['new_key'] ?? ''}'),
                HikKeyValue('ISUP version', '5.0'),
                HikKeyValue('The gateway', '${h['gateway_state'] ?? ''}'),
              ],
            ),
          ),
          HikSection(
            title: 'Or add it by hand',
            children: [
              SegmentedButton<String>(
                segments: const [
                  ButtonSegment(value: 'isup', label: Text('ISUP')),
                  ButtonSegment(value: 'direct', label: Text('Direct')),
                  ButtonSegment(value: 'push', label: Text('Push')),
                  ButtonSegment(value: 'hybrid', label: Text('Hybrid')),
                ],
                selected: {_mode},
                showSelectedIcon: false,
                onSelectionChanged: (s) => setState(() => _mode = s.first),
              ),
              const SizedBox(height: 12),
              KormiField(label: 'Name', controller: _name, hint: 'Main gate', icon: Icons.label_outline_rounded),
              const SizedBox(height: 8),
              if (_mode == 'isup') ...[
                KormiField(label: 'Device ID', controller: _devId, hint: 'GATE02', icon: Icons.tag_rounded),
                const SizedBox(height: 8),
                KormiField(
                  label: 'Encryption key (8-16 characters)',
                  controller: _key,
                  obscure: true,
                  icon: Icons.key_rounded,
                ),
              ] else ...[
                KormiField(
                  label: 'IP address',
                  controller: _ip,
                  hint: '192.168.1.64',
                  keyboardType: TextInputType.url,
                  icon: Icons.lan_outlined,
                ),
                const SizedBox(height: 8),
                KormiField(
                  label: 'Port',
                  controller: _port,
                  keyboardType: TextInputType.number,
                  icon: Icons.numbers_rounded,
                ),
                const SizedBox(height: 8),
                KormiField(label: 'User', controller: _user, icon: Icons.person_outline_rounded),
                const SizedBox(height: 8),
                KormiField(label: 'Password', controller: _pw, obscure: true, icon: Icons.lock_outline_rounded),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('HTTPS'),
                  value: _https,
                  onChanged: (v) => setState(() {
                    _https = v;
                    _port.text = v ? '443' : '80';
                  }),
                ),
              ],
              const SizedBox(height: 12),
              KormiButton(label: 'Add the terminal', icon: Icons.add_rounded, busy: _busy, onPressed: _save),
            ],
          ),
        ],
      ),
    );
  }
}
