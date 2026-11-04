import 'package:material_ui/material_ui.dart';

import 'kormi_tokens.dart';
import 'kormi_type.dart';

/// The bottom bar: a floating rounded tray, one pill behind the current tab.
///
/// Material's NavigationBar paints a full-width slab with a pill indicator
/// the same colour as half the app. A tray that sits off the screen edge,
/// with only the selected tab carrying brand colour, tells you where you are
/// without a second glance and leaves the page itself the loudest thing.
class KormiNavigation extends StatelessWidget {
  const KormiNavigation({
    super.key,
    required this.index,
    required this.onChanged,
    required this.labels,
    required this.icons,
    this.badges,
  });

  final int index;
  final ValueChanged<int> onChanged;
  final List<String> labels;
  final List<IconData> icons;

  /// Optional count per tab (e.g. unread chats); 0 shows nothing.
  final List<int>? badges;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return SafeArea(
      top: false,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(
          KormiSpace.sm,
          0,
          KormiSpace.sm,
          KormiSpace.sm,
        ),
        child: Container(
          decoration: BoxDecoration(
            color: scheme.surface,
            borderRadius: KormiRadius.allXl,
            border: Border.all(color: scheme.outlineVariant),
            boxShadow: KormiShadow.card,
          ),
          padding: const EdgeInsets.symmetric(
            horizontal: KormiSpace.xs,
            vertical: KormiSpace.xs,
          ),
          child: Row(
            children: [
              for (var i = 0; i < labels.length; i++)
                Expanded(
                  child: _Tab(
                    icon: icons[i],
                    label: labels[i],
                    selected: i == index,
                    badge: badges != null && i < badges!.length
                        ? badges![i]
                        : 0,
                    onTap: () => onChanged(i),
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }
}

class _Tab extends StatelessWidget {
  const _Tab({
    required this.icon,
    required this.label,
    required this.selected,
    required this.onTap,
    this.badge = 0,
  });

  final int badge;

  final IconData icon;
  final String label;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final dark = Theme.of(context).brightness == Brightness.dark;
    final active = dark ? KormiColors.brandLift : KormiColors.brand;
    final quiet = scheme.onSurfaceVariant;
    return Semantics(
      selected: selected,
      button: true,
      label: label,
      child: InkWell(
        onTap: onTap,
        borderRadius: KormiRadius.allLg,
        child: AnimatedContainer(
          duration: const Duration(milliseconds: 180),
          curve: Curves.easeOut,
          padding: const EdgeInsets.symmetric(vertical: KormiSpace.xs),
          decoration: BoxDecoration(
            color: selected
                ? active.withValues(alpha: dark ? 0.18 : 0.10)
                : Colors.transparent,
            borderRadius: KormiRadius.allLg,
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Badge(
                isLabelVisible: badge > 0,
                label: Text(badge > 99 ? '99+' : '$badge'),
                child: Icon(icon, size: 22, color: selected ? active : quiet),
              ),
              const SizedBox(height: 2),
              Text(
                label,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                textAlign: TextAlign.center,
                style: KormiType.caption(color: selected ? active : quiet)
                    .copyWith(
                      fontSize: 11,
                      fontWeight: selected
                          ? KormiType.semibold
                          : KormiType.regular,
                    ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
