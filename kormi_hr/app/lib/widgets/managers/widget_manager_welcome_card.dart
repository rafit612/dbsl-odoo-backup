import 'package:kormi_hr/core/design/kormi_brand.dart';
import 'package:flutter/material.dart';
import 'package:hugeicons/hugeicons.dart';
import 'package:kormi_hr/core/const/all_design.dart';
import 'package:kormi_hr/features/manager/manager_dashboard/provider/manager_dashboard_provider.dart';

class WidgetManagerWelcomeCard extends StatelessWidget {
  final String wishText;
  final String subText;
  final double wishTextFontSize;
  final double subTextFontSize;
  final ManagerDashboardProvider provider;
  final bool isDarkTheme;

  const WidgetManagerWelcomeCard({
    super.key,
    required this.wishText,
    required this.subText,
    required this.wishTextFontSize,
    required this.subTextFontSize,
    required this.provider,
    required this.isDarkTheme,
  });

  @override
  Widget build(BuildContext context) => KormiGreeting(
    title: wishText,
    subtitle: subText,
    label: 'TEAM WORKSPACE',
    trailing: CircleAvatar(
      radius: 24,
      backgroundColor: Colors.white.withValues(alpha: .12),
      foregroundColor: Colors.white,
      backgroundImage:
          provider.userImageBytes != null && provider.userImageBytes!.isNotEmpty
          ? MemoryImage(provider.userImageBytes!)
          : null,
      child: provider.userImageBytes == null || provider.userImageBytes!.isEmpty
          ? const Icon(Icons.person_outline_rounded)
          : null,
    ),
  );
}
