import 'package:material_ui/material_ui.dart';
import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:kormi_hr/core/design/kormi_type.dart';

/// One person in the Team list, as a compact directory row: avatar, name,
/// job in the brand's green, and one line of contact detail.
///
/// Callers pass "-" (and Odoo passes `false`) for a missing field; both are
/// treated as absent, so a row never shows a column of dashes.
class WidgetEmployeeCard extends StatelessWidget {
  final Widget? child;
  final String? employeeName;
  final String? employeeJob;
  final String? employeePhone;
  final String? employeeEmail;

  const WidgetEmployeeCard({
    super.key,
    required this.child,
    required this.employeeName,
    required this.employeeJob,
    required this.employeePhone,
    required this.employeeEmail,
  });

  static String? _clean(String? v) {
    final t = v?.trim();
    if (t == null || t.isEmpty || t == '-' || t == 'false') return null;
    return t;
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final name = _clean(employeeName) ?? 'Employee';
    final job = _clean(employeeJob);
    final email = _clean(employeeEmail);
    final phone = _clean(employeePhone);
    return Container(
      margin: const EdgeInsets.only(bottom: KormiSpace.xs),
      padding: const EdgeInsets.all(KormiSpace.sm),
      decoration: BoxDecoration(
        color: scheme.surface,
        borderRadius: KormiRadius.allLg,
        border: Border.all(color: scheme.outlineVariant),
      ),
      child: Row(
        children: [
          ClipRRect(
            borderRadius: BorderRadius.circular(14),
            child: SizedBox.square(dimension: 52, child: child),
          ),
          const SizedBox(width: KormiSpace.sm),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  name,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: KormiType.bodyStrong(color: scheme.onSurface),
                ),
                if (job != null)
                  Text(
                    job,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: KormiType.caption(
                      color: KormiColors.success,
                    ).copyWith(fontWeight: KormiType.semibold),
                  ),
                if (email != null || phone != null) ...[
                  const SizedBox(height: 4),
                  Wrap(
                    spacing: KormiSpace.sm,
                    runSpacing: 2,
                    children: [
                      if (email != null)
                        _Meta(icon: Icons.mail_outline_rounded, text: email),
                      if (phone != null)
                        _Meta(icon: Icons.phone_outlined, text: phone),
                    ],
                  ),
                ],
              ],
            ),
          ),
          Icon(Icons.chevron_right_rounded, color: scheme.onSurfaceVariant),
        ],
      ),
    );
  }
}

class _Meta extends StatelessWidget {
  const _Meta({required this.icon, required this.text});

  final IconData icon;
  final String text;

  @override
  Widget build(BuildContext context) {
    final muted = Theme.of(context).colorScheme.onSurfaceVariant;
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(icon, size: 14, color: muted),
        const SizedBox(width: 4),
        Flexible(
          child: Text(
            text,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: KormiType.caption(color: muted),
          ),
        ),
      ],
    );
  }
}
