import 'package:flutter/material.dart';
import 'package:hugeicons/hugeicons.dart';
import 'package:kormi_hr/core/const/all_design.dart';

class WidgetEmployeeCard extends StatelessWidget {
  Widget? child;
  String? employeeName;
  String? employeeJob;
  String? employeePhone;
  String? employeeEmail;
  WidgetEmployeeCard({
    super.key,
    required this.child,
    required this.employeeName,
    required this.employeeJob,
    required this.employeePhone,
    required this.employeeEmail,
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
            ClipRRect(borderRadius: BorderRadius.circular(16), child: child),
            const SizedBox(width: 16),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    employeeName?.isNotEmpty == true
                        ? employeeName!
                        : 'Employee',
                    style: theme.textTheme.titleMedium,
                  ),
                  if (employeeJob?.isNotEmpty == true) ...[
                    const SizedBox(height: 5),
                    Text(
                      employeeJob!,
                      style: theme.textTheme.bodyMedium?.copyWith(
                        color: theme.colorScheme.secondary,
                      ),
                    ),
                  ],
                  if (employeeEmail?.isNotEmpty == true) ...[
                    const SizedBox(height: 12),
                    Text(employeeEmail!, style: theme.textTheme.bodySmall),
                  ],
                  if (employeePhone?.isNotEmpty == true) ...[
                    const SizedBox(height: 4),
                    Text(employeePhone!, style: theme.textTheme.bodySmall),
                  ],
                ],
              ),
            ),
            const Icon(Icons.chevron_right_rounded, size: 20),
          ],
        ),
      ),
    );
  }
}
