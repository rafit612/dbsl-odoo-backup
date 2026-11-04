import 'package:kormi_hr/core/api/kormi_plane.dart';
import 'package:kormi_hr/features/workforce/workspace_shortcuts.dart';
import 'package:material_ui/material_ui.dart';
import 'package:kormi_hr/features/manager/manager_approvals/providers/manager_approvals_provider.dart';
import 'package:kormi_hr/features/manager/manager_approvals/widgets/widget_activity_tab_selection.dart';
import 'package:kormi_hr/features/manager/manager_approvals/widgets/page_index_click.dart';
import 'package:kormi_hr/features/manager/manager_approvals/widgets/widget_manager_speed_dial.dart';
import 'package:provider/provider.dart';

class ManagerApprovalsPage extends StatefulWidget {
  const ManagerApprovalsPage({super.key});

  @override
  State<ManagerApprovalsPage> createState() => _ManagerApprovalsPageState();
}

class _ManagerApprovalsPageState extends State<ManagerApprovalsPage> {
  @override
  void initState() {
    super.initState();

    WidgetsBinding.instance.addPostFrameCallback((_) {
      context.read<ManagerApprovalsProvider>().loadInitialData();
    });
  }

  @override
  Widget build(BuildContext context) {
    final isDarkTheme = Theme.of(context).brightness == Brightness.dark;
    return Consumer<ManagerApprovalsProvider>(
      builder: (context, provider, _) {
        return Scaffold(
          // Portal managers only read here; their own requests are made
          // from More › My time off.
          floatingActionButton:
              provider.selectedTabIndex == 1 && !KormiAccess.usesPortalPlane
              ? const WidgetManagerSpeedDial()
              : const SizedBox.shrink(),
          body: Column(
            children: [
              // Time off, accrual plans, public holidays, mandatory days.
              const Padding(
                padding: EdgeInsets.fromLTRB(15, 4, 15, 10),
                child: WorkspaceShortcuts(group: ShortcutGroup.timeOff),
              ),
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 15),
                child: CommonActivityTabSelector(
                  tabs: [
                    "Calendar",
                    "Time Off",
                    "Allocation",
                    if (KormiAccess.canViewLeaveStats) "Statistics",
                  ],
                  selectedIndex: provider.selectedTabIndex,
                  isDarkTheme: isDarkTheme,
                  onChanged: provider.setTab,
                ),
              ),
              const SizedBox(height: 10),
              Expanded(
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 15),
                  child: buildSelectedView(provider.selectedTabIndex, context),
                ),
              ),
            ],
          ),
        );
      },
    );
  }
}
