import 'package:material_ui/material_ui.dart';
import 'package:hugeicons/hugeicons.dart';
import 'package:kormi_hr/core/const/all_design.dart';

class WidgetSearchBarPage extends StatelessWidget {
  final List<List<dynamic>>? leftIcon;
  final List<List<dynamic>> rightIcon;
  final double iconSize;
  final Color iconColor;
  final TextEditingController controller;
  final dynamic provider;
  final bool isDarkTheme;
  final String hintText;
  final VoidCallback? onTap;
  final VoidCallback? clearfield;

  const WidgetSearchBarPage({
    super.key,
    this.leftIcon,
    required this.rightIcon,
    required this.iconSize,
    required this.iconColor,
    required this.controller,
    required this.provider,
    required this.isDarkTheme,
    required this.hintText,
    this.onTap,
    this.clearfield,
  });

  @override
  Widget build(BuildContext context) => Row(
    children: [
      Expanded(
        child: TextFormField(
          controller: controller,
          onChanged: (value) => provider.updateSearch(value),
          textInputAction: TextInputAction.search,
          decoration: InputDecoration(
            hintText: hintText,
            prefixIcon: const Icon(Icons.search_rounded, size: 22),
            suffixIcon: ValueListenableBuilder<TextEditingValue>(
              valueListenable: controller,
              builder: (context, value, _) => value.text.isEmpty
                  ? const SizedBox.shrink()
                  : IconButton(
                      tooltip: 'Clear search',
                      onPressed: clearfield,
                      icon: const Icon(Icons.close_rounded, size: 20),
                    ),
            ),
          ),
        ),
      ),
      if (onTap != null) ...[
        const SizedBox(width: 10),
        IconButton.filledTonal(
          tooltip: 'Filters and grouping',
          onPressed: onTap,
          icon: const Icon(Icons.tune_rounded),
        ),
      ],
    ],
  );
}
