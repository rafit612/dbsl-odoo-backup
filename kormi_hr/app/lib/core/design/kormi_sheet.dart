import 'package:material_ui/material_ui.dart';

import 'kormi_tokens.dart';
import 'kormi_widgets.dart';

/// The one bottom sheet shell the app uses.
///
/// Every sheet gets the same shape: a grab handle, a plain-language title with
/// one line saying what the choice does, the content, then at most two actions
/// — a quiet one on the left and the real one on the right. Sheets used to be
/// hand-built per screen (hard-coded colours, "Group By" as a bare heading,
/// "Clear All / Apply"), which read like a developer screen rather than a
/// product.
class KormiSheet extends StatelessWidget {
  const KormiSheet({
    super.key,
    required this.title,
    required this.children,
    this.subtitle,
    this.primaryLabel,
    this.onPrimary,
    this.secondaryLabel,
    this.onSecondary,
    this.onClose,
    this.maxHeightFactor = 0.85,
  });

  final String title;
  final String? subtitle;
  final List<Widget> children;
  final String? primaryLabel;
  final VoidCallback? onPrimary;
  final String? secondaryLabel;
  final VoidCallback? onSecondary;
  final VoidCallback? onClose;

  /// Share of the screen height the sheet may take before its body scrolls.
  final double maxHeightFactor;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    return SafeArea(
      top: false,
      child: ConstrainedBox(
        constraints: BoxConstraints(
          maxHeight: MediaQuery.of(context).size.height * maxHeightFactor,
        ),
        child: Container(
          decoration: BoxDecoration(
            color: scheme.surface,
            borderRadius: KormiRadius.sheet,
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // The app theme draws the grab handle (showDragHandle).
              const SizedBox(height: KormiSpace.xxs),
              Padding(
                padding: const EdgeInsets.fromLTRB(
                  KormiSpace.lg,
                  0,
                  KormiSpace.xs,
                  0,
                ),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(title, style: theme.textTheme.titleLarge),
                          if (subtitle != null) ...[
                            const SizedBox(height: KormiSpace.xxs),
                            Text(
                              subtitle!,
                              style: theme.textTheme.bodySmall?.copyWith(
                                color: scheme.onSurfaceVariant,
                              ),
                            ),
                          ],
                        ],
                      ),
                    ),
                    IconButton(
                      tooltip: 'Close',
                      icon: const Icon(Icons.close_rounded),
                      color: scheme.onSurfaceVariant,
                      onPressed: onClose ?? () => Navigator.pop(context),
                    ),
                  ],
                ),
              ),
              Flexible(
                child: SingleChildScrollView(
                  padding: const EdgeInsets.fromLTRB(
                    KormiSpace.lg,
                    KormiSpace.md,
                    KormiSpace.lg,
                    0,
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: children,
                  ),
                ),
              ),
              if (primaryLabel != null || secondaryLabel != null)
                Padding(
                  padding: const EdgeInsets.fromLTRB(
                    KormiSpace.lg,
                    KormiSpace.md,
                    KormiSpace.lg,
                    KormiSpace.md,
                  ),
                  child: Row(
                    children: [
                      if (secondaryLabel != null)
                        Expanded(
                          child: KormiButton(
                            label: secondaryLabel!,
                            kind: KormiButtonKind.quiet,
                            onPressed: onSecondary,
                          ),
                        ),
                      if (secondaryLabel != null && primaryLabel != null)
                        const SizedBox(width: KormiSpace.sm),
                      if (primaryLabel != null)
                        Expanded(
                          flex: 2,
                          child: KormiButton(
                            label: primaryLabel!,
                            onPressed: onPrimary,
                          ),
                        ),
                    ],
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }
}

/// A small heading inside a sheet ("Group by", "Show only").
class KormiSheetLabel extends StatelessWidget {
  const KormiSheetLabel(this.text, {super.key});

  final String text;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.only(bottom: KormiSpace.xs),
      child: Text(
        text.toUpperCase(),
        style: theme.textTheme.labelSmall?.copyWith(
          color: theme.colorScheme.onSurfaceVariant,
          letterSpacing: 0.8,
          fontWeight: FontWeight.w700,
        ),
      ),
    );
  }
}

/// One tappable option. Selected reads as chosen at a glance (tick + brand
/// tint) without shouting, and unselected still looks tappable.
class KormiChoiceChip extends StatelessWidget {
  const KormiChoiceChip({
    super.key,
    required this.label,
    required this.selected,
    required this.onTap,
    this.icon,
  });

  final String label;
  final bool selected;
  final VoidCallback onTap;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    return Material(
      color: selected ? scheme.primary.withValues(alpha: 0.10) : scheme.surface,
      borderRadius: BorderRadius.circular(KormiRadius.pill),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(KormiRadius.pill),
        child: Container(
          padding: const EdgeInsets.symmetric(
            horizontal: KormiSpace.md,
            vertical: KormiSpace.sm,
          ),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(KormiRadius.pill),
            border: Border.all(
              color: selected ? scheme.primary : scheme.outlineVariant,
              width: selected ? 1.5 : 1,
            ),
          ),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(
                selected ? Icons.check_rounded : (icon ?? Icons.add_rounded),
                size: 18,
                color: selected ? scheme.primary : scheme.onSurfaceVariant,
              ),
              const SizedBox(width: KormiSpace.xs),
              Text(
                label,
                style: theme.textTheme.bodyMedium?.copyWith(
                  fontWeight: selected ? FontWeight.w700 : FontWeight.w500,
                  color: selected ? scheme.primary : scheme.onSurface,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// A chosen filter, with the way to take it off.
class KormiRemovableChip extends StatelessWidget {
  const KormiRemovableChip({
    super.key,
    required this.label,
    required this.onRemove,
  });

  final String label;
  final VoidCallback onRemove;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    return Container(
      padding: const EdgeInsets.only(
        left: KormiSpace.sm,
        right: KormiSpace.xxs,
        top: KormiSpace.xxs,
        bottom: KormiSpace.xxs,
      ),
      decoration: BoxDecoration(
        color: scheme.primary.withValues(alpha: 0.10),
        borderRadius: BorderRadius.circular(KormiRadius.pill),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(
            label,
            style: theme.textTheme.bodySmall?.copyWith(
              fontWeight: FontWeight.w600,
              color: scheme.onSurface,
            ),
          ),
          IconButton(
            tooltip: 'Remove $label',
            visualDensity: VisualDensity.compact,
            constraints: const BoxConstraints(minWidth: 28, minHeight: 28),
            padding: EdgeInsets.zero,
            iconSize: 16,
            color: scheme.onSurfaceVariant,
            icon: const Icon(Icons.close_rounded),
            onPressed: onRemove,
          ),
        ],
      ),
    );
  }
}
