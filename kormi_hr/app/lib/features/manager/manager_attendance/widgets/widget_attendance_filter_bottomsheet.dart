import 'package:material_ui/material_ui.dart';
import 'package:kormi_hr/core/design/kormi_sheet.dart';
import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:kormi_hr/features/manager/manager_attendance/provider/manager_attendance_provider.dart';

import 'package:provider/provider.dart';

/// How the attendance list is grouped. Plain sentence, chips to choose, and a
/// button that says what happens — not a bare "Group By" with "Apply".
class WidgetAttendanceFilterBottomSheet extends StatelessWidget {
  const WidgetAttendanceFilterBottomSheet({super.key});

  @override
  Widget build(BuildContext context) {
    return Consumer<ManagerAttendanceProvider>(
      builder: (context, provider, _) {
        Widget chip(String label, AttendanceGroupBy group) => KormiChoiceChip(
          label: label,
          selected: provider.draftGroupBy.contains(group),
          onTap: () => provider.toggleDraftGroupBy(group),
        );

        return KormiSheet(
          title: 'Group attendance',
          subtitle:
              'Pick how the list is stacked. Choose both to see each '
              'employee inside every month.',
          primaryLabel: 'Show results',
          onPrimary: () {
            provider.applyDraftFilters();
            Navigator.pop(context);
          },
          secondaryLabel: 'Clear',
          onSecondary: () {
            provider.resetDraftFilters();
            Navigator.pop(context);
          },
          children: [
            Wrap(
              spacing: KormiSpace.xs,
              runSpacing: KormiSpace.xs,
              children: [
                chip('Month', AttendanceGroupBy.month),
                chip('Employee', AttendanceGroupBy.employee),
              ],
            ),
            const SizedBox(height: KormiSpace.xs),
          ],
        );
      },
    );
  }
}

class CommonFilterSection {
  final String title;
  final List<String> items;

  CommonFilterSection({required this.title, required this.items});
}

/// The shared "filter and group" sheet for list screens.
///
/// [isDarkTheme] and [primaryColor] are kept for callers; the sheet now takes
/// its colours from the theme so light and dark both stay on-brand.
class CommonFilterBottomSheet extends StatelessWidget {
  final String title;
  final bool isDarkTheme;
  final Color primaryColor;
  final List<AttendanceGroupBy> selectedGroups;
  final List<CommonFilterSection> sections;
  final ManagerAttendanceProvider provider;
  final void Function(String value) onToggle;
  final VoidCallback onClear;
  final VoidCallback onApply;

  const CommonFilterBottomSheet({
    super.key,
    required this.title,
    required this.isDarkTheme,
    required this.primaryColor,
    required this.selectedGroups,
    required this.sections,
    required this.onToggle,
    required this.onClear,
    required this.provider,
    required this.onApply,
  });

  String _label(AttendanceGroupBy group) =>
      group == AttendanceGroupBy.month ? 'Month' : 'Employee';

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return KormiSheet(
      title: title,
      subtitle: selectedGroups.isEmpty
          ? 'Nothing is grouped yet — the list shows every record in order.'
          : 'Grouped by ${selectedGroups.map(_label).join(' and ').toLowerCase()}.',
      primaryLabel: 'Show results',
      onPrimary: () {
        onApply();
        Navigator.pop(context);
      },
      secondaryLabel: 'Clear all',
      onSecondary: () {
        provider.resetDraftFilters();
        Navigator.pop(context);
        provider.fetchAllAttendances();
      },
      onClose: () {
        onClear();
        Navigator.pop(context);
      },
      // The chips below already show what is chosen (tick + tint); a separate
      // "Chosen" row repeated the same two words.
      children: [
        for (final section in sections) ...[
          KormiSheetLabel(section.title),
          Wrap(
            spacing: KormiSpace.xs,
            runSpacing: KormiSpace.xs,
            children: [
              for (final item in section.items)
                KormiChoiceChip(
                  label: item,
                  selected: selectedGroups.contains(
                    provider.mapLabelToGroup(item),
                  ),
                  onTap: () => onToggle(item),
                ),
            ],
          ),
          const SizedBox(height: KormiSpace.lg),
        ],
        if (sections.isEmpty)
          Text(
            'Nothing to filter on this list.',
            style: theme.textTheme.bodySmall?.copyWith(
              color: theme.colorScheme.onSurfaceVariant,
            ),
          ),
      ],
    );
  }
}
