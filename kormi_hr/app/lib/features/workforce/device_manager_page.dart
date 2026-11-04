import 'package:material_ui/material_ui.dart';

import '../../core/design/kormi_tokens.dart';
import '../../core/design/kormi_widgets.dart';
import '../../core/exceptions/odoo_user_message.dart';
import '../../core/services/odoo_session_manager.dart';
import '../../core/utils/kormi_time.dart';
import 'odoo_workspace_page.dart';

const _model = 'biometric.device.details';

/// Biometric devices from the ZKTeco / Hikvision suites, managed natively.
/// Everything goes through Odoo with the user's own rights: the suite's
/// device ACLs decide what is listed and which buttons actually work, and
/// the buttons call the suite's own actions — nothing is re-implemented.
class DeviceManagerPage extends StatefulWidget {
  const DeviceManagerPage({super.key, required this.entry});

  /// The HR workspace catalog entry (carries action_id / can_edit / can_create).
  final Map<String, dynamic> entry;

  @override
  State<DeviceManagerPage> createState() => _DeviceManagerPageState();
}

class _DeviceManagerPageState extends State<DeviceManagerPage> {
  static const _wanted = [
    'name',
    'device_ip',
    'port_number',
    'connection_mode',
    'device_status',
    'pyzk_status',
    'adms_status',
    'user_count',
    'record_count',
    'last_download_time',
    'last_online_time',
    'firmware_version',
    'serial_number',
    'device_serial',
    'vendor',
  ];

  List<Map<String, dynamic>> _devices = [];
  Set<String> _fields = {};
  bool _loading = true;
  String? _error;

  bool get _canEdit => widget.entry['can_edit'] == true;
  bool get _canCreate => widget.entry['can_create'] == true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      // The three suites differ slightly; only ask for fields that exist.
      final meta = await OdooSessionManager.callKwWithCompany({
        'model': _model,
        'method': 'fields_get',
        'args': [],
        'kwargs': {
          'attributes': ['type'],
        },
      });
      final available = meta is Map
          ? meta.keys.cast<String>().toSet()
          : <String>{};
      final fields = _wanted.where(available.contains).toList();
      final rows = await OdooSessionManager.callKwWithCompany({
        'model': _model,
        'method': 'search_read',
        'args': [],
        'kwargs': {'fields': fields, 'order': 'name asc'},
      });
      if (!mounted) return;
      setState(() {
        _fields = fields.toSet();
        _devices = rows is List
            ? rows
                  .whereType<Map>()
                  .map((e) => Map<String, dynamic>.from(e))
                  .toList()
            : [];
        _loading = false;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _error = odooUserMessage(error) ?? 'Could not load devices.';
        _loading = false;
      });
    }
  }

  Future<void> _run(
    Map<String, dynamic> device,
    String method,
    String done,
  ) async {
    final messenger = ScaffoldMessenger.of(context);
    messenger.showSnackBar(
      SnackBar(
        content: Text('${device['name']}: working…'),
        duration: const Duration(minutes: 2),
      ),
    );
    try {
      final result = await OdooSessionManager.callKwWithCompany({
        'model': _model,
        'method': method,
        'args': [
          [device['id']],
        ],
        'kwargs': {},
        // The suite waits on the device itself (two 30 s tries for ZKTeco).
      }, timeout: const Duration(minutes: 2));
      // Suite buttons often answer with a display_notification action. Some
      // (e.g. the ZKTeco connection test) log a failure and return nothing,
      // so an empty answer is not proof of success: report the device's
      // state as re-read from the server instead.
      final params = result is Map ? result['params'] : null;
      final message = params is Map && params['message'] is String
          ? params['message'] as String
          : null;
      await _load();
      final fresh = _devices.firstWhere(
        (d) => d['id'] == device['id'],
        orElse: () => device,
      );
      final status = fresh['device_status'];
      messenger.hideCurrentSnackBar();
      messenger.showSnackBar(
        SnackBar(
          content: Text(
            message ??
                (status == 'offline'
                    ? '${device['name']} did not answer — it is offline.'
                    : status == 'online'
                    ? '$done · ${device['name']} is online'
                    : '$done · status unknown'),
          ),
        ),
      );
    } catch (error) {
      messenger.hideCurrentSnackBar();
      messenger.showSnackBar(
        SnackBar(
          content: Text(
            odooUserMessage(error) ?? 'The device did not respond.',
          ),
        ),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Attendance devices'),
        actions: [
          IconButton(
            tooltip: 'Refresh',
            icon: const Icon(Icons.refresh_rounded),
            onPressed: _loading ? null : _load,
          ),
        ],
      ),
      floatingActionButton: _canCreate
          ? FloatingActionButton.extended(
              icon: const Icon(Icons.add_rounded),
              label: const Text('Add device'),
              onPressed: _addDevice,
            )
          : null,
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
          ? KormiEmpty(
              icon: Icons.fingerprint_rounded,
              title: 'Devices unavailable',
              body: _error!,
            )
          : _devices.isEmpty
          ? const KormiEmpty(
              icon: Icons.fingerprint_rounded,
              title: 'No devices yet',
              body: 'Devices added in Odoo appear here.',
            )
          : RefreshIndicator(
              onRefresh: _load,
              child: ListView.separated(
                padding: const EdgeInsets.fromLTRB(16, 12, 16, 96),
                itemCount: _devices.length,
                separatorBuilder: (_, _) => const SizedBox(height: 12),
                itemBuilder: (context, i) => _DeviceCard(
                  device: _devices[i],
                  onTap: () => _details(_devices[i]),
                ),
              ),
            ),
    );
  }

  Future<void> _details(Map<String, dynamic> device) async {
    final actions = <(IconData, String, String, String)>[
      (
        Icons.wifi_tethering_rounded,
        'Test connection',
        'action_test_connection',
        'Connection tested',
      ),
      (
        Icons.info_outline_rounded,
        'Refresh info',
        'action_refresh_device_info',
        'Device info refreshed',
      ),
      (
        Icons.download_rounded,
        'Download attendance',
        'action_download_attendance_background',
        'Download started',
      ),
      (
        Icons.schedule_rounded,
        'Sync time',
        'action_set_timezone',
        'Device time synced',
      ),
      (
        Icons.group_rounded,
        'Sync users',
        'action_sync_users_to_device',
        'Users synced',
      ),
      (
        Icons.play_circle_outline_rounded,
        'Start live capture',
        'action_start_live_capture',
        'Live capture started',
      ),
      (
        Icons.stop_circle_outlined,
        'Stop live capture',
        'action_stop_live_capture',
        'Live capture stopped',
      ),
      (
        Icons.restart_alt_rounded,
        'Restart device',
        'action_restart_device',
        'Restart sent',
      ),
    ];
    await showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (sheetContext) => SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                '${device['name']}',
                style: Theme.of(sheetContext).textTheme.titleLarge,
              ),
              const SizedBox(height: 12),
              for (final line in _facts(device))
                Padding(
                  padding: const EdgeInsets.only(bottom: 6),
                  child: Row(
                    children: [
                      SizedBox(
                        width: 130,
                        child: Text(
                          line.$1,
                          style: Theme.of(sheetContext).textTheme.bodySmall,
                        ),
                      ),
                      Expanded(
                        child: Text(
                          line.$2,
                          style: Theme.of(sheetContext).textTheme.bodyMedium,
                        ),
                      ),
                    ],
                  ),
                ),
              if (_canEdit) ...[
                const SizedBox(height: 12),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    for (final action in actions)
                      OutlinedButton.icon(
                        icon: Icon(action.$1, size: 18),
                        label: Text(action.$2),
                        onPressed: () async {
                          Navigator.pop(sheetContext);
                          final warning = _confirm[action.$3];
                          if (warning != null &&
                              !await _ask(action.$2, warning))
                            return;
                          _run(device, action.$3, action.$4);
                        },
                      ),
                  ],
                ),
              ],
              if (widget.entry['action_id'] != null) ...[
                const SizedBox(height: 12),
                FilledButton.icon(
                  icon: const Icon(Icons.open_in_new_rounded),
                  label: const Text('Open full Odoo form'),
                  onPressed: () {
                    Navigator.pop(sheetContext);
                    Navigator.push(
                      context,
                      MaterialPageRoute(
                        builder: (_) => OdooWorkspacePage(entry: widget.entry),
                      ),
                    );
                  },
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }

  static const _confirm = {
    'action_restart_device':
        'The device reboots and stops taking punches for about a minute.',
    'action_sync_users_to_device':
        'Employees from Odoo are written to the device user list.',
  };

  Future<bool> _ask(String title, String body) async =>
      await showDialog<bool>(
        context: context,
        builder: (dialogContext) => AlertDialog(
          title: Text('$title?'),
          content: Text(body),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(dialogContext, false),
              child: const Text('Cancel'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(dialogContext, true),
              child: Text(title),
            ),
          ],
        ),
      ) ==
      true;

  List<(String, String)> _facts(Map<String, dynamic> d) {
    String v(String key) {
      final value = d[key];
      if (value == null || value == false || '$value'.isEmpty) return '—';
      // Odoo sends UTC ("2026-09-11 10:20:11"); show the phone's local time.
      final when = kormiParseOdoo(value);
      if (when != null) return kormiDateTime(when);
      final text = '$value';
      return value is String && RegExp(r'^[a-z_]+$').hasMatch(text)
          ? text[0].toUpperCase() + text.substring(1).replaceAll('_', ' ')
          : text;
    }

    return [
      if (_fields.contains('device_ip'))
        (
          'Address',
          '${v('device_ip')}${_fields.contains('port_number') ? ':${v('port_number')}' : ''}',
        ),
      if (d['vendor'] is String)
        ('Vendor', d['vendor'] == 'zk' ? 'ZKTeco' : 'Hikvision'),
      if (_fields.contains('connection_mode'))
        ('Connection', _mode(d['connection_mode'])),
      if (_fields.contains('device_status')) ('Status', v('device_status')),
      if (_fields.contains('pyzk_status')) ('Direct link', v('pyzk_status')),
      if (_fields.contains('adms_status')) ('Cloud (ADMS)', v('adms_status')),
      if (_fields.contains('user_count')) ('Users enrolled', v('user_count')),
      if (_fields.contains('record_count'))
        ('Records stored', v('record_count')),
      if (_fields.contains('firmware_version'))
        ('Firmware', v('firmware_version')),
      if (_fields.contains('serial_number') ||
          _fields.contains('device_serial'))
        (
          'Serial',
          d['serial_number'] is String
              ? v('serial_number')
              : v('device_serial'),
        ),
      if (_fields.contains('last_download_time'))
        ('Last download', v('last_download_time')),
      if (_fields.contains('last_online_time'))
        ('Last online', v('last_online_time')),
    ];
  }

  Future<void> _addDevice() async {
    final name = TextEditingController();
    final ip = TextEditingController();
    final port = TextEditingController();
    var vendor = 'zk';
    final hasVendor = _fields.contains('vendor');
    final ok = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (dialogContext, setDialog) => AlertDialog(
          title: const Text('Add device'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (hasVendor) ...[
                SegmentedButton<String>(
                  segments: const [
                    ButtonSegment(value: 'zk', label: Text('ZKTeco')),
                    ButtonSegment(value: 'hikvision', label: Text('Hikvision')),
                  ],
                  selected: {vendor},
                  onSelectionChanged: (v) => setDialog(() => vendor = v.first),
                ),
                const SizedBox(height: 8),
              ],
              TextField(
                controller: name,
                decoration: const InputDecoration(labelText: 'Name'),
              ),
              const SizedBox(height: 8),
              TextField(
                controller: ip,
                decoration: const InputDecoration(labelText: 'Device IP'),
              ),
              const SizedBox(height: 8),
              TextField(
                controller: port,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(
                  labelText: 'Port',
                  hintText: 'Leave empty for the default',
                ),
              ),
            ],
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(dialogContext, false),
              child: const Text('Cancel'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(dialogContext, true),
              child: const Text('Add'),
            ),
          ],
        ),
      ),
    );
    if (ok != true || !mounted) return;
    if (name.text.trim().isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Give the device a name to add it.')),
      );
      return;
    }
    try {
      await OdooSessionManager.callKwWithCompany({
        'model': _model,
        'method': 'create',
        'args': [
          {
            'name': name.text.trim(),
            if (_fields.contains('device_ip') && ip.text.trim().isNotEmpty)
              'device_ip': ip.text.trim(),
            if (hasVendor) 'vendor': vendor,
            if (_fields.contains('port_number') &&
                int.tryParse(port.text.trim()) != null)
              'port_number': int.parse(port.text.trim()),
          },
        ],
        'kwargs': {},
      });
      if (!mounted) return;
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(const SnackBar(content: Text('Device added')));
      _load();
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(odooUserMessage(error) ?? 'Could not add the device.'),
        ),
      );
    }
  }
}

String _mode(Object? value) => switch (value) {
  'direct' => 'Direct (PyZK / ISAPI)',
  'adms' => 'Cloud (ADMS push)',
  'push' => 'Push (Hikvision events)',
  'hybrid' => 'Hybrid',
  'biotime' => 'BioTime server',
  _ => value == null || value == false ? '—' : '$value',
};

class _DeviceCard extends StatelessWidget {
  const _DeviceCard({required this.device, required this.onTap});
  final Map<String, dynamic> device;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final status = device['device_status'] is String
        ? device['device_status'] as String
        : 'unknown';
    // Only a confirmed state gets a colour; "unknown" is not an alarm.
    final tone = switch (status) {
      'online' => KormiColors.success,
      'offline' => KormiColors.danger,
      _ => theme.colorScheme.onSurfaceVariant,
    };
    return KormiCard(
      onTap: onTap,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                width: 44,
                height: 44,
                decoration: BoxDecoration(
                  color: KormiColors.inkStrong,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: const Icon(
                  Icons.fingerprint_rounded,
                  color: Colors.white,
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      '${device['name']}',
                      style: theme.textTheme.titleMedium,
                    ),
                    if (device['device_ip'] is String)
                      Text(
                        '${device['device_ip']}',
                        style: theme.textTheme.bodySmall,
                      ),
                  ],
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(
                  horizontal: 10,
                  vertical: 4,
                ),
                decoration: BoxDecoration(
                  color: tone.withValues(alpha: 0.10),
                  borderRadius: BorderRadius.circular(20),
                ),
                child: Text(
                  status[0].toUpperCase() + status.substring(1),
                  style: theme.textTheme.labelMedium?.copyWith(
                    color: tone,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              _Stat(label: 'Users', value: '${device['user_count'] ?? '—'}'),
              const SizedBox(width: 10),
              _Stat(
                label: 'Records',
                value: '${device['record_count'] ?? '—'}',
              ),
              const SizedBox(width: 10),
              _Stat(
                label: device['vendor'] is String ? 'Vendor' : 'Mode',
                value: switch (device['vendor']) {
                  'zk' => 'ZKTeco',
                  'hikvision' => 'Hikvision',
                  _ => _mode(device['connection_mode']).split(' (').first,
                },
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _Stat extends StatelessWidget {
  const _Stat({required this.label, required this.value});
  final String label;
  final String value;

  @override
  Widget build(BuildContext context) => Expanded(
    child: Container(
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: Theme.of(
          context,
        ).colorScheme.surfaceContainerHighest.withValues(alpha: 0.5),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            value,
            style: Theme.of(context).textTheme.titleMedium,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
          ),
          Text(label, style: Theme.of(context).textTheme.bodySmall),
        ],
      ),
    ),
  );
}
