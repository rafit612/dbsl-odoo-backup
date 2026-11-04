import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:material_ui/material_ui.dart';
import 'package:intl/intl.dart';
import 'package:kormi_hr/core/const/all_design.dart';
import 'package:kormi_hr/features/manager/manager_approvals/models/model_leave_calendar_event.dart';
import 'package:kormi_hr/features/manager/manager_approvals/providers/manager_approvals_provider.dart';
import 'package:provider/provider.dart';

class WidgetLeaveCalendar extends StatelessWidget {
  const WidgetLeaveCalendar({super.key});

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<ManagerApprovalsProvider>();
    final currentMonth = provider.currentMonth;
    final days = const ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"];
    final monthLabel = DateFormat.yMMMM().format(currentMonth);

    final events = provider.calendarEvents;

    final firstDayOfMonth = DateTime(currentMonth.year, currentMonth.month, 1);
    final daysInMonth = DateTime(
      currentMonth.year,
      currentMonth.month + 1,
      0,
    ).day;

    /// Sunday-based index
    final startWeekday = firstDayOfMonth.weekday % 7;
    final totalCells = startWeekday + daysInMonth;

    List<LeaveCalendarEvent> _eventsForDate(
      DateTime date,
      List<LeaveCalendarEvent> events,
    ) {
      final normalized = DateTime(date.year, date.month, date.day);

      return events.where((e) {
        if (e.dateFrom == null || e.dateTo == null) return false;

        final from = DateTime(
          e.dateFrom!.year,
          e.dateFrom!.month,
          e.dateFrom!.day,
        );

        final to = DateTime(e.dateTo!.year, e.dateTo!.month, e.dateTo!.day);

        return !normalized.isBefore(from) && !normalized.isAfter(to);
      }).toList();
    }

    const double kCellHeight = 70;
    const double kDateHeight = 28;
    const double kGapBelowDate = 5;
    const double kEventTop = 33;

    return Container(
      padding: const EdgeInsets.symmetric(vertical: 12),
      decoration: KormiDecor.cardOf(context),
      child: Column(
        children: [
          /// ───── Header ─────
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12),
            child: Row(
              children: [
                _navButton(
                  icon: Icons.chevron_left,
                  onTap: provider.goToPreviousMonth,
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Container(
                    padding: const EdgeInsets.symmetric(vertical: 13),
                    decoration: BoxDecoration(
                      color: Theme.of(
                        context,
                      ).colorScheme.surfaceContainerHighest,
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Text(
                      monthLabel,
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.w400,
                        color: Theme.of(context).colorScheme.onSurface,
                      ),
                    ),
                  ),
                ),
                const SizedBox(width: 10),
                _navButton(
                  icon: Icons.chevron_right,
                  onTap: provider.goToNextMonth,
                ),
              ],
            ),
          ),

          const SizedBox(height: 10),

          /// ───── Legend ─────
          Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              _legendDot(AppColors.color007AFF, "Validated"),
              const SizedBox(width: 20),
              _legendDot(AppColors.colorFFAA00, "To Approve"),
              const SizedBox(width: 20),
              _legendDot(AppColors.ColorF90000, "Refused"),
            ],
          ),

          const SizedBox(height: 12),

          /// ───── Weekdays ─────
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: Theme.of(context).colorScheme.surfaceContainerLow,
            ),
            child: Row(
              children: days
                  .map(
                    (d) => Expanded(
                      child: Center(
                        child: Text(
                          d,
                          style: TextStyle(
                            fontSize: 11,
                            fontWeight: FontWeight.w600,
                            color: Theme.of(
                              context,
                            ).colorScheme.onSurfaceVariant,
                          ),
                        ),
                      ),
                    ),
                  )
                  .toList(),
            ),
          ),

          const SizedBox(height: 8),

          /// ───── Calendar Grid ─────
          Stack(
            children: [
              GridView.builder(
                shrinkWrap: true,
                physics: const NeverScrollableScrollPhysics(),
                itemCount: totalCells,

                gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                  crossAxisCount: 7,
                  crossAxisSpacing: 6,
                  mainAxisExtent: 70,

                  /// MUST be >= content height
                ),
                itemBuilder: (context, index) {
                  if (index < startWeekday) {
                    return const SizedBox.shrink();
                  }
                  final DateTime today = DateTime.now();

                  bool _isToday(DateTime d) {
                    return d.year == today.year &&
                        d.month == today.month &&
                        d.day == today.day;
                  }

                  final selectedDate = provider.selectedDate;

                  bool _isSelected(DateTime d) {
                    if (selectedDate == null) return false;

                    return d.year == selectedDate.year &&
                        d.month == selectedDate.month &&
                        d.day == selectedDate.day;
                  }

                  const double kCellHeight = 70;
                  const double kDateHeight = 28;
                  const double kGapBelowDate = 5;
                  const double kEventTop = 33;
                  final day = index - startWeekday + 1;

                  final date = DateTime(
                    currentMonth.year,
                    currentMonth.month,
                    day,
                  );

                  final normalizedDate = DateTime(
                    date.year,
                    date.month,
                    date.day,
                  );

                  int _weekdayIndex(DateTime d) => d.weekday % 7;

                  DateTime _stripTime(DateTime d) =>
                      DateTime(d.year, d.month, d.day);

                  List<LeaveCalendarEvent> _eventsForWeek(
                    DateTime weekStart,
                    DateTime weekEnd,
                    List<LeaveCalendarEvent> events,
                  ) {
                    return events.where((e) {
                      if (e.dateFrom == null || e.dateTo == null) return false;
                      return !(e.dateTo!.isBefore(weekStart) ||
                          e.dateFrom!.isAfter(weekEnd));
                    }).toList();
                  }

                  Color _eventColor(LeaveCalendarEvent e) {
                    switch (e.state) {
                      case 'refuse':
                      case 'cancel':
                        return AppColors.ColorF90000;
                      case 'confirm':
                        return AppColors.colorFFAA00;
                      case 'validate':
                        return AppColors.color007AFF;
                      case 'validate1':
                        return AppColors.colorFFAA00;

                      default:
                        return Theme.of(context).colorScheme.onSurfaceVariant;
                    }
                  }

                  final eventsForDay = _eventsForDate(
                    normalizedDate,
                    provider.calendarEvents,
                  );

                  final isUnusual =
                      provider.unusualDays[normalizedDate] == true;

                  return GestureDetector(
                    onTap: () {
                      provider.selectDate(normalizedDate);
                    },
                    child: SizedBox(
                      height: kCellHeight,
                      child: Column(
                        children: [
                          /// Date
                          SizedBox(
                            height: kDateHeight,
                            child: Center(
                              child: Container(
                                width: 28,
                                height: 28,
                                decoration: BoxDecoration(
                                  color: _isSelected(normalizedDate)
                                      ? Theme.of(context).colorScheme.surface
                                      : Colors.transparent,
                                  border: Border.all(
                                    color: _isSelected(normalizedDate)
                                        ? AppColors.appColor
                                        : _isToday(normalizedDate)
                                        ? AppColors.color007AFF
                                        : Colors.transparent,
                                    width: 2,
                                  ),
                                  shape: BoxShape.circle,
                                ),
                                alignment: Alignment.center,
                                child: Text(
                                  "$day",
                                  style: TextStyle(
                                    fontSize: 16,
                                    fontWeight: FontWeight.w600,
                                    color: _isToday(normalizedDate)
                                        ? Theme.of(
                                            context,
                                          ).colorScheme.onSurface
                                        : isUnusual
                                        ? Theme.of(
                                            context,
                                          ).colorScheme.onSurfaceVariant
                                        : Theme.of(
                                            context,
                                          ).colorScheme.onSurface,
                                  ),
                                ),
                              ),
                            ),
                          ),
                          Row(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: eventsForDay.take(3).map((e) {
                              return Container(
                                margin: const EdgeInsets.symmetric(
                                  horizontal: 2,
                                ),
                                width: 6,
                                height: 6,
                                decoration: BoxDecoration(
                                  shape: BoxShape.circle,
                                  color: _eventColor(e),
                                ),
                              );
                            }).toList(),
                          ),
                          if (eventsForDay.length > 3)
                            Padding(
                              padding: const EdgeInsets.only(top: 2),
                              child: Text(
                                "+${eventsForDay.length - 3}",
                                style: TextStyle(
                                  fontSize: 8,
                                  color: Theme.of(
                                    context,
                                  ).colorScheme.onSurfaceVariant,
                                ),
                              ),
                            ),
                        ],
                      ),
                    ),
                  );
                },
              ),
            ],
          ),
        ],
      ),
    );
  }

  /// ───── Helpers ─────

  static Widget _navButton({
    required IconData icon,
    required VoidCallback onTap,
  }) {
    // A Builder for the theme: this helper is static and has no context.
    return Builder(
      builder: (context) => Container(
        decoration: BoxDecoration(
          color: Theme.of(context).colorScheme.surfaceContainerHighest,
          borderRadius: BorderRadius.circular(8),
        ),
        child: IconButton(
          icon: Icon(icon, color: Theme.of(context).colorScheme.onSurface),
          onPressed: onTap,
        ),
      ),
    );
  }

  static Widget _legendDot(Color color, String label) {
    return Row(
      children: [
        Container(
          width: 8,
          height: 8,
          decoration: BoxDecoration(color: color, shape: BoxShape.circle),
        ),
        const SizedBox(width: 6),
        Text(
          label,
          style: TextStyle(fontSize: 14, fontWeight: FontWeight.w400),
        ),
      ],
    );
  }
}
