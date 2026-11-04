import 'package:kormi_hr/features/ai/ai_features.dart';
import 'package:material_ui/material_ui.dart';
import 'package:lottie/lottie.dart';
import 'package:kormi_hr/core/services/odoo_session_manager.dart';
import 'package:kormi_hr/core/const/all_design.dart';
import 'package:kormi_hr/core/const/pagination.dart';
import 'package:kormi_hr/features/manager/manager_approvals/providers/manager_approvals_provider.dart';
import 'package:kormi_hr/features/manager/manager_approvals/widgets/app_shimmer.dart';
import 'package:kormi_hr/features/manager/manager_approvals/widgets/widget_timeoff_card.dart';
import 'package:provider/provider.dart';

class WidgetManagerTimeOffViewPage extends StatelessWidget {
  const WidgetManagerTimeOffViewPage({super.key});

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<ManagerApprovalsProvider>();

    /// Initial load for TimeOff
    if (provider.isTimeOffLoading) {
      return ListView.separated(
        padding: const EdgeInsets.symmetric(vertical: 12),
        itemCount: 6,
        separatorBuilder: (_, __) => const SizedBox(height: 10),
        itemBuilder: (_, __) => const WidgetTimeOffCardShimmer(),
      );
    }

    if (provider.timeOffList.isEmpty) {
      return ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        children: [
          SizedBox(
            height: MediaQuery.of(context).size.height * 0.6,
            child: Center(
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
                    "No Timeoff Records Found",
                    style: TextStyle(
                      fontSize: 18,
                      color: AppColors.blackColor,
                      fontWeight: FontWeight.bold,
                      letterSpacing: 0,
                    ),
                  ),
                  const SizedBox(height: 10),
                ],
              ),
            ),
          ),
        ],
      );
    }

    return ListView.separated(
      padding: const EdgeInsets.symmetric(vertical: 12),
      separatorBuilder: (_, __) => const SizedBox(height: 10),
      // One extra row while older requests remain: it is the spinner the
      // person sees if they out-scroll the fetch.
      itemCount:
          provider.timeOffList.length + (provider.hasMoreTimeOff ? 1 : 0),
      itemBuilder: (context, index) {
        // Ask for the next page a couple of rows early, so it is usually
        // already here by the time the list gets there.
        if (provider.hasMoreTimeOff &&
            KormiPaging.shouldLoadMore(index, provider.timeOffList.length)) {
          Future.microtask(provider.loadMoreTimeOff);
        }
        if (index >= provider.timeOffList.length) {
          return const Padding(
            padding: EdgeInsets.symmetric(vertical: 20),
            child: Center(
              child: SizedBox(
                height: 22,
                width: 22,
                child: CircularProgressIndicator(strokeWidth: 2),
              ),
            ),
          );
        }
        final item = provider.timeOffList[index];
        final imageBytes = provider.getEmployeeImage(item.employeeId);
        if (imageBytes == null) {
          Future.microtask(() {
            provider.loadEmployeeImage(item.employeeId);
          });
        }
        final bool isCancelled = item.state == 'cancel';
        final isValidating = provider.isValidating(item.id);
        final isRefusing = provider.isRefusing(item.id);
        final majorVersion = provider.serverMajorVersion ?? 19;
        final hideButtonsForV18 =
            majorVersion == 18 &&
            (item.state == "validate" || item.state == "refuse");
        return WidgetTimeOffCard(
          employeeName: item.employeeName.toString(),
          leaveType: item.leaveTypeName,
          statesss: item.state == 'cancel' || hideButtonsForV18,
          dateRange:
              "${item.dateFromFormatted} – ${item.dateToFormatted} . ${item.durationDisplay}",
          reason: item.description,
          status: item.state == 'cancel'
              ? 'Cancelled'
              : item.state == 'validate'
              ? 'Approved'
              : item.state == 'validate1'
              ? "Second Approval"
              : item.state == "refuse"
              ? "Refused"
              : 'To Approve',
          actionName: majorVersion == 19
              ? "Validate"
              : item.state == "validate1"
              ? "Validate"
              : "Approve",
          imageBytes: imageBytes,
          onValidate: isValidating
              ? null
              : () => provider.validateTimeOff(item.id, item.state),
          onRefuse: isRefusing ? null : () => provider.refuseTimeOff(item.id),
          isValidating: isValidating,
          isRefusing: isRefusing,
          // AI: who else is off, the balance, holidays — the manager decides.
          footer: item.state == 'confirm' || item.state == 'validate1'
              ? AiCheckPanel(model: 'hr.leave', resId: item.id)
              : null,
        );
      },
    );
  }
}
