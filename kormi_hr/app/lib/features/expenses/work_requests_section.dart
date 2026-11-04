import 'package:material_ui/material_ui.dart';

import '../../core/api/kormi_api.dart';
import '../../core/api/kormi_plane.dart';
import '../../core/design/kormi_tokens.dart';
import '../../core/design/kormi_ui.dart';
import '../approvals/approval_pages.dart';
import 'expense_pages.dart';

/// Expense and Approvals numbers for a dashboard; every tile opens its list.
///
/// Each person sees their own share: their expenses and requests, what waits
/// for their approval, and — for All Approvers / Administrators and Approval
/// Officers — the company's. Internal users only; draws nothing for portal
/// users or where the server has neither app.
class WorkRequestsSection extends StatefulWidget {
  const WorkRequestsSection({super.key, this.wide = false});

  final bool wide;

  static bool get available =>
      KormiAccess.canOpenExpenses || KormiAccess.canOpenApprovals;

  @override
  State<WorkRequestsSection> createState() => WorkRequestsSectionState();
}

class WorkRequestsSectionState extends State<WorkRequestsSection> {
  Map<String, Object?>? _expenses;
  Map<String, Object?>? _approvals;

  @override
  void initState() {
    super.initState();
    reload();
  }

  Future<void> reload() async {
    final expense = KormiAccess.canOpenExpenses
        ? KormiApi.expensesSummary()
        : null;
    final approval = KormiAccess.canOpenApprovals
        ? KormiApi.approvalsSummary()
        : null;
    final e = await expense;
    final a = await approval;
    if (!mounted) return;
    setState(() {
      _expenses = e != null && e.ok ? e.data : null;
      _approvals = a != null && a.ok ? a.data : null;
    });
  }

  Future<void> _open(Widget page) async {
    await Navigator.push(context, MaterialPageRoute(builder: (_) => page));
    if (mounted) reload();
  }

  String _n(Object? count, String noun) {
    final n = count is num ? count.toInt() : 0;
    return '$n $noun${n == 1 ? '' : 's'}';
  }

  Map<String, Object?> _map(Object? value) =>
      value is Map ? Map<String, Object?>.from(value) : const {};

  @override
  Widget build(BuildContext context) {
    if (!WorkRequestsSection.available) return const SizedBox.shrink();
    final tiles = <Widget>[];
    final e = _expenses;
    if (e != null) {
      final symbol = '${e['symbol'] ?? ''}';
      final mine = _map(e['mine']);
      final draft = _map(mine['draft']);
      final submitted = _map(mine['submitted']);
      final toPay = _map(mine['to_pay']);
      if (e['to_approve'] != null) {
        final queue = _map(e['to_approve']);
        tiles.add(
          KormiStatTile(
            icon: Icons.fact_check_rounded,
            value: '${queue['count'] ?? 0}',
            label: 'To approve',
            caption: kormiMoney(queue['amount'], symbol),
            tone: KormiColors.brand,
            onTap: () => _open(const ExpensesPage(tab: 'to_approve')),
          ),
        );
      }
      final company = _map(e['company']);
      if (company.isNotEmpty) {
        final month = _map(company['this_month']);
        final unpaid = _map(company['approved_unpaid']);
        tiles
          ..add(
            KormiStatTile(
              icon: Icons.stacked_bar_chart_rounded,
              value: kormiMoney(month['amount'], symbol),
              label: 'This month',
              caption:
                  '${_n(month['count'], 'expense')}, '
                  '${KormiAccess.expensesReadOnly ? 'your team' : 'company'}',
              tone: KormiColors.info,
              onTap: () => _open(const ExpensesPage(tab: 'all')),
            ),
          )
          ..add(
            KormiStatTile(
              icon: Icons.payments_rounded,
              value: kormiMoney(unpaid['amount'], symbol),
              label: 'Approved, unpaid',
              caption: '${_n(unpaid['count'], 'expense')} to pay',
              tone: KormiColors.warning,
              onTap: () =>
                  _open(const ExpensesPage(tab: 'all', state: 'to_pay')),
            ),
          );
      }
      if (KormiAccess.canUseExpenses) {
        tiles
          ..add(
            KormiStatTile(
              icon: Icons.receipt_long_rounded,
              value: '${submitted['count'] ?? 0}',
              label: 'My expenses',
              caption: 'Waiting · ${kormiMoney(submitted['amount'], symbol)}',
              tone: KormiColors.info,
              onTap: () => _open(const ExpensesPage(state: 'submitted')),
            ),
          )
          ..add(
            KormiStatTile(
              icon: Icons.edit_note_rounded,
              value: '${draft['count'] ?? 0}',
              label: 'My drafts',
              caption: (toPay['amount'] as num? ?? 0) > 0
                  ? 'To reimburse · ${kormiMoney(toPay['amount'], symbol)}'
                  : 'Not submitted yet',
              tone: KormiColors.inkMuted,
              onTap: () => _open(const ExpensesPage(state: 'draft')),
            ),
          );
      }
    }
    final a = _approvals;
    if (a != null) {
      final mine = _map(a['mine']);
      if (KormiAccess.canReviewApprovals || (a['to_review'] as num? ?? 0) > 0) {
        tiles.add(
          KormiStatTile(
            icon: Icons.approval_rounded,
            value: '${a['to_review'] ?? 0}',
            label: 'To review',
            caption: 'Odoo Approvals',
            tone: KormiColors.odoo,
            onTap: () => _open(const ApprovalsPage(initialTab: 1)),
          ),
        );
      }
      final company = _map(a['company']);
      if (company.isNotEmpty) {
        tiles.add(
          KormiStatTile(
            icon: Icons.domain_verification_rounded,
            value: '${company['pending'] ?? 0}',
            label: 'Open requests',
            caption:
                '${company['approved'] ?? 0} approved · '
                '${company['refused'] ?? 0} refused',
            tone: KormiColors.odoo,
            onTap: () => _open(
              ApprovalsPage(initialTab: KormiAccess.approvalsReadOnly ? 0 : 2),
            ),
          ),
        );
      }
      if (!KormiAccess.approvalsReadOnly) {
        tiles.add(
          KormiStatTile(
            icon: Icons.outbox_rounded,
            value: '${mine['pending'] ?? 0}',
            label: 'My requests',
            caption:
                '${mine['approved'] ?? 0} approved · ${mine['new'] ?? 0} drafts',
            tone: KormiColors.success,
            onTap: () => _open(const ApprovalsPage(status: 'pending')),
          ),
        );
      }
    }
    if (tiles.isEmpty) return const SizedBox.shrink();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const SizedBox(height: KormiSpace.lg),
        KormiSectionHeader(
          title: _approvals != null && _expenses != null
              ? 'Expenses & approvals'
              : _expenses != null
              ? 'Expenses'
              : 'Approvals',
        ),
        KormiTileGrid(wide: widget.wide, children: tiles),
      ],
    );
  }
}
