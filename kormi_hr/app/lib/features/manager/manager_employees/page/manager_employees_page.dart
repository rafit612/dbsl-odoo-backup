import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:kormi_hr/core/const/pagination.dart';
import 'package:material_ui/material_ui.dart';
import 'package:hugeicons/hugeicons.dart';
import 'package:lottie/lottie.dart';
import 'package:kormi_hr/core/const/all_design.dart';
import 'package:kormi_hr/features/manager/manager_employees/provider/manager_employees_provider.dart';
import 'package:kormi_hr/features/manager/manager_employees/widgets/team_overview_panel.dart';
import 'package:kormi_hr/features/manager/manager_employees/widgets/widget_active_filter_count.dart';
import 'package:kormi_hr/features/manager/manager_employees/widgets/widget_employee_card.dart';
import 'package:kormi_hr/features/manager/manager_employees/widgets/widget_employee_card_shimmer.dart';
import 'package:kormi_hr/features/manager/manager_employees/widgets/widget_employee_filter_bottomsheet.dart';
import 'package:kormi_hr/widgets/widget_search_bar_page.dart';
import 'package:provider/provider.dart';
import '../../../../shared/widgets/pagination/pagination_controls.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import '../../manager_employee_create/bloc/employee_create_bloc.dart';
import '../../manager_employee_create/bloc/employee_create_event.dart';
import '../../manager_employee_create/page/employee_create_page.dart';
import '../../manager_employee_form/bloc/employee_form_bloc.dart';
import '../../manager_employee_form/page/employee_form_page.dart';

class ManagerEmployeesPage extends StatefulWidget {
  const ManagerEmployeesPage({super.key});

  @override
  State<ManagerEmployeesPage> createState() => _ManagerEmployeesPageState();
}

class _ManagerEmployeesPageState extends State<ManagerEmployeesPage> {
  @override
  void initState() {
    super.initState();

    final provider = context.read<ManagerEmployeesProvider>();

    provider.searchEmployeeController.addListener(() {
      provider.updateSearch(provider.searchEmployeeController.text);
    });
    if (provider.initialLoading == false) {
      Future.microtask(provider.fetchEmployees);
      WidgetsBinding.instance.addPostFrameCallback((_) {
        provider.changeInitialLoading();
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final isDarkTheme = Theme.of(context).brightness == Brightness.dark;
    final provider = context.watch<ManagerEmployeesProvider>();
    final showOverview =
        provider.activeFilters.isEmpty &&
        provider.searchEmployeeController.text.trim().isEmpty;

    return Scaffold(
      // Ported from mobo_attendance — this list had no way to add an
      // employee at all. Refreshes the list on return since the create
      // screen just pops back with `true` on success (see its own comment —
      // it originally navigated straight into the not-yet-ported employee
      // detail/edit screen instead).
      floatingActionButton: FloatingActionButton(
        tooltip: 'Create Employee',
        onPressed: () async {
          final created = await Navigator.push<bool>(
            context,
            MaterialPageRoute(
              builder: (_) => BlocProvider(
                create: (_) =>
                    EmployeeCreateBloc()..add(InitializeCreateEmployee()),
                child: const EmployeeCreatePage(),
              ),
            ),
          );
          if (created == true && context.mounted) {
            context.read<ManagerEmployeesProvider>().refreshEmployees();
          }
        },
        child: const HugeIcon(icon: HugeIcons.strokeRoundedAdd01),
      ),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          children: [
            WidgetSearchBarPage(
              leftIcon: HugeIcons.strokeRoundedFilterHorizontal,
              rightIcon: HugeIcons.strokeRoundedCancel01,
              iconSize: 20,
              onTap: () {
                final provider = context.read<ManagerEmployeesProvider>();
                provider.prepareDraftFilters();
                showModalBottomSheet(
                  context: context,
                  isScrollControlled: true,
                  builder: (_) {
                    return Consumer<ManagerEmployeesProvider>(
                      builder: (_, provider, __) {
                        return WidgetEmployeesFilterBottomSheet();
                      },
                    );
                  },
                );
              },
              clearfield: provider.clearSearch,
              iconColor: AppColors.color666666,
              controller: provider.searchEmployeeController,
              provider: provider,
              isDarkTheme: isDarkTheme,
              hintText: 'Search employees...',
            ),

            const SizedBox(height: 10),

            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                ActiveFilterCount(provider, isDarkTheme),
                Row(
                  mainAxisAlignment: MainAxisAlignment.end,
                  children: [
                    // The list grows as it is scrolled, so the arrows would
                    // fight the scroll position; what is left is the count.
                    CountBadge(
                      text: provider.paginationText,
                      isDark: isDarkTheme,
                      theme: Theme.of(context),
                    ),
                  ],
                ),
              ],
            ),

            const SizedBox(height: 10),
            Expanded(
              child: provider.isLoading || provider.initialLoading == false
                  ? ListView.separated(
                      itemCount: 12,

                      /// shimmer count
                      separatorBuilder: (_, __) => const SizedBox(height: 8),
                      itemBuilder: (_, __) => const WidgetEmployeeCardShimmer(),
                    )
                  : provider.employees.isEmpty
                  ? Center(
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          SizedBox(
                            height: 120,
                            width: 120,
                            child: Lottie.asset(
                              'assets/lotties/kormi/kormi_empty.json',
                              repeat: true,
                              animate: true,
                            ),
                          ),
                          const SizedBox(height: 10),
                          Text(
                            "No Employee Records Found",
                            style: TextStyle(
                              fontSize: 18,
                              color: AppColors.blackColor,
                              fontWeight: FontWeight.bold,
                            ),
                          ),
                        ],
                      ),
                    )
                  : RefreshIndicator(
                      onRefresh: provider.refreshEmployees,
                      child: ListView.separated(
                        // The trailing row is the spinner; the fetch starts
                        // two rows earlier (see KormiPaging).
                        // Row 0 is the department / status / gender
                        // summary, shown only on the unfiltered list.
                        itemCount:
                            provider.employees.length +
                            (provider.hasMoreEmployees ? 1 : 0) +
                            (showOverview ? 1 : 0),
                        separatorBuilder: (_, __) => const SizedBox(height: 8),
                        itemBuilder: (context, row) {
                          if (showOverview && row == 0) {
                            return const TeamOverviewPanel();
                          }
                          final index = showOverview ? row - 1 : row;
                          if (provider.hasMoreEmployees &&
                              KormiPaging.shouldLoadMore(
                                index,
                                provider.employees.length,
                              )) {
                            Future.microtask(provider.loadMoreEmployees);
                          }
                          if (index >= provider.employees.length) {
                            return const Padding(
                              padding: EdgeInsets.symmetric(vertical: 20),
                              child: Center(
                                child: SizedBox(
                                  height: 22,
                                  width: 22,
                                  child: CircularProgressIndicator(
                                    strokeWidth: 2,
                                  ),
                                ),
                              ),
                            );
                          }
                          final employee = provider.employees[index];

                          // Ported entry point — this list previously went
                          // nowhere on tap (no detail/edit screen existed).
                          return GestureDetector(
                            onTap: () async {
                              final changed = await Navigator.push<bool>(
                                context,
                                MaterialPageRoute(
                                  builder: (_) => BlocProvider(
                                    create: (_) => EmployeeFormBloc(),
                                    child: EmployeeFormPage(
                                      employeeId: employee.id,
                                      employeeName: employee.displayName,
                                    ),
                                  ),
                                ),
                              );
                              if (changed == true && context.mounted) {
                                context
                                    .read<ManagerEmployeesProvider>()
                                    .refreshEmployees();
                              }
                            },
                            child: WidgetEmployeeCard(
                              employeeEmail: employee.workEmail ?? "-",
                              employeePhone: employee?.workPhone ?? "-",
                              employeeJob: employee.jobTitle ?? "-",
                              employeeName: employee.displayName ?? "-",
                              child: employee.avatarBytes != null
                                  ? Image.memory(
                                      employee.avatarBytes!,
                                      height: 56,
                                      width: 56,
                                      fit: BoxFit.cover,
                                      errorBuilder:
                                          (context, error, stackTrace) {
                                            return Container(
                                              height: 56,
                                              width: 56,
                                              color: KormiColors.border,
                                              alignment: Alignment.center,
                                              child: employee.name.isNotEmpty
                                                  ? Text(
                                                      employee.name[0]
                                                          .toUpperCase(),
                                                      style: const TextStyle(
                                                        fontWeight:
                                                            FontWeight.bold,
                                                        fontSize: 18,
                                                      ),
                                                    )
                                                  : const Icon(
                                                      Icons.person,
                                                      size: 28,
                                                      color:
                                                          KormiColors.inkFaint,
                                                    ),
                                            );
                                          },
                                    )
                                  : Container(
                                      height: 56,
                                      width: 56,
                                      color: KormiColors.border,
                                      alignment: Alignment.center,
                                      child: employee.name.isNotEmpty
                                          ? Text(
                                              employee.name[0].toUpperCase(),
                                              style: const TextStyle(
                                                fontWeight: FontWeight.bold,
                                                fontSize: 18,
                                              ),
                                            )
                                          : const Icon(
                                              Icons.person,
                                              size: 28,
                                              color: KormiColors.inkFaint,
                                            ),
                                    ),
                            ),
                          );
                        },
                      ),
                    ),
            ),
          ],
        ),
      ),
    );
  }
}
