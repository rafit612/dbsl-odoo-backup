import 'package:material_ui/material_ui.dart';

import '../../../core/const/all_design.dart';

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
  Widget build(BuildContext context) => SingleChildScrollView(
    scrollDirection: Axis.horizontal,
    child: Padding(
      padding: const EdgeInsets.symmetric(vertical: 8),
      child: Row(
        children: [
          for (var i = 0; i < tabs.length; i++)
            Padding(
              padding: const EdgeInsets.only(right: 8),
              child: ChoiceChip(
                key: Key('activity_tab_$i'),
                label: Text(tabs[i]),
                selected: selectedIndex == i,
                onSelected: (_) => onChanged(i),
                padding: const EdgeInsets.symmetric(
                  horizontal: 12,
                  vertical: 10,
                ),
              ),
            ),
        ],
      ),
    ),
  );
}
