import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:material_ui/material_ui.dart';

/// Reusable pagination controls widget with prev/next buttons and page info
class PaginationControls extends StatelessWidget {
  final bool canGoToPreviousPage;
  final bool canGoToNextPage;
  final VoidCallback onPreviousPage;
  final VoidCallback onNextPage;
  final String paginationText;
  final bool isDark;
  final ThemeData theme;

  const PaginationControls({
    super.key,
    required this.canGoToPreviousPage,
    required this.canGoToNextPage,
    required this.onPreviousPage,
    required this.onNextPage,
    required this.paginationText,
    required this.isDark,
    required this.theme,
  });

  @override
  Widget build(BuildContext context) {
    final Color disabled = isDark
        ? Colors.white.withOpacity(0.28)
        : Colors.black.withOpacity(0.28);
    final Color iconActive = theme.primaryColor;
    final Color iconInactive = disabled;

    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        /// Center pill displaying 1-2/2 style text
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 7),
          decoration: BoxDecoration(
            color: isDark ? KormiColors.surfaceRaisedDark : KormiColors.surface,
            borderRadius: BorderRadius.circular(18),
            border: Border.all(
              color: isDark
                  ? Colors.white.withOpacity(0.10)
                  : Colors.black.withOpacity(0.05),
            ),
            boxShadow: [
              BoxShadow(
                color: isDark
                    ? Colors.black.withOpacity(0.25)
                    : Colors.black.withOpacity(0.06),
                blurRadius: 10,
                offset: const Offset(0, 4),
              ),
            ],
          ),
          child: Text(
            paginationText,
            style: TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w600,
              color: isDark
                  ? Colors.white.withOpacity(0.9)
                  : KormiColors.inkBody,
            ),
          ),
        ),

        const SizedBox(width: 12),

        /// Prev chevron (to the right of pill as in screenshot)
        InkWell(
          onTap: canGoToPreviousPage ? onPreviousPage : null,
          customBorder: const CircleBorder(),
          child: Padding(
            padding: const EdgeInsets.all(4),
            child: Icon(
              Icons.chevron_left,
              size: 20,
              color: canGoToPreviousPage ? iconActive : iconInactive,
            ),
          ),
        ),

        const SizedBox(width: 6),

        /// Next chevron
        InkWell(
          onTap: canGoToNextPage ? onNextPage : null,
          customBorder: const CircleBorder(),
          child: Padding(
            padding: const EdgeInsets.all(4),
            child: Icon(
              Icons.chevron_right,
              size: 20,
              color: canGoToNextPage ? iconActive : iconInactive,
            ),
          ),
        ),
      ],
    );
  }
}

/// The same pill as [PaginationControls] shows, without the arrows.
///
/// Lists that grow as they are scrolled have nowhere to page back to, but
/// people still want to know how much of the list they are looking at, so
/// "1–20 / 61" stays.
class CountBadge extends StatelessWidget {
  const CountBadge({
    super.key,
    required this.text,
    required this.isDark,
    required this.theme,
  });

  final String text;
  final bool isDark;
  final ThemeData theme;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 7),
      decoration: BoxDecoration(
        color: isDark ? KormiColors.surfaceRaisedDark : KormiColors.surface,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(
          color: isDark
              ? Colors.white.withOpacity(0.10)
              : Colors.black.withOpacity(0.05),
        ),
        boxShadow: [
          BoxShadow(
            color: isDark
                ? Colors.black.withOpacity(0.25)
                : Colors.black.withOpacity(0.06),
            blurRadius: 10,
            offset: const Offset(0, 4),
          ),
        ],
      ),
      child: Text(
        text,
        style: TextStyle(
          fontSize: 12,
          fontWeight: FontWeight.w600,
          color: isDark ? Colors.white.withOpacity(0.9) : KormiColors.inkBody,
        ),
      ),
    );
  }
}
