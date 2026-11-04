import 'package:material_ui/material_ui.dart';

import '../../core/design/kormi_tokens.dart';
import '../../core/design/kormi_type.dart';

/// A titled group of rows (Settings and friends), in the v2 grouped-list
/// style: an upper-case caption above a bordered tray, like the kits'
/// "ACCOUNT / SETTINGS" profile lists. Same API as before, so every caller
/// picks the new look up without changes.
class SectionCard extends StatelessWidget {
  final String title;

  /// Kept for API compatibility; the caption carries the meaning now and a
  /// row's own leading icon identifies each setting.
  final List<List<dynamic>> icon;
  final List<Widget> children;
  final Widget? headerTrailing;

  const SectionCard({
    super.key,
    required this.title,
    required this.icon,
    required this.children,
    this.headerTrailing,
  });

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(4, 0, 0, KormiSpace.xs),
          child: Row(
            children: [
              Expanded(
                child: Text(
                  title.toUpperCase(),
                  style: KormiType.caption(color: scheme.onSurfaceVariant)
                      .copyWith(
                        fontWeight: KormiType.semibold,
                        letterSpacing: 1.1,
                      ),
                  overflow: TextOverflow.ellipsis,
                  maxLines: 1,
                ),
              ),
              if (headerTrailing != null) headerTrailing!,
            ],
          ),
        ),
        Container(
          decoration: BoxDecoration(
            color: scheme.surface,
            borderRadius: KormiRadius.allLg,
            border: Border.all(color: scheme.outlineVariant),
          ),
          clipBehavior: Clip.antiAlias,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            mainAxisSize: MainAxisSize.min,
            children: children,
          ),
        ),
      ],
    );
  }
}
