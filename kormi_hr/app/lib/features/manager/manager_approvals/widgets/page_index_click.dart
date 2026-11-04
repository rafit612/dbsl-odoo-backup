import 'package:material_ui/material_ui.dart';
import '../../../../core/design/kormi_tokens.dart';

class CommonActivityTabSelector extends StatelessWidget {
  final List<String> tabs;
  final int selectedIndex;
  final ValueChanged<int> onChanged;
  final bool isDarkTheme;

  const CommonActivityTabSelector({
    super.key,
    required this.tabs,
    required this.selectedIndex,
    required this.onChanged,
    required this.isDarkTheme,
  });

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    // A segmented track (both reference kits use one): a sunk rail with the
    // current option lifted as a white pill in brand text. Sideways-scrollable,
    // because four options (with Statistics) outgrow a small phone.
    return SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      child: Container(
        padding: const EdgeInsets.all(4),
        decoration: BoxDecoration(
          color: isDarkTheme
              ? KormiColors.surfaceRaisedDark
              : KormiColors.surfaceSunk,
          borderRadius: BorderRadius.circular(999),
          border: Border.all(color: scheme.outlineVariant),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: List.generate(
            tabs.length,
            (index) => _ActivityTabItem(
              text: tabs[index],
              isSelected: selectedIndex == index,
              onTap: () => onChanged(index),
              isDarkTheme: isDarkTheme,
              index: index,
            ),
          ),
        ),
      ),
    );
  }
}

class _ActivityTabItem extends StatelessWidget {
  final String text;
  final bool isSelected;
  final VoidCallback onTap;
  final bool isDarkTheme;
  final int index;

  const _ActivityTabItem({
    required this.text,
    required this.isSelected,
    required this.onTap,
    required this.isDarkTheme,
    required this.index,
  });

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return InkWell(
      key: Key('activity_tab_$index'),
      onTap: onTap,
      borderRadius: BorderRadius.circular(999),
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 160),
        padding: const EdgeInsets.symmetric(vertical: 8, horizontal: 16),
        decoration: BoxDecoration(
          color: isSelected ? scheme.surface : Colors.transparent,
          borderRadius: BorderRadius.circular(999),
          boxShadow: isSelected ? KormiShadow.subtle : null,
        ),
        child: Text(
          text,
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
          style: TextStyle(
            fontSize: 14,
            fontWeight: isSelected ? FontWeight.w700 : FontWeight.w500,
            color: isSelected ? scheme.primary : scheme.onSurfaceVariant,
          ),
        ),
      ),
    );
  }
}
