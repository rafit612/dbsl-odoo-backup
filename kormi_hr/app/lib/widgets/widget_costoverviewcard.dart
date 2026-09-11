import 'package:flutter/material.dart';
import 'package:hugeicons/hugeicons.dart';
import 'package:kormi_hr/core/const/all_design.dart';

class WidgetQuickOverview extends StatelessWidget {
  final String count;
  final String title;
  final String subtitle;
  final Color color;
  final List<List<dynamic>> icon;
  final bool isDarkTheme;

  const WidgetQuickOverview({
    super.key,
    required this.count,
    required this.title,
    required this.subtitle,
    required this.color,
    required this.icon,
    required this.isDarkTheme,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(18),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              padding: const EdgeInsets.all(9),
              decoration: BoxDecoration(
                color: theme.colorScheme.secondaryContainer,
                borderRadius: BorderRadius.circular(12),
              ),
              child: HugeIcon(
                icon: icon,
                color: theme.colorScheme.onSecondaryContainer,
                size: 20,
              ),
            ),
            const SizedBox(height: 18),
            Text(
              count.isEmpty ? '—' : count,
              style: theme.textTheme.headlineMedium?.copyWith(fontSize: 25),
              softWrap: true,
            ),
            const SizedBox(height: 6),
            Text(title, style: theme.textTheme.titleMedium),
            const SizedBox(height: 4),
            Text(subtitle, style: theme.textTheme.bodySmall),
          ],
        ),
      ),
    );
  }
}
