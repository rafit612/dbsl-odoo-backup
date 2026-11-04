import 'package:material_ui/material_ui.dart';
import 'package:intl/intl.dart';
import 'package:kormi_hr/features/employee/attendance/provider/attendance_provider.dart';
import 'package:kormi_hr/features/employee/dashboard/provider/dashboard_provider.dart';
import 'package:provider/provider.dart';
import 'package:table_calendar/table_calendar.dart';
import '../core/const/all_design.dart';
import '../core/design/kormi_tokens.dart';

class WidgetAttendanceCalender extends StatefulWidget {
  WidgetAttendanceCalender({super.key});

  @override
  State<WidgetAttendanceCalender> createState() =>
      _WidgetAttendanceCalenderState();
}

class _WidgetAttendanceCalenderState extends State<WidgetAttendanceCalender> {
  @override
  Widget build(BuildContext context) {
    final attendanceProvider = context.read<AttendanceProvider>();
    final employeeId = attendanceProvider.attendanceEmployeeModel?.id;
    final focusedDay = attendanceProvider.focusedDay;
    return Container(
      decoration: KormiDecor.cardOf(context),
      child: Column(
        children: [
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12),
            child: _monthContainer(
              focusedDay: focusedDay,
              onPrevious: () {
                final newMonth = DateTime(
                  focusedDay.year,
                  focusedDay.month - 1,
                );

                attendanceProvider.updateCalendarMonth(newMonth);
                attendanceProvider.focusedDay = newMonth;

                attendanceProvider.refreshCalendarMonth(
                  employeeId: attendanceProvider.attendanceEmployeeModel!.id,
                  month: newMonth,
                );
              },
              onNext: () {
                final newMonth = DateTime(
                  focusedDay.year,
                  focusedDay.month + 1,
                );
                attendanceProvider.updateCalendarMonth(newMonth);
                attendanceProvider.focusedDay = newMonth;
                attendanceProvider.refreshCalendarMonth(
                  employeeId: attendanceProvider.attendanceEmployeeModel!.id,
                  month: newMonth,
                );
              },
            ),
          ),
          _legendContainer(),
          Container(
            padding: const EdgeInsets.only(bottom: 10),
            decoration: BoxDecoration(borderRadius: BorderRadius.circular(12)),
            child: TableCalendar(
              rowHeight: 54,
              firstDay: DateTime.utc(2020, 1, 1),
              lastDay: DateTime.utc(2030, 12, 31),
              focusedDay: focusedDay,
              calendarFormat: CalendarFormat.month,
              selectedDayPredicate: (day) => isSameDay(
                context.watch<AttendanceProvider>().selectedDay,
                day,
              ),
              onDaySelected: (selectedDay, focusedDay) {
                final employeeId = Provider.of<DashboardProvider>(
                  context,
                  listen: false,
                ).employeeId;
                if (employeeId == null) {
                  return;
                }
                attendanceProvider.selectDay(
                  selectedDay,
                  focusedDay,
                  employeeId,
                );
              },
              onPageChanged: (newFocusedDay) {
                attendanceProvider.focusedDay = DateTime(
                  newFocusedDay.year,
                  newFocusedDay.month,
                );
              },
              daysOfWeekVisible: true,
              daysOfWeekHeight: 32,
              daysOfWeekStyle: DaysOfWeekStyle(
                decoration: BoxDecoration(
                  color: Theme.of(context).colorScheme.surfaceContainerLow,
                ),
                weekdayStyle: TextStyle(
                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                  fontSize: 12,
                  fontWeight: FontWeight.w500,
                ),
                weekendStyle: TextStyle(
                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                  fontSize: 12,
                  fontWeight: FontWeight.w500,
                ),
              ),

              calendarBuilders: CalendarBuilders(
                defaultBuilder: (context, day, focusedDay) =>
                    _CalendarDayContainer(day: day),
                todayBuilder: (context, day, focusedDay) =>
                    _CalendarDayContainer(day: day, isToday: true),
                selectedBuilder: (context, day, focusedDay) =>
                    _CalendarDayContainer(day: day, isSelected: true),
              ),
              headerStyle: const HeaderStyle(
                headerPadding: EdgeInsets.symmetric(vertical: 5),
                titleTextStyle: TextStyle(fontSize: 0),
                leftChevronVisible: false,
                rightChevronVisible: false,
                formatButtonVisible: false,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

Widget _legendContainer() {
  return Container(
    padding: const EdgeInsets.symmetric(vertical: 10, horizontal: 20),
    // Wrap, not Row: five entries do not fit one line on a narrow phone.
    child: Wrap(
      alignment: WrapAlignment.spaceBetween,
      spacing: 12,
      runSpacing: 6,
      children: [
        _LegendDot(color: AppColors.Color00A63E, text: 'Present'),
        _LegendDot(color: AppColors.colorFFAA00, text: 'Absent'),
        _LegendDot(color: AppColors.ColorF90000, text: 'Leave'),
        _LegendDot(color: AppColors.ColorD9D9D9, text: 'Holiday'),
        _LegendDot(color: KormiColors.inkStrong, text: 'Mandatory', ring: true),
      ],
    ),
  );
}

class _CalendarDayContainer extends StatelessWidget {
  final DateTime day;
  final bool isToday;
  final bool isSelected;

  const _CalendarDayContainer({
    required this.day,
    this.isToday = false,
    this.isSelected = false,
  });

  @override
  Widget build(BuildContext context) {
    final isLeave = context.select<AttendanceProvider, bool>(
      (p) => p.isLeave(day),
    );
    final isUnusual = context.select<AttendanceProvider, bool>(
      (p) => p.isUnusual(day),
    );
    final isHoliday = context.select<AttendanceProvider, bool>(
      (p) => p.isHoliday(day),
    );
    final isPresent = context.select<AttendanceProvider, bool>(
      (p) => p.isPresent(day),
    );
    // A mandatory day is still a working day (present/absent still apply),
    // so it is marked with a ring rather than a status dot.
    final isMandatory = context.select<AttendanceProvider, bool>(
      (p) => p.isMandatory(day),
    );

    final isWeekend =
        day.weekday == DateTime.saturday || day.weekday == DateTime.sunday;
    final now = DateTime.now();
    final todayOnly = DateTime(now.year, now.month, now.day);
    final calendarDay = DateTime(day.year, day.month, day.day);

    final isPastOrToday =
        calendarDay.isBefore(todayOnly) || calendarDay == todayOnly;

    Color bgColor = AppColors.white;
    Color textColor = Theme.of(context).colorScheme.onSurface;
    final highlight = isToday || isSelected;
    return Padding(
      padding: const EdgeInsets.all(4),
      // Natural size, scaled down only if it still does not fit (large
      // system text): the cell can never overflow its row again.
      child: FittedBox(
        fit: BoxFit.scaleDown,
        child: Container(
          decoration: BoxDecoration(borderRadius: BorderRadius.circular(10)),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                decoration: BoxDecoration(
                  shape: BoxShape.circle,

                  border: Border.all(
                    color: highlight
                        ? KormiColors.info
                        : isMandatory
                        ? KormiColors.inkStrong
                        : Colors.white,
                    width: isMandatory && !highlight ? 1.5 : 1,
                  ),
                ),
                child: Text(
                  '${day.day}',
                  style: TextStyle(
                    fontSize: 17,
                    fontWeight: FontWeight.w500,
                    color: isUnusual ? AppColors.ColorD9D9D9 : textColor,
                  ),
                ),
              ),
              const SizedBox(height: 4),
              if (isPastOrToday) ...[
                if (isLeave)
                  _CalendarDot(color: AppColors.ColorF90000)
                else if (!isPresent && !isWeekend)
                  _CalendarDot(color: AppColors.colorF59E0B)
                else if (isPresent)
                  _CalendarDot(color: AppColors.Color00A63E)
                else if (isHoliday)
                  _CalendarDot(color: KormiColors.inkFaint)
                else
                  const SizedBox(height: 6),
              ] else
                const SizedBox(height: 6),
            ],
          ),
        ),
      ),
    );
  }
}

Widget _monthContainer({
  required DateTime focusedDay,
  required VoidCallback onPrevious,
  required VoidCallback onNext,
}) {
  // A Builder for the theme: this helper is a top-level function.
  return Builder(
    builder: (context) => Container(
      padding: const EdgeInsets.symmetric(vertical: 12),
      decoration: BoxDecoration(borderRadius: BorderRadius.circular(10)),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Container(
            decoration: BoxDecoration(
              color: Theme.of(context).colorScheme.surfaceContainerHighest,
              borderRadius: BorderRadius.circular(8),
            ),
            child: IconButton(
              icon: const Icon(Icons.chevron_left),
              onPressed: onPrevious,
            ),
          ),

          const SizedBox(width: 10),
          Expanded(
            child: Container(
              padding: const EdgeInsets.symmetric(vertical: 13),
              decoration: BoxDecoration(
                color: Theme.of(context).colorScheme.surfaceContainerHighest,
                borderRadius: BorderRadius.circular(8),
              ),
              child: Text(
                DateFormat('MMMM yyyy').format(focusedDay),
                textAlign: TextAlign.center,
                style: const TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
          ),
          const SizedBox(width: 10),
          Container(
            decoration: BoxDecoration(
              color: Theme.of(context).colorScheme.surfaceContainerHighest,
              borderRadius: BorderRadius.circular(8),
            ),
            child: IconButton(
              icon: const Icon(Icons.chevron_right),
              onPressed: onNext,
            ),
          ),
        ],
      ),
    ),
  );
}

class _LegendDot extends StatelessWidget {
  final Color color;
  final String text;
  final bool ring;
  const _LegendDot({
    required this.color,
    required this.text,
    this.ring = false,
  });
  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.center,
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        Container(
          width: 10,
          height: 10,
          decoration: BoxDecoration(
            color: ring ? null : color,
            border: ring ? Border.all(color: color, width: 1.5) : null,
            shape: BoxShape.circle,
          ),
        ),
        const SizedBox(width: 3),
        Text(
          text,
          style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w400),
        ),
      ],
    );
  }
}

class _CalendarDot extends StatelessWidget {
  final Color color;
  const _CalendarDot({required this.color});

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 6,
      height: 6,
      decoration: BoxDecoration(color: color, shape: BoxShape.circle),
    );
  }
}
