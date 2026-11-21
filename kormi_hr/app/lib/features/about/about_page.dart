import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';
import '../../core/design/kormi_brand.dart';
import '../../core/design/kormi_widgets.dart';
import '../../core/services/odoo_session_manager.dart';
import 'about_data.dart';

class AboutPage extends StatefulWidget {
  const AboutPage({super.key});
  @override
  State<AboutPage> createState() => _AboutPageState();
}

class _AboutPageState extends State<AboutPage> {
  late Future<AboutSnapshot> _snapshot;
  @override
  void initState() {
    super.initState();
    _snapshot = AboutSnapshot.load();
    // Module links point to the Odoo Apps Store page of this server's version.
    OdooSessionManager.serverMajorVersion().then((v) {
      if (mounted) setState(() => kormiServerMajor = v);
    });
  }

  Future<void> _refresh() async {
    setState(() => _snapshot = AboutSnapshot.load());
    await _snapshot;
  }

  Future<void> _open(String target) async {
    final uri = Uri.tryParse(target);
    if (uri == null ||
        !['https', 'http', 'mailto', 'tel'].contains(uri.scheme)) {
      return;
    }
    try {
      final opened = await launchUrl(uri, mode: LaunchMode.externalApplication);
      if (!opened) throw StateError('No application');
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Could not open this link. Please try again.'),
          ),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('About kormiDotHRM')),
    body: FutureBuilder<AboutSnapshot>(
      future: _snapshot,
      builder: (context, snapshot) => RefreshIndicator(
        onRefresh: _refresh,
        child: AboutContent(
          snapshot: snapshot.data ?? const AboutSnapshot(),
          onOpen: _open,
          checking: snapshot.connectionState != ConnectionState.done,
          onRetry: _refresh,
        ),
      ),
    ),
  );
}

/// Kept independent of transport so phone/tablet and large-text layouts can be
/// rendered and tested without an Odoo session or any external navigation.
class AboutContent extends StatelessWidget {
  const AboutContent({
    super.key,
    required this.snapshot,
    required this.onOpen,
    this.checking = false,
    this.onRetry,
  });
  final AboutSnapshot snapshot;
  final ValueChanged<String> onOpen;
  final bool checking;
  final VoidCallback? onRetry;
  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
      children: [
        Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 800),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                KormiCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      KormiWordmark(
                        onDark: theme.brightness == Brightness.dark,
                      ),
                      const SizedBox(height: 24),
                      Text(
                        'Your people. Your time.\nOne place.',
                        style: theme.textTheme.headlineMedium,
                      ),
                      const SizedBox(height: 12),
                      Text(
                        'Attendance, time off and your team, connected to your Odoo workplace.',
                        style: theme.textTheme.bodyLarge?.copyWith(
                          color: theme.colorScheme.onSurfaceVariant,
                        ),
                      ),
                      const SizedBox(height: 10),
                      Text(
                        'kormiDotHRM is built on Odoo ERP.',
                        style: theme.textTheme.bodyMedium?.copyWith(
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 24),
                FeatureCatalog(
                  snapshot: snapshot,
                  checking: checking,
                  onOpen: onOpen,
                ),
                const SizedBox(height: 28),
                _heading(
                  context,
                  'Connected modules',
                  'Extend your Odoo workplace with Dot BD modules: attendance devices, chat and calls, and AI.',
                ),
                if (checking)
                  const Padding(
                    padding: EdgeInsets.only(bottom: 16),
                    child: LinearProgressIndicator(),
                  ),
                if (snapshot.notice != null)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 12),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          snapshot.notice!,
                          style: theme.textTheme.bodySmall,
                        ),
                        if (onRetry != null)
                          TextButton.icon(
                            onPressed: onRetry,
                            icon: const Icon(Icons.refresh_rounded),
                            label: const Text('Check again'),
                          ),
                      ],
                    ),
                  ),
                for (final module in kormiModules)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 12),
                    child: KormiCard(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Icon(
                            module.id == 'dotbd_kormi_chat'
                                ? Icons.forum_outlined
                                : module.id == 'dotbd_kormi_ai'
                                ? Icons.auto_awesome_outlined
                                : module.id.contains('zkteco_hikvision')
                                ? Icons.hub_outlined
                                : Icons.fingerprint_rounded,
                            color: theme.colorScheme.secondary,
                            size: 26,
                          ),
                          const SizedBox(height: 12),
                          Text(module.name, style: theme.textTheme.titleMedium),
                          const SizedBox(height: 10),
                          KormiStatusPill(
                            label: checking
                                ? 'Checking…'
                                : snapshot.modules[module.id] == true
                                ? 'Installed'
                                : snapshot.includedViaCombined(module.id)
                                ? 'Included in ZKTeco + Hikvision'
                                : snapshot.modules[module.id] == false
                                ? 'Not installed'
                                : 'Not checked',
                            tone: snapshot.unlocked(module.id)
                                ? KormiTone.success
                                : KormiTone.neutral,
                          ),
                          const SizedBox(height: 12),
                          Text(
                            module.description,
                            style: theme.textTheme.bodyMedium,
                          ),
                          const SizedBox(height: 10),
                          Text(
                            snapshot.unlocked(module.id)
                                ? 'Unlocked in this app'
                                : 'Install it to unlock in this app',
                            style: theme.textTheme.titleSmall?.copyWith(
                              color: theme.colorScheme.onSurface,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                          const SizedBox(height: 6),
                          for (final benefit in module.benefits)
                            Padding(
                              padding: const EdgeInsets.only(bottom: 4),
                              child: Row(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Icon(
                                    Icons.check_circle_outline_rounded,
                                    size: 16,
                                    color: theme.colorScheme.secondary,
                                  ),
                                  const SizedBox(width: 8),
                                  Expanded(
                                    child: Text(
                                      benefit,
                                      style: theme.textTheme.bodySmall,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          const SizedBox(height: 6),
                          SelectableText(
                            module.id,
                            style: theme.textTheme.bodySmall,
                          ),
                          const SizedBox(height: 12),
                          OutlinedButton.icon(
                            onPressed: () => onOpen(module.url),
                            icon: const Icon(
                              Icons.open_in_new_rounded,
                              size: 18,
                            ),
                            label: const Text('View on Odoo Apps'),
                          ),
                          if (!checking && !snapshot.unlocked(module.id))
                            GetModuleButtons(module: module, onOpen: onOpen),
                        ],
                      ),
                    ),
                  ),
                Text(
                  'Available features depend on the installed modules and your access permissions. A module being installed does not enable every feature for every account.',
                  style: theme.textTheme.bodySmall,
                ),
                const SizedBox(height: 12),
                OutlinedButton.icon(
                  onPressed: () => onOpen(kormiLinks['All Odoo modules']!),
                  icon: const Icon(Icons.apps_rounded),
                  label: const Text('Explore all our Odoo modules'),
                ),
                const SizedBox(height: 28),
                _heading(
                  context,
                  'Made by Dot BD',
                  'The people behind kormiDotHRM.',
                ),
                KormiCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Dot BD Solutions Limited',
                        style: theme.textTheme.titleLarge,
                      ),
                      const SizedBox(height: 12),
                      const SelectableText('Author: Rafiur Rahman Rafit'),
                      const SizedBox(height: 4),
                      const Text('Licensed under LGPL-3'),
                      const SizedBox(height: 16),
                      _link(
                        context,
                        Icons.language_rounded,
                        'www.dotbdsolutions.com',
                        kormiLinks['Website']!,
                      ),
                      _link(
                        context,
                        Icons.mail_outline_rounded,
                        'info@dotbdsolutions.com',
                        kormiLinks['Email']!,
                      ),
                      _link(
                        context,
                        Icons.person_outline_rounded,
                        'Rafiur Rahman Rafit',
                        kormiLinks['Author website']!,
                      ),
                      const Divider(height: 28),
                      Wrap(
                        spacing: 8,
                        runSpacing: 8,
                        children: [
                          for (final name in [
                            'LinkedIn',
                            'YouTube',
                            'Facebook',
                          ])
                            OutlinedButton(
                              onPressed: () => onOpen(kormiLinks[name]!),
                              child: Text(name),
                            ),
                        ],
                      ),
                      const SizedBox(height: 20),
                      const SelectableText(
                        'Copyright © 2025 Dot BD Solutions Limited. All rights reserved.',
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),
                // Owner's choice: one line at the end, no separate page.
                Padding(
                  padding: const EdgeInsets.only(top: 8),
                  child: Text(
                    'Built with open source from Cybrosys Technologies. Thank you.',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  Widget _heading(BuildContext context, String title, String body) => Padding(
    padding: const EdgeInsets.only(bottom: 16),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(title, style: Theme.of(context).textTheme.titleLarge),
        const SizedBox(height: 6),
        Text(body, style: Theme.of(context).textTheme.bodySmall),
      ],
    ),
  );
  Widget _link(BuildContext context, IconData icon, String label, String url) =>
      TextButton.icon(
        style: TextButton.styleFrom(
          alignment: Alignment.centerLeft,
          padding: const EdgeInsets.symmetric(vertical: 12),
        ),
        onPressed: () => onOpen(url),
        icon: Icon(icon, size: 19),
        label: Text(label, softWrap: true),
      );
}

/// WhatsApp and e-mail for getting a module that is not installed.
class GetModuleButtons extends StatelessWidget {
  const GetModuleButtons({
    super.key,
    required this.module,
    required this.onOpen,
  });
  final KormiModuleInfo module;
  final ValueChanged<String> onOpen;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(top: 8),
    child: Wrap(
      spacing: 8,
      runSpacing: 8,
      children: [
        FilledButton.icon(
          onPressed: () => onOpen(kormiWhatsAppLink(module.name)),
          icon: const Icon(Icons.chat_rounded, size: 18),
          label: const Text('WhatsApp $kormiSalesWhatsApp'),
        ),
        OutlinedButton.icon(
          onPressed: () => onOpen(kormiEmailLink(module.name)),
          icon: const Icon(Icons.mail_outline_rounded, size: 18),
          label: const Text(kormiSalesEmail),
        ),
      ],
    ),
  );
}

/// Everything Kormi HR can do, grouped by area: what this workplace has, and
/// for the rest, exactly why not (Odoo version, edition, an Odoo app, a
/// setting, or one of our modules — with how to get it).
class FeatureCatalog extends StatelessWidget {
  const FeatureCatalog({
    super.key,
    required this.snapshot,
    required this.checking,
    required this.onOpen,
  });
  final AboutSnapshot snapshot;
  final bool checking;
  final ValueChanged<String> onOpen;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final statuses = {for (final f in kormiFeatures) f: snapshot.status(f)};
    final have = statuses.values.where((s) => s.available).length;
    final areas = <String>[
      for (final f in kormiFeatures)
        if (!kormiFeatures
            .takeWhile((g) => g != f)
            .any((g) => g.area == f.area))
          f.area,
    ];
    final missing = <KormiModuleInfo>{
      for (final s in statuses.values)
        if (s.module != null) s.module!,
    };
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text('What you get', style: theme.textTheme.titleLarge),
        const SizedBox(height: 6),
        Text(
          checking
              ? 'Checking your Odoo…'
              : snapshot.known
              ? 'Connected to Odoo ${snapshot.odooVersion} · '
                    '${snapshot.edition == 'enterprise' ? 'Enterprise' : 'Community'}. '
                    'You have $have of ${kormiFeatures.length} features.'
              : 'Update the Kormi HR module in Odoo to see which features this workplace has.',
          style: theme.textTheme.bodySmall,
        ),
        const SizedBox(height: 12),
        for (final area in areas)
          Padding(
            padding: const EdgeInsets.only(bottom: 12),
            child: KormiCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(area, style: theme.textTheme.titleMedium),
                  const SizedBox(height: 8),
                  for (final f in kormiFeatures.where((f) => f.area == area))
                    Padding(
                      padding: const EdgeInsets.symmetric(vertical: 5),
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Icon(
                            statuses[f]!.available
                                ? Icons.check_circle_rounded
                                : Icons.lock_outline_rounded,
                            size: 18,
                            color: statuses[f]!.available
                                ? const Color(0xFF16A34A)
                                : theme.colorScheme.onSurfaceVariant,
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  f.title,
                                  style: theme.textTheme.bodyMedium,
                                ),
                                if (!statuses[f]!.available && !checking)
                                  Text(
                                    statuses[f]!.reason ?? '',
                                    style: theme.textTheme.bodySmall?.copyWith(
                                      color: statuses[f]!.module != null
                                          ? theme.colorScheme.primary
                                          : theme.colorScheme.onSurfaceVariant,
                                    ),
                                  ),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ),
                ],
              ),
            ),
          ),
        if (!checking && missing.isNotEmpty)
          KormiCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Unlock more', style: theme.textTheme.titleMedium),
                const SizedBox(height: 6),
                Text(
                  'Not installed on your Odoo: ${missing.map((m) => m.name).join(', ')}. '
                  'Talk to us to add ${missing.length == 1 ? 'it' : 'them'}.',
                  style: theme.textTheme.bodySmall,
                ),
                GetModuleButtons(
                  module: missing.length == 1
                      ? missing.first
                      : KormiModuleInfo(
                          '',
                          missing.map((m) => m.name).join(' and '),
                          '',
                          const [],
                        ),
                  onOpen: onOpen,
                ),
              ],
            ),
          ),
      ],
    );
  }
}
