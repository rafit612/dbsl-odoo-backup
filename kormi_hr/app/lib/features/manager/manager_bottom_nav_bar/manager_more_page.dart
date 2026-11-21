import 'package:material_ui/material_ui.dart';

import '../../../core/api/kormi_plane.dart';
import '../../../core/design/kormi_tokens.dart';
import '../../../core/design/kormi_type.dart';
import '../../../core/design/kormi_ui.dart';
import '../../about/about_page.dart';
import '../../ai/ai_assistant_page.dart';
import '../../about/my_company_page.dart';
import '../../employee/attendance/page/attendance_page.dart';
import '../../employee/dashboard/page/dashboard_page.dart';
import '../../employee/leave/pages/leave_page.dart';
import '../../leave_workspace/portal_leave_page.dart';
import '../../leave_workspace/portal_workspace.dart';
import '../../profile/pages/profile_screen.dart';
import '../../payroll/payroll_pages.dart';
import '../../recruitment/recruitment_pages.dart';
import '../../ai/ai_features.dart';
import '../../ai/ai_report_page.dart';
import '../../expenses/expense_pages.dart';
import '../../approvals/approval_pages.dart';
import '../../timesheets/timesheets_page.dart';
import '../../settings/pages/settings_screen.dart';
import '../../workforce/workspaces_page.dart';
import '../../hik/hik_entry.dart';
import '../../hik/hik_odoo.dart';

/// More: three named groups instead of a stack of look-alike cards, so
/// "my own stuff" and "the company's stuff" stop competing for the same
/// glance.
class ManagerMorePage extends StatelessWidget {
  const ManagerMorePage({super.key});

  @override
  Widget build(BuildContext context) {
    final portal = KormiAccess.usesPortalPlane;
    final self = <Widget>[
      if (KormiAccess.canCheckIn)
        _row(
          context,
          Icons.fingerprint_rounded,
          'My day',
          'Check in or out and see today',
          KormiColors.success,
          () => const DashboardPage(),
        ),
      if (KormiAccess.canViewAttendance)
        _row(
          context,
          Icons.history_rounded,
          'My attendance',
          'Your own check-ins and hours',
          KormiColors.info,
          () => portal ? const PortalAttendancePage() : AttendancePage(),
        ),
      if (KormiAccess.canRequestLeave)
        _row(
          context,
          Icons.event_available_rounded,
          'My time off',
          'Balances and your own requests',
          KormiColors.warning,
          () => portal ? const PortalLeavePage() : LeavePage(),
        ),
      // Shown only when the server reports them: Odoo payroll (Enterprise)
      // or Dot BD payroll (Community), and the Timesheets app.
      if (KormiAccess.payrollBackend != null &&
          (!portal || KormiAccess.canViewPayroll))
        _row(
          context,
          Icons.payments_rounded,
          'My payslips',
          KormiAccess.payrollBackend == 'native'
              ? 'Odoo payslips, earnings and deductions'
              : 'Dot BD payslips, earnings and deductions',
          KormiColors.brand,
          () => const PayrollPage(),
        ),
      if (KormiAccess.hasTimesheets)
        _row(
          context,
          Icons.timer_rounded,
          'My timesheets',
          'Log time and see this week',
          KormiColors.odoo,
          () => const TimesheetsPage(),
        ),
    ];

    return ListView(
      padding: const EdgeInsets.fromLTRB(
        KormiSpace.md,
        KormiSpace.md,
        KormiSpace.md,
        KormiSpace.xxl,
      ),
      children: [
        const KormiHeroPanel(
          label: 'kormiDotHRM',
          title: 'Your workspace',
          subtitle: 'The tools and preferences that keep your day running.',
        ),
        const SizedBox(height: KormiSpace.lg),
        if (self.isNotEmpty) ...[
          const KormiSectionHeader(title: 'Just for you'),
          ..._spaced(self),
          const SizedBox(height: KormiSpace.lg),
        ],
        // Hikvision terminals: admins only, and only with the latest Hikvision module.
        HikEntries(backend: HikOdoo.backend),
        const KormiSectionHeader(title: 'Your company'),
        ..._spaced([
          KormiInsightRow(
            icon: Icons.auto_awesome_rounded,
            tone: KormiColors.info,
            title: 'HR Assistant',
            subtitle: 'Ask about attendance, time off, payroll and people',
            onTap: () => Navigator.push(
              context,
              MaterialPageRoute(builder: (_) => const AiAssistantPage()),
            ),
          ),
          // Only where the AI can write it (hidden otherwise).
          AiGate(
            feature: 'report',
            builder: (context) => KormiInsightRow(
              icon: Icons.summarize_rounded,
              tone: const Color(0xFF7C3AED),
              title: 'Monthly HR report',
              subtitle: 'Written by AI from your Odoo numbers',
              onTap: () => Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => const AiReportPage()),
              ),
            ),
          ),
          KormiInsightRow(
            icon: Icons.work_rounded,
            tone: KormiColors.brand,
            title: 'HR workspace',
            subtitle: 'Payroll and every HR tool in one list',
            trailing: const KormiOdooTag(),
            onTap: () => Navigator.push(
              context,
              MaterialPageRoute(builder: (_) => const WorkspacesPage()),
            ),
          ),
          if (KormiAccess.canOpenExpenses)
            KormiInsightRow(
              icon: Icons.receipt_long_rounded,
              tone: KormiColors.brand,
              title: 'Expenses',
              subtitle: KormiAccess.expensesReadOnly
                  ? "Your team's expenses (view only)"
                  : KormiAccess.canApproveExpenses
                  ? 'Your expenses and the ones to approve'
                  : 'Receipts, reimbursements and their status',
              onTap: () => Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => const ExpensesPage()),
              ),
            ),
          if (KormiAccess.canOpenApprovals)
            KormiInsightRow(
              icon: Icons.approval_rounded,
              tone: KormiColors.odoo,
              title: 'Approvals',
              subtitle: KormiAccess.approvalsReadOnly
                  ? "Your team's requests (view only)"
                  : 'Trips, purchases, payments and other requests',
              trailing: const KormiOdooTag(label: 'Enterprise'),
              onTap: () => Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => const ApprovalsPage()),
              ),
            ),
          if (KormiAccess.canViewRecruitment)
            KormiInsightRow(
              icon: Icons.person_search_rounded,
              tone: KormiColors.info,
              title: 'Recruitment',
              subtitle: 'Job positions, applications and CVs',
              onTap: () => Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => const RecruitmentJobsPage()),
              ),
            ),
          KormiInsightRow(
            icon: Icons.apartment_rounded,
            tone: KormiColors.odoo,
            title: 'My company',
            subtitle: 'Your company details from Odoo',
            trailing: const KormiOdooTag(),
            onTap: () => Navigator.push(
              context,
              MaterialPageRoute(builder: (_) => const MyCompanyPage()),
            ),
          ),
        ]),
        const SizedBox(height: KormiSpace.lg),
        const KormiSectionHeader(title: 'Account'),
        ..._spaced([
          KormiInsightRow(
            icon: Icons.person_rounded,
            tone: KormiColors.success,
            title: 'My profile',
            subtitle: 'Personal details and accounts',
            onTap: () => Navigator.push(
              context,
              MaterialPageRoute(builder: (_) => const ProfileScreen()),
            ),
          ),
          KormiInsightRow(
            icon: Icons.tune_rounded,
            tone: KormiColors.inkMuted,
            title: 'Settings',
            subtitle: 'Language and security',
            onTap: () => Navigator.push(
              context,
              MaterialPageRoute(builder: (_) => const SettingsScreen()),
            ),
          ),
          KormiInsightRow(
            icon: Icons.info_rounded,
            tone: KormiColors.brand,
            title: 'About kormiDotHRM',
            subtitle: 'Dot BD Solutions and connected modules',
            onTap: () => Navigator.push(
              context,
              MaterialPageRoute(builder: (_) => const AboutPage()),
            ),
          ),
        ]),
        const SizedBox(height: KormiSpace.xl),
        Center(
          child: Text(
            'kormiDotHRM · Dot BD Solutions Limited',
            style: KormiType.caption(),
          ),
        ),
      ],
    );
  }

  static List<Widget> _spaced(List<Widget> rows) => [
    for (var i = 0; i < rows.length; i++) ...[
      if (i > 0) const SizedBox(height: KormiSpace.xs),
      rows[i],
    ],
  ];

  static Widget _row(
    BuildContext context,
    IconData icon,
    String title,
    String subtitle,
    Color tone,
    Widget Function() page,
  ) => KormiInsightRow(
    icon: icon,
    tone: tone,
    title: title,
    subtitle: subtitle,
    onTap: () => Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => Scaffold(
          appBar: AppBar(title: Text(title)),
          body: page(),
        ),
      ),
    ),
  );
}
