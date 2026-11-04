import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:kormi_hr/core/design/kormi_widgets.dart';
import 'package:kormi_hr/core/services/odoo_session_manager.dart';
import 'user_type_role_check_provider.dart';

/// Shown when the account that just signed in has nothing it may see: a
/// portal user without a Mobile Access Grant.
///
/// The button really signs out. It used to only close the dialog, which left
/// the app signed in as that account — and the next person to sign in was
/// then judged by the previous account's permissions (an administrator landed
/// on the portal shell).
class WidgetShowRoleTypeDialog extends StatefulWidget {
  const WidgetShowRoleTypeDialog({super.key});

  @override
  State<WidgetShowRoleTypeDialog> createState() =>
      _WidgetShowRoleTypeDialogState();
}

class _WidgetShowRoleTypeDialogState extends State<WidgetShowRoleTypeDialog> {
  bool _busy = false;

  Future<void> _signOut() async {
    setState(() => _busy = true);
    final role = context.read<UserTypeRoleCheckProvider>();
    try {
      await OdooSessionManager.logout();
    } catch (_) {
      // Already signed out server-side: the local session still goes.
    }
    await role.clearOnLogout();
    if (mounted) Navigator.of(context, rootNavigator: true).pop();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    return Dialog(
      insetPadding: const EdgeInsets.symmetric(horizontal: KormiSpace.lg),
      shape: RoundedRectangleBorder(borderRadius: KormiRadius.allXl),
      child: Padding(
        padding: const EdgeInsets.all(KormiSpace.lg),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              width: 44,
              height: 44,
              alignment: Alignment.center,
              decoration: BoxDecoration(
                color: scheme.primary.withValues(alpha: 0.10),
                shape: BoxShape.circle,
              ),
              child: Icon(
                Icons.lock_outline_rounded,
                color: scheme.primary,
                size: 24,
              ),
            ),
            const SizedBox(height: KormiSpace.md),
            Text('No mobile access yet', style: theme.textTheme.titleLarge),
            const SizedBox(height: KormiSpace.xs),
            Text(
              'This account has no Mobile Access Grant, so there is nothing '
              'for it to open here. Ask HR to set one up, then sign in again.',
              style: theme.textTheme.bodyMedium?.copyWith(
                color: scheme.onSurfaceVariant,
              ),
            ),
            const SizedBox(height: KormiSpace.lg),
            KormiButton(
              label: 'Back to sign in',
              busy: _busy,
              onPressed: _busy ? null : _signOut,
            ),
          ],
        ),
      ),
    );
  }
}
