import '../../../workforce/workspace_shortcuts.dart';
import 'dart:async';
import 'package:intl/intl.dart';
import '../query/attendance_browser.dart' show AttendanceBrowser;
import '../query/attendance_browser_view.dart';
import '../../../../core/api/kormi_plane.dart';
import '../../manager_attendance_form/page/attendance_form_page.dart';
import '../../manager_attendance_form/bloc/attendance_form_bloc.dart';
import 'package:material_ui/material_ui.dart';
import 'package:hugeicons/hugeicons.dart';
import 'package:kormi_hr/core/const/all_design.dart';
import 'package:kormi_hr/features/manager/manager_attendance/provider/manager_attendance_provider.dart';
import 'package:kormi_hr/features/manager/manager_attendance/service/manager_attendance_data_service.dart';
import 'package:kormi_hr/widgets/widget_search_bar_page.dart';
import 'package:provider/provider.dart';
import '../model/model_manager_attendance_data.dart';
import '../widgets/widget_attendance_filter_bottomsheet.dart';
import '../widgets/widget_shimmer_attendance_page.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import '../../manager_attendance_create/bloc/create_attendance_bloc.dart';
import '../../manager_attendance_create/page/create_attendance_page.dart';
import '../../manager_attendance_create/service/attendance_create_service.dart';

class ManagerAttendancePage extends StatefulWidget {
  const ManagerAttendancePage({super.key});

  @override
  State<ManagerAttendancePage> createState() => _ManagerAttendancePageState();
}

class _ManagerAttendancePageState extends State<ManagerAttendancePage> {
  /// The list below: period, filters, groupings and custom ones, opening on
  /// this month. Replaces the old month/employee-only grouping, which loaded
  /// every attendance ever recorded before showing anything.
  final _browser = AttendanceBrowser();
  final _search = TextEditingController();
  Timer? _debounce;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _browser.start());
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _search.dispose();
    _browser.dispose();
    super.dispose();
  }

  void _onSearch(String text) {
    _debounce?.cancel();
    _debounce = Timer(
      const Duration(milliseconds: 400),
      () => _browser.setSearch(text),
    );
  }

  @override
  Widget build(BuildContext context) {
    final isDarkTheme = Theme.of(context).brightness == Brightness.dark;

    return Scaffold(
      // Ported from mobo_attendance — manager attendance here was view/filter
      // only, with no way to create or correct a record. Detail/edit wiring
      // (tapping a specific record) is left open: this page shows grouped
      // summaries, not a flat per-record list, so "which row opens what" is
      // a UX call, not a mechanical one — see docs/TODO.md.
      floatingActionButton: KormiAccess.usesPortalPlane
          ? null
          : FloatingActionButton(
              tooltip: 'Create Attendance',
              onPressed: () async {
                await Navigator.push(
                  context,
                  MaterialPageRoute(
                    builder: (_) => BlocProvider(
                      create: (_) =>
                          CreateAttendanceBloc(AttendanceCreateService())
                            ..add(InitializeCreateAttendanceDetails()),
                      child: const CreateAttendancePage(),
                    ),
                  ),
                );
                if (context.mounted) await _browser.reload();
              },
              child: const HugeIcon(icon: HugeIcons.strokeRoundedAdd01),
            ),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          children: [
            TextField(
              controller: _search,
              onChanged: _onSearch,
              textInputAction: TextInputAction.search,
              decoration: InputDecoration(
                hintText: 'Search by employee',
                prefixIcon: const Icon(Icons.search_rounded),
                suffixIcon: ValueListenableBuilder<TextEditingValue>(
                  valueListenable: _search,
                  builder: (_, value, __) => value.text.isEmpty
                      ? const SizedBox.shrink()
                      : IconButton(
                          icon: const Icon(Icons.close_rounded),
                          onPressed: () {
                            _search.clear();
                            _browser.setSearch('');
                          },
                        ),
                ),
                border: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(16),
                ),
                isDense: true,
              ),
            ),
            // Dashboard, reports, review, devices… right where attendance is.
            const SizedBox(height: 12),
            const WorkspaceShortcuts(group: ShortcutGroup.attendance),
            const SizedBox(height: 12),
            Expanded(child: AttendanceBrowserView(browser: _browser)),
          ],
        ),
      ),
    );
  }
}

Widget _buildAttendanceBody(ManagerAttendanceProvider provider) {
  /// No grouping → flat list
  if (provider.groupBy.isEmpty) {
    if (provider.modelManagerAttendanceData == null) {
      return const Center(child: Text('No attendance data'));
    }
    return _MonthAttendanceList(
      records: provider.modelManagerAttendanceData!.attendanceRecords,
      provider: provider,
    );
  }

  /// Multi-group recursive view
  return _RecursiveGroupView(
    provider: provider,
    groupOrder: provider.groupBy,
    level: 0,
    accumulatedDomain: const [
      ['employee_id.active', '=', true],
    ],
  );
}

class _RecursiveGroupView extends StatefulWidget {
  final ManagerAttendanceProvider provider;
  final List<AttendanceGroupBy> groupOrder;
  final int level;
  final List<dynamic> accumulatedDomain;

  const _RecursiveGroupView({
    required this.provider,
    required this.groupOrder,
    required this.level,
    required this.accumulatedDomain,
  });

  @override
  State<_RecursiveGroupView> createState() => _RecursiveGroupViewState();
}

class _RecursiveGroupViewState extends State<_RecursiveGroupView> {
  final Set<int> expandedIndexes = {};

  @override
  Widget build(BuildContext context) {
    if (widget.level >= widget.groupOrder.length) {
      final data = widget.provider.getGroupAttendance(widget.accumulatedDomain);

      if (data == null ||
          widget.provider.isGroupAttendanceLoading(widget.accumulatedDomain)) {
        WidgetsBinding.instance.addPostFrameCallback((_) {
          widget.provider.fetchAttendanceForDomain(widget.accumulatedDomain);
        });
        return const Padding(
          padding: EdgeInsets.all(12),
          child: CircularProgressIndicator(strokeWidth: 2),
        );
      }

      return _MonthAttendanceList(
        provider: widget.provider,
        records: data.attendanceRecords,
      );
    }

    final current = widget.groupOrder[widget.level];

    List<AttendanceGroupNode> groups;

    if (current == AttendanceGroupBy.month) {
      final data = widget.provider.getMonthGroups(widget.accumulatedDomain);
      if (data == null) {
        WidgetsBinding.instance.addPostFrameCallback((_) {
          widget.provider.fetchMonthGroupsForDomain(widget.accumulatedDomain);
        });

        return const Padding(
          padding: EdgeInsets.all(12),
          child: CircularProgressIndicator(strokeWidth: 2),
        );
      }
      groups = data.groups;
    } else {
      final data = widget.provider.getEmployeeGroups(widget.accumulatedDomain);
      if (data == null) {
        WidgetsBinding.instance.addPostFrameCallback((_) {
          widget.provider.fetchEmployeeGroupsForDomain(
            widget.accumulatedDomain,
          );
        });
        return const Padding(
          padding: EdgeInsets.all(12),
          child: CircularProgressIndicator(strokeWidth: 2),
        );
      }
      groups = data.groups;
    }

    if (groups.isEmpty) {
      return const Padding(
        padding: EdgeInsets.all(12),
        child: Text('No grouped data'),
      );
    }

    return ListView.separated(
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      itemCount: groups.length,
      separatorBuilder: (_, __) =>
          Divider(height: 0.6, color: Colors.transparent),
      itemBuilder: (context, index) {
        final g = groups[index];
        return Container(
          margin: const EdgeInsets.symmetric(vertical: 5),
          decoration: BoxDecoration(
            color: Theme.of(context).colorScheme.surface,
            border: Border.all(
              color: Theme.of(context).colorScheme.outlineVariant,
            ),
            borderRadius: BorderRadius.circular(16),
          ),
          clipBehavior: Clip.antiAlias,
          child: Theme(
            data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
            child: ExpansionTile(
              tilePadding: const EdgeInsets.symmetric(
                horizontal: 16,
                vertical: 2,
              ),
              childrenPadding: EdgeInsets.symmetric(horizontal: 8),

              title: Text(
                '${g.label} (${g.count})',
                style: TextStyle(
                  fontSize: 14,
                  fontWeight: FontWeight.bold,
                  color: expandedIndexes.contains(index)
                      ? AppColors.appColor
                      : AppColors.color000000,
                ),
              ),

              onExpansionChanged: (expanded) {
                setState(() {
                  if (expanded) {
                    expandedIndexes.add(index);
                  } else {
                    expandedIndexes.remove(index);
                  }
                });

                if (!expanded) return;
                if (widget.level + 1 >= widget.groupOrder.length) return;

                final nextLevel = widget.groupOrder[widget.level + 1];
                final nextDomain = [
                  ...widget.accumulatedDomain,
                  ...g.extraDomain,
                ];

                if (nextLevel == AttendanceGroupBy.month) {
                  widget.provider.fetchMonthGroupsForDomain(nextDomain);
                } else {
                  widget.provider.fetchEmployeeGroupsForDomain(nextDomain);
                }
              },

              children: [
                _RecursiveGroupView(
                  provider: widget.provider,
                  groupOrder: widget.groupOrder,
                  level: widget.level + 1,
                  accumulatedDomain: [
                    ...widget.accumulatedDomain,
                    ...g.extraDomain,
                  ],
                ),
              ],
            ),
          ),
        );
      },
    );
  }
}

class AttendanceTableHeader extends StatelessWidget {
  const AttendanceTableHeader({super.key});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      decoration: BoxDecoration(
        color: AppColors.colorF9FAFB,
        borderRadius: BorderRadius.circular(4),
        border: Border.all(color: AppColors.colorE5E7EB, width: 1),
      ),
      child: Row(
        children: [
          Expanded(
            flex: 6,
            child: Text(
              'Employee',
              style: TextStyle(
                fontSize: 14,
                fontWeight: FontWeight.w500,
                color: AppColors.color000000,
              ),
            ),
          ),
          Expanded(
            flex: 3,
            child: Text(
              'Check In',
              style: TextStyle(
                fontSize: 14,
                fontWeight: FontWeight.w500,
                color: AppColors.color000000,
              ),
            ),
          ),
          Expanded(
            flex: 3,
            child: Text(
              'Check Out',
              style: TextStyle(
                fontSize: 14,
                fontWeight: FontWeight.w500,
                color: AppColors.color000000,
              ),
            ),
          ),
          Expanded(
            flex: 3,
            child: Text(
              'Worked',
              textAlign: TextAlign.right,
              style: TextStyle(
                fontSize: 14,
                fontWeight: FontWeight.w500,
                color: AppColors.color000000,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _MonthAttendanceList extends StatelessWidget {
  final List<AttendanceRecord> records;
  final ManagerAttendanceProvider provider;

  const _MonthAttendanceList({required this.records, required this.provider});

  @override
  Widget build(BuildContext context) {
    if (records.isEmpty)
      return const Padding(
        padding: EdgeInsets.all(32),
        child: Text(
          'No attendance in this period. Try another date or filter.',
        ),
      );
    return ListView.separated(
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      itemCount: records.length,
      separatorBuilder: (_, __) => const SizedBox(height: 10),
      itemBuilder: (context, index) {
        final record = records[index];
        final theme = Theme.of(context);
        String time(DateTime? value) =>
            value == null ? '—' : DateFormat('h:mm a').format(value);
        return Material(
          color: theme.colorScheme.surfaceContainerLow,
          borderRadius: BorderRadius.circular(16),
          child: InkWell(
            borderRadius: BorderRadius.circular(16),
            onTap: KormiAccess.usesPortalPlane
                ? null
                : () async {
                    await Navigator.push(
                      context,
                      MaterialPageRoute(
                        builder: (_) => BlocProvider(
                          create: (_) => AttendanceFormBloc(),
                          child: AttendanceFormPage(
                            attendanceId: record.id,
                            workingHours:
                                '${record.workedHours.toStringAsFixed(2)} h',
                          ),
                        ),
                      ),
                    );
                    await provider.refreshPage();
                  },
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          record.employee?.name ?? 'Employee',
                          style: theme.textTheme.titleMedium,
                        ),
                      ),
                      Icon(
                        Icons.chevron_right_rounded,
                        color: theme.colorScheme.onSurfaceVariant,
                      ),
                    ],
                  ),
                  const SizedBox(height: 5),
                  Text(
                    record.checkIn == null
                        ? 'Attendance record'
                        : DateFormat('EEE, d MMM yyyy').format(record.checkIn!),
                    style: theme.textTheme.bodySmall,
                  ),
                  const SizedBox(height: 14),
                  Wrap(
                    spacing: 20,
                    runSpacing: 10,
                    children: [
                      _timeLabel(context, 'IN', time(record.checkIn)),
                      _timeLabel(
                        context,
                        'OUT',
                        record.checkOut == null
                            ? 'Working'
                            : time(record.checkOut),
                      ),
                      _timeLabel(
                        context,
                        'WORKED',
                        '${record.workedHours.toStringAsFixed(2)} h',
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
        );
      },
    );
  }

  Widget _timeLabel(BuildContext context, String label, String value) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Text(
        label,
        style: Theme.of(
          context,
        ).textTheme.bodySmall?.copyWith(fontSize: 10, letterSpacing: 1),
      ),
      const SizedBox(height: 4),
      Text(value, style: Theme.of(context).textTheme.labelLarge),
    ],
  );
}

Widget _buildFilterLabel(ManagerAttendanceProvider provider, bool isDarkTheme) {
  final count = provider.activeFilterCount;

  if (count == 0) {
    return Text(
      'No filters applied',
      style: TextStyle(
        fontSize: 12,
        fontWeight: FontWeight.w500,
        color: AppColors.color4A5565,
      ),
    );
  }

  return Container(
    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
    decoration: BoxDecoration(
      color: Colors.black,
      borderRadius: BorderRadius.circular(12),
    ),
    child: Text(
      count == 1 ? '1 Active filter' : '$count Active filters',
      style: TextStyle(
        fontSize: 12,
        fontWeight: FontWeight.w600,
        color: Colors.white,
        letterSpacing: .3,
      ),
    ),
  );
}
