import 'package:material_ui/material_ui.dart';

import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:kormi_hr/core/design/kormi_ui.dart';
import 'hik_home_page.dart';
import 'hik_people_pages.dart';
import 'hik_service.dart';
import 'hik_ui.dart';

/// The "Hikvision terminals" rows of the More page. Shown only when the server has the latest Hikvision module
/// (Odoo) or the latest HRTIME plugin (TimeTrex) AND the signed-in user is an administrator of the terminals.
/// Everyone else, and older servers, see nothing.
class HikEntries extends StatefulWidget {
  const HikEntries({super.key, required this.backend});
  final HikBackend backend;
  @override
  State<HikEntries> createState() => _HikEntriesState();
}

class _HikEntriesState extends State<HikEntries> {
  HikAccess? _access;

  @override
  void initState() {
    super.initState();
    HikService.backend = widget.backend;
    HikService.access().then((a) {
      if (mounted) setState(() => _access = a);
    });
  }

  @override
  Widget build(BuildContext context) {
    final a = _access;
    if (a == null) return const SizedBox.shrink();
    final update = a.updateText;
    if (update != null) {
      return Padding(
        padding: const EdgeInsets.only(bottom: KormiSpace.lg),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const KormiSectionHeader(title: 'Hikvision terminals'),
            KormiInsightRow(
              icon: Icons.system_update_alt_rounded,
              tone: KormiColors.warning,
              title: 'Update needed',
              subtitle: update,
              onTap: () => showDialog<void>(
                context: context,
                builder: (c) => AlertDialog(
                  title: const Text('Update needed'),
                  content: SingleChildScrollView(
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(update),
                        if (a.updateFeatures.isNotEmpty) ...[
                          const SizedBox(height: 12),
                          const Text('What the new version brings:', style: TextStyle(fontWeight: FontWeight.w600)),
                          const SizedBox(height: 4),
                          for (final f in a.updateFeatures)
                            Padding(padding: const EdgeInsets.only(top: 4), child: Text('•  $f')),
                        ],
                        const SizedBox(height: 12),
                        const Text('Everything else in the app keeps working with the version you have now.'),
                      ],
                    ),
                  ),
                  actions: [TextButton(onPressed: () => Navigator.pop(c), child: const Text('OK'))],
                ),
              ),
            ),
          ],
        ),
      );
    }
    void open(Widget page) {
      HikService.backend = widget.backend;
      Navigator.of(context).push(MaterialPageRoute(builder: (_) => page));
    }

    return Padding(
      padding: const EdgeInsets.only(bottom: KormiSpace.lg),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const KormiSectionHeader(title: 'Hikvision terminals'),
          KormiInsightRow(
            icon: Icons.router_rounded,
            tone: KormiColors.brand,
            title: 'Terminals',
            subtitle: 'Status, connect (ISUP), people, fingers, cards, faces, punches, settings',
            onTap: () => open(const HikHomePage()),
          ),
          const SizedBox(height: KormiSpace.xs),
          KormiInsightRow(
            icon: Icons.badge_rounded,
            tone: KormiColors.success,
            title: 'Employees on terminals',
            subtitle: 'Linked or not, which terminals; link, unlink, block',
            onTap: () => open(const HikEmployeesPage()),
          ),
          if (a.has('notify')) ...[
            const SizedBox(height: KormiSpace.xs),
            KormiInsightRow(
              icon: Icons.notifications_active_rounded,
              tone: KormiColors.warning,
              title: 'Terminal alerts',
              subtitle: 'Choose what you are told about',
              onTap: () => open(const HikNotifyPage()),
            ),
          ],
        ],
      ),
    );
  }
}

/// Each user chooses which terminal events they are told about (offline, back online, new terminal, storage, clock,
/// door, tamper, unknown person, punch not saved, fingers / cards changed).
class HikNotifyPage extends StatelessWidget {
  const HikNotifyPage({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Terminal alerts')),
      body: HikLoader<Map<String, dynamic>>(
        load: () async {
          final uid = await HikService.backend?.userId?.call();
          if (uid == null) throw const HikException('Sign in first.');
          final meta = await HikService.map(
            HikService.call(
              'res.users',
              'fields_get',
              kwargs: {
                'attributes': ['string', 'type'],
              },
            ),
          );
          final keys = meta.keys.where((k) => k.startsWith('hik_notify_')).toList()..sort();
          final rows = HikService.rows(
            await HikService.call(
              'res.users',
              'read',
              args: [
                [uid],
                keys,
              ],
            ),
          );
          return {'uid': uid, 'meta': meta, 'keys': keys, 'row': rows.isEmpty ? <String, dynamic>{} : rows.first};
        },
        builder: (context, d, reload) {
          final meta = d['meta'] as Map<String, dynamic>;
          final row = d['row'] as Map<String, dynamic>;
          return ListView(
            padding: const EdgeInsets.all(16),
            children: [
              HikSection(
                title: 'Tell me when',
                hint: 'A pop-up and a message in the Inbox; push on this phone where set up.',
                children: [
                  for (final k in (d['keys'] as List).cast<String>())
                    SwitchListTile(
                      contentPadding: EdgeInsets.zero,
                      title: Text('${(meta[k] as Map)['string']}'),
                      value: row[k] == true,
                      onChanged: (v) async {
                        await hikRun(
                          context,
                          () => HikService.call(
                            'res.users',
                            'write',
                            args: [
                              [d['uid']],
                              {k: v},
                            ],
                          ),
                          done: 'Saved.',
                        );
                        await reload();
                      },
                    ),
                ],
              ),
            ],
          );
        },
      ),
    );
  }
}
