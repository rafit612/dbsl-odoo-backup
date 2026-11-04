import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';
import 'login_layout.dart';

/// Account creation stays on the company's Odoo invitation page. An invitation
/// creates/activates credentials; HR permissions are still assigned by the server.
class AccountAccessScreen extends StatefulWidget {
  const AccountAccessScreen({super.key});
  @override
  State<AccountAccessScreen> createState() => _AccountAccessScreenState();
}

class _AccountAccessScreenState extends State<AccountAccessScreen> {
  final _form = GlobalKey<FormState>();
  final _link = TextEditingController();
  bool _busy = false;
  String? _error;
  @override
  void dispose() {
    _link.dispose();
    super.dispose();
  }

  Future<void> _open() async {
    if (!_form.currentState!.validate()) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      if (!await launchUrl(
        Uri.parse(_link.text.trim()),
        mode: LaunchMode.externalApplication,
      )) {
        throw StateError(
          'Unable to open your invitation. Please try your browser.',
        );
      }
    } catch (_) {
      if (mounted)
        setState(
          () => _error =
              'Could not open the invitation. Open the link from your HR email in your browser.',
        );
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => LoginLayout(
    title: 'Join your workplace',
    subtitle: 'Activate your account with the invitation from your HR team.',
    backButton: const SizedBox.shrink(),
    child: Form(
      key: _form,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          TextFormField(
            controller: _link,
            keyboardType: TextInputType.url,
            autocorrect: false,
            textInputAction: TextInputAction.go,
            decoration: const InputDecoration(
              labelText: 'Invitation link',
              hintText: 'https://your-company.com/web/signup?…',
              prefixIcon: Icon(Icons.link_rounded),
            ),
            validator: (value) {
              final uri = Uri.tryParse(value?.trim() ?? '');
              if (uri == null ||
                  !['https', 'http'].contains(uri.scheme) ||
                  uri.host.isEmpty ||
                  !uri.path.endsWith('/web/signup') ||
                  (uri.queryParameters['token'] ?? '').isEmpty) {
                return 'Paste the complete Odoo invitation link from your HR email.';
              }
              return null;
            },
            onFieldSubmitted: (_) {
              if (!_busy) _open();
            },
          ),
          const SizedBox(height: 20),
          LoginErrorDisplay(error: _error),
          LoginButton(
            text: 'Open invitation',
            isLoading: _busy,
            onPressed: _open,
          ),
          const SizedBox(height: 20),
          Text(
            'No invitation yet?',
            style: Theme.of(context).textTheme.titleMedium,
          ),
          const SizedBox(height: 8),
          const Text(
            'Ask your HR team for an account invitation and mobile access. After setting your password, return to kormiDotHRM and connect your workplace.',
          ),
          const SizedBox(height: 12),
          TextButton(
            onPressed: () => Navigator.pushNamed(context, '/server_setup'),
            child: const Text('Account already active? Sign in'),
          ),
        ],
      ),
    ),
  );
}
