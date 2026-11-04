import 'package:material_ui/material_ui.dart';
import 'package:kormi_hr/core/design/kormi_sheet.dart';
import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:kormi_hr/features/manager/manager_employees/provider/manager_employees_provider.dart';
import 'package:provider/provider.dart';

/// Who shows in the team list. Same sheet shell as every other filter.
class WidgetEmployeesFilterBottomSheet extends StatelessWidget {
  const WidgetEmployeesFilterBottomSheet({super.key});

  static const _labels = {
    EmployeeFilter.atWork: 'At work',
    EmployeeFilter.absent: 'Absent',
    EmployeeFilter.myTeam: 'My team',
    EmployeeFilter.myDepartment: 'My department',
  };

  @override
  Widget build(BuildContext context) {
    return Consumer<ManagerEmployeesProvider>(
      builder: (context, provider, _) {
        final chosen = provider.draftFilters.toList();
        return KormiSheet(
          title: 'Filter your team',
          subtitle: chosen.isEmpty
              ? 'Everyone in your access is listed. Pick a filter to narrow it.'
              : 'Showing ${chosen.map((f) => _labels[f]!.toLowerCase()).join(' · ')}.',
          primaryLabel: 'Show results',
          onPrimary: () {
            provider.applyDraftFilters();
            Navigator.pop(context);
          },
          secondaryLabel: 'Clear all',
          onSecondary: () {
            provider.clearAllFilters();
            Navigator.pop(context);
          },
          onClose: () {
            provider.prepareDraftFilters();
            Navigator.pop(context);
          },
          children: [
            if (chosen.isNotEmpty) ...[
              const KormiSheetLabel('Chosen'),
              Wrap(
                spacing: KormiSpace.xs,
                runSpacing: KormiSpace.xs,
                children: [
                  for (final filter in chosen)
                    KormiRemovableChip(
                      label: _labels[filter]!,
                      onRemove: () => provider.toggleDraftFilter(filter),
                    ),
                ],
              ),
              const SizedBox(height: KormiSpace.lg),
            ],
            const KormiSheetLabel('Show only'),
            Wrap(
              spacing: KormiSpace.xs,
              runSpacing: KormiSpace.xs,
              children: [
                for (final entry in _labels.entries)
                  KormiChoiceChip(
                    label: entry.value,
                    selected: provider.draftFilters.contains(entry.key),
                    onTap: () => provider.toggleDraftFilter(entry.key),
                  ),
              ],
            ),
            const SizedBox(height: KormiSpace.xs),
          ],
        );
      },
    );
  }
}
