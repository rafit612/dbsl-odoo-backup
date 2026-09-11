import 'package:flutter/material.dart';
import 'package:hugeicons/hugeicons.dart';
import 'package:kormi_hr/core/const/all_design.dart';

class WidgetRecentActivity extends StatelessWidget {
  final String title;
  final String subtitle;
  final Color color;
  final String? statusText;
  final Color? statusColor;
  final List<List<dynamic>> icon;
  final bool isDarkTheme;

  const WidgetRecentActivity({
    super.key,
    required this.title,
    required this.subtitle,
    this.statusText,
    this.statusColor,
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
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: theme.colorScheme.secondaryContainer,
                borderRadius: BorderRadius.circular(14),
              ),
              child: HugeIcon(
                icon: icon,
                color: theme.colorScheme.onSecondaryContainer,
                size: 21,
              ),
            ),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(title, style: theme.textTheme.titleMedium),
                  const SizedBox(height: 4),
                  Text(subtitle, style: theme.textTheme.bodySmall),
                  if (statusText?.isNotEmpty == true) ...[
                    const SizedBox(height: 10),
                    Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 10,
                        vertical: 5,
                      ),
                      decoration: BoxDecoration(
                        color: theme.colorScheme.surfaceContainerLow,
                        borderRadius: BorderRadius.circular(8),
                      ),
                      child: Text(
                        statusText!,
                        style: theme.textTheme.labelMedium,
                      ),
                    ),
                  ],
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
