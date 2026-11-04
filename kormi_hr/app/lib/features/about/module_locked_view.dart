import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import 'about_data.dart';
import 'about_page.dart';

/// Shown in place of a feature whose Dot BD module is not installed on this
/// Odoo: what the module adds, and how to get it (WhatsApp / e-mail).
class ModuleLockedView extends StatelessWidget {
  const ModuleLockedView({super.key, required this.moduleId, this.onRetry});
  final String moduleId;
  final VoidCallback? onRetry;

  Future<void> _open(BuildContext context, String target) async {
    final uri = Uri.tryParse(target);
    if (uri == null) return;
    try {
      if (!await launchUrl(uri, mode: LaunchMode.externalApplication))
        throw StateError('none');
    } catch (_) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Could not open this link. Please try again.'),
          ),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final module = kormiModules.firstWhere((m) => m.id == moduleId);
    return Center(
      child: SingleChildScrollView(
        padding: const EdgeInsets.all(24),
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 520),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Icon(
                    Icons.lock_outline_rounded,
                    color: theme.colorScheme.primary,
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(module.name, style: theme.textTheme.titleLarge),
                  ),
                ],
              ),
              const SizedBox(height: 6),
              Text(
                'Not installed on your Odoo',
                style: theme.textTheme.titleSmall?.copyWith(
                  color: theme.colorScheme.primary,
                ),
              ),
              const SizedBox(height: 12),
              Text(module.description, style: theme.textTheme.bodyMedium),
              const SizedBox(height: 12),
              for (final benefit in module.benefits)
                Padding(
                  padding: const EdgeInsets.only(bottom: 6),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Icon(
                        Icons.check_circle_outline_rounded,
                        size: 18,
                        color: theme.colorScheme.secondary,
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(benefit, style: theme.textTheme.bodySmall),
                      ),
                    ],
                  ),
                ),
              const SizedBox(height: 8),
              Text(
                'Ask us to add it to your Odoo:',
                style: theme.textTheme.bodySmall,
              ),
              GetModuleButtons(
                module: module,
                onOpen: (t) => _open(context, t),
              ),
              if (onRetry != null)
                Padding(
                  padding: const EdgeInsets.only(top: 12),
                  child: TextButton.icon(
                    onPressed: onRetry,
                    icon: const Icon(Icons.refresh_rounded),
                    label: const Text('Check again'),
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }
}
