import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';
import '../../core/design/kormi_brand.dart';
import '../../core/design/kormi_widgets.dart';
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
    appBar: AppBar(title: const Text('About Kormi HR')),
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
                    ],
                  ),
                ),
                if (snapshot.company.isNotEmpty) ...[
                  const SizedBox(height: 24),
                  _heading(
                    context,
                    'Your workplace',
                    'Company information from your connected Odoo database.',
                  ),
                  KormiCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          snapshot.company['name'] ?? 'Your company',
                          style: theme.textTheme.titleLarge,
                        ),
                        if (snapshot.company['address'] != null) ...[
                          const SizedBox(height: 8),
                          SelectableText(snapshot.company['address']!),
                        ],
                        if (snapshot.company['email'] != null)
                          _link(
                            context,
                            Icons.alternate_email_rounded,
                            snapshot.company['email']!,
                            'mailto:${snapshot.company['email']}',
                          ),
                        if (snapshot.company['phone'] != null)
                          _link(
                            context,
                            Icons.phone_outlined,
                            snapshot.company['phone']!,
                            'tel:${snapshot.company['phone']}',
                          ),
                        if (snapshot.company['website'] != null)
                          _link(
                            context,
                            Icons.language_rounded,
                            snapshot.company['website']!,
                            snapshot.company['website']!.startsWith(
                                  RegExp(r'https?://'),
                                )
                                ? snapshot.company['website']!
                                : 'https://${snapshot.company['website']}',
                          ),
                      ],
                    ),
                  ),
                ],
                const SizedBox(height: 24),
                _heading(
                  context,
                  'Connected modules',
                  'Extend your Odoo workplace with Dot BD attendance modules.',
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
                            module.id.contains('zkteco_hikvision')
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
                                : snapshot.modules[module.id] == false
                                ? 'Not installed'
                                : 'Not checked',
                            tone: snapshot.modules[module.id] == true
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
                            snapshot.modules[module.id] == true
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
                  'The people behind Kormi HR.',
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
                TextButton.icon(
                  icon: const Icon(Icons.description_outlined),
                  onPressed: () => showLicensePage(
                    context: context,
                    applicationName: 'Kormi HR',
                    applicationLegalese:
                        'Based on Mobo Employee and Mobo Attendance by Cybrosys Technologies. Third-party components retain their original licenses and notices.',
                  ),
                  label: const Text('Open-source acknowledgements'),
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
