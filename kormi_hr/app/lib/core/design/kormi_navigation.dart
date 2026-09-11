import 'package:flutter/material.dart';

class KormiNavigation extends StatelessWidget {
  const KormiNavigation({
    super.key,
    required this.index,
    required this.onChanged,
    required this.labels,
    required this.icons,
  });
  final int index;
  final ValueChanged<int> onChanged;
  final List<String> labels;
  final List<IconData> icons;
  @override
  Widget build(BuildContext context) => DecoratedBox(
    decoration: BoxDecoration(
      border: Border(
        top: BorderSide(color: Theme.of(context).colorScheme.outlineVariant),
      ),
    ),
    child: NavigationBar(
      selectedIndex: index,
      onDestinationSelected: onChanged,
      destinations: List.generate(
        labels.length,
        (i) => NavigationDestination(
          icon: Icon(icons[i], size: 23),
          label: labels[i],
        ),
      ),
    ),
  );
}
