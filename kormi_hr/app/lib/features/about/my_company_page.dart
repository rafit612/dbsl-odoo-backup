import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/design/kormi_widgets.dart';
import 'about_data.dart';

/// The company this account is connected to, from the Odoo database. Its own
/// page (owner's choice) instead of a section of About.
class MyCompanyPage extends StatefulWidget {
  const MyCompanyPage({super.key});

  @override
  State<MyCompanyPage> createState() => _MyCompanyPageState();
}

class _MyCompanyPageState extends State<MyCompanyPage> {
  late Future<AboutSnapshot> _snapshot = AboutSnapshot.load();

  Future<void> _open(String target) async {
    final uri = Uri.tryParse(target);
    if (uri == null || !['https', 'http', 'mailto', 'tel'].contains(uri.scheme))
      return;
    try {
      if (!await launchUrl(uri, mode: LaunchMode.externalApplication)) {
        throw StateError('No application');
      }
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
    appBar: AppBar(title: const Text('My company')),
    body: FutureBuilder<AboutSnapshot>(
      future: _snapshot,
      builder: (context, snapshot) {
        if (snapshot.connectionState != ConnectionState.done) {
          return const Center(child: CircularProgressIndicator());
        }
        final company = snapshot.data?.company ?? const <String, String>{};
        return RefreshIndicator(
          onRefresh: () async {
            setState(() => _snapshot = AboutSnapshot.load());
            await _snapshot;
          },
          child: ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
            children: [
              if (company.isEmpty)
                const KormiEmpty(
                  icon: Icons.apartment_rounded,
                  title: 'Company details unavailable',
                  body: 'Connect to your Odoo workplace to see them.',
                )
              else
                KormiCard(
                  child: _CompanyDetails(company: company, onOpen: _open),
                ),
            ],
          ),
        );
      },
    ),
  );
}

class _CompanyDetails extends StatelessWidget {
  const _CompanyDetails({required this.company, required this.onOpen});

  final Map<String, String> company;
  final ValueChanged<String> onOpen;

  Widget _link(IconData icon, String label, String url) => TextButton.icon(
    style: TextButton.styleFrom(
      alignment: Alignment.centerLeft,
      padding: const EdgeInsets.symmetric(vertical: 12),
    ),
    onPressed: () => onOpen(url),
    icon: Icon(icon, size: 19),
    label: Text(label, softWrap: true),
  );

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final website = company['website'];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(
          Icons.apartment_rounded,
          color: theme.colorScheme.primary,
          size: 30,
        ),
        const SizedBox(height: 12),
        Text(
          company['name'] ?? 'Your company',
          style: theme.textTheme.titleLarge,
        ),
        const SizedBox(height: 4),
        Text(
          'From your connected Odoo database.',
          style: theme.textTheme.bodySmall,
        ),
        if (company['address'] != null) ...[
          const SizedBox(height: 12),
          SelectableText(company['address']!),
        ],
        if (company['email'] != null)
          _link(
            Icons.alternate_email_rounded,
            company['email']!,
            'mailto:${company['email']}',
          ),
        if (company['phone'] != null)
          _link(
            Icons.phone_outlined,
            company['phone']!,
            'tel:${company['phone']}',
          ),
        if (website != null)
          _link(
            Icons.language_rounded,
            website,
            website.startsWith(RegExp(r'https?://'))
                ? website
                : 'https://$website',
          ),
      ],
    );
  }
}
