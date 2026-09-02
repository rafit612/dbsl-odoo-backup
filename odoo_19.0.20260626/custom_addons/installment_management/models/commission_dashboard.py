# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta


class CommissionDashboard(models.Model):
    _name = 'commission.dashboard'
    _description = 'Installment Management Dashboard'

    name = fields.Char(string='Dashboard Name', default='Management Dashboard')

    @api.model
    def get_dashboard_statistics(self, date_from=None, date_to=None):
        """
        Get comprehensive dashboard statistics
        Returns all KPIs for the dashboard
        date_from: Filter from date (optional)
        date_to: Filter to date (optional)
        """
        InstallmentPlan = self.env['installment.plan']
        InstallmentSchedule = self.env['installment.schedule']
        PaymentStructure = self.env['installment.payment.structure']
        CommissionRecord = self.env['commission.record']
        CommissionWithdrawal = self.env['commission.withdrawal']
        PaymentReceipt = self.env['installment.payment.receipt']
        PaymentRefund = self.env['installment.payment.refund']
        SmsLog = self.env['installment.sms.log']

        # Build date filter domain
        date_domain = []
        if date_from:
            date_domain.append(('create_date', '>=', date_from))
        if date_to:
            date_domain.append(('create_date', '<=', date_to))

        # Get current company
        current_company = self.env.company

        # Installment Plans Statistics
        plan_domain = [
            ('state', 'in', ['confirmed', 'in_progress', 'completed']),
            ('company_id', '=', current_company.id)
        ] + date_domain
        confirmed_plans = InstallmentPlan.search(plan_domain)

        total_sales = sum(confirmed_plans.mapped('total_amount'))
        total_plans_count = len(confirmed_plans)

        # Booking Records = Payment Structures (Booking Money, Down Payment, etc.)
        structure_domain = [('company_id', '=', current_company.id)] + date_domain
        all_structures = PaymentStructure.search(structure_domain)
        booking_count = len(all_structures)
        paid_structures = all_structures.filtered(lambda s: s.is_paid)
        unpaid_structures = all_structures.filtered(lambda s: not s.is_paid)
        structure_paid_amount = sum(paid_structures.mapped('amount'))
        structure_unpaid_amount = sum(unpaid_structures.mapped('amount'))

        # Total Commission (optimized with _read_group)
        commission_groups = CommissionRecord._read_group(
            [('company_id', '=', current_company.id), ('state', 'in', ['approved', 'paid', 'pending'])],
            groupby=['state'],
            aggregates=['commission_amount:sum'],
        )
        total_commission = 0.0
        pending_commission = 0.0
        for state, commission_amount in commission_groups:
            if state in ('approved', 'paid'):
                total_commission += commission_amount or 0.0
            elif state == 'pending':
                pending_commission += commission_amount or 0.0

        # Commission Withdrawals (optimized with _read_group)
        withdrawal_groups = CommissionWithdrawal._read_group(
            [('company_id', '=', current_company.id), ('state', 'in', ['paid', 'submitted', 'approved'])],
            groupby=['state'],
            aggregates=['withdrawal_amount:sum'],
        )
        total_withdrawn = 0.0
        pending_withdrawal = 0.0
        for state, withdrawal_amount in withdrawal_groups:
            if state == 'paid':
                total_withdrawn += withdrawal_amount or 0.0
            elif state in ('submitted', 'approved'):
                pending_withdrawal += withdrawal_amount or 0.0

        # Installment Schedule Statistics
        schedule_domain = [('company_id', '=', current_company.id)] + date_domain
        # The schedule is aggregated in SQL, not loaded.
        #
        # This used to be `InstallmentSchedule.search(schedule_domain)`, which
        # on this database pulls 392,246 records into the ORM, followed by a
        # dozen `.filtered()` / `.mapped()` passes over them in Python. That
        # single line was most of a 24-second endpoint, and the dashboard
        # calls three like it. Every figure below is a group-by, so one query
        # answers all of them.
        today = fields.Date.context_today(self)
        # `installment_schedule.company_id` is a RELATED, non-stored field
        # (related='plan_id.company_id'), so there is no column of that name
        # and raw SQL cannot read it — the ORM was resolving it by traversing
        # the plan. Join the plan and filter there instead.
        sched_from = ('FROM installment_schedule s '
                      'JOIN installment_plan p ON p.id = s.plan_id')
        sched_where = 'WHERE p.company_id = %s'
        sched_params = [current_company.id]
        if date_from:
            sched_where += ' AND s.create_date >= %s'
            sched_params.append(date_from)
        if date_to:
            sched_where += ' AND s.create_date <= %s'
            sched_params.append(date_to)

        self.env.cr.execute("""
            SELECT count(*)                                        AS rows_total,
                   coalesce(sum(s.amount), 0)                      AS amount_total,
                   coalesce(sum(s.paid_amount), 0)                 AS paid_total,
                   count(*) FILTER (WHERE s.state = 'paid')        AS rows_paid,
                   count(*) FILTER (WHERE s.state <> 'paid'
                                      AND (s.due_date IS NULL OR s.due_date >= %s))
                                                                   AS rows_due,
                   coalesce(sum(s.amount - coalesce(s.paid_amount, 0))
                            FILTER (WHERE s.state <> 'paid'
                                      AND (s.due_date IS NULL OR s.due_date >= %s)), 0)
                                                                   AS amount_due,
                   count(*) FILTER (WHERE s.state <> 'paid'
                                      AND s.due_date < %s)         AS rows_overdue,
                   coalesce(sum(s.amount - coalesce(s.paid_amount, 0))
                            FILTER (WHERE s.state <> 'paid'
                                      AND s.due_date < %s), 0)     AS amount_overdue,
                   count(DISTINCT s.invoice_id)                    AS invoiced
        """ + sched_from + ' ' + sched_where, [today, today, today, today] + sched_params)
        sched = self.env.cr.dictfetchone() or {}

        total_installment_paid = float(sched.get('paid_total') or 0)
        total_amount_due = float(sched.get('amount_due') or 0)
        total_overdue_amount = float(sched.get('amount_overdue') or 0)
        schedules_total = int(sched.get('rows_total') or 0)
        schedules_paid = int(sched.get('rows_paid') or 0)
        schedules_due = int(sched.get('rows_due') or 0)
        schedules_overdue = int(sched.get('rows_overdue') or 0)
        schedules_amount_total = float(sched.get('amount_total') or 0)

        # Total Paid = Payment Structures Paid + Installment Schedules Paid
        total_amount_paid = structure_paid_amount + total_installment_paid

        # Total Payment Structures Amount
        total_payment_structure = sum(all_structures.mapped('amount'))

        # Payment Receipts
        all_receipts = PaymentReceipt.search([('company_id', '=', current_company.id)])
        total_receipts = len(all_receipts)
        total_receipt_amount = sum(all_receipts.mapped('amount'))

        # Payment Refunds
        all_refunds = PaymentRefund.search([('company_id', '=', current_company.id)])
        total_refunds = len(all_refunds)
        total_refund_amount = sum(all_refunds.mapped('amount'))

        # SMS Statistics
        all_sms = SmsLog.search([('company_id', '=', current_company.id)])
        sent_sms = all_sms.filtered(lambda s: s.state == 'sent')
        failed_sms = all_sms.filtered(lambda s: s.state == 'failed')

        # Invoices (from schedules AND plans)
        # Count invoices from installment schedules (monthly payments)
        # Invoice ids from the schedule, again without loading it.
        self.env.cr.execute('SELECT DISTINCT s.invoice_id ' + sched_from + ' '
                            + sched_where + ' AND s.invoice_id IS NOT NULL',
                            sched_params)
        schedule_invoice_ids = {r[0] for r in self.env.cr.fetchall()}

        # Count invoices from installment plans (booking money, down payment, payment structure)
        AccountMove = self.env['account.move']
        # search_read for the ids alone, not a browsed recordset: the only
        # thing wanted is the set of ids, and this domain can span a large
        # slice of the 100,374 account_move rows.
        plan_invoice_ids = {r['id'] for r in AccountMove.search_read([
            ('installment_plan_id', 'in', confirmed_plans.ids),
            ('company_id', '=', current_company.id),
            ('state', '!=', 'cancel')
        ], ['id'])}

        # Combine both sets to get unique total
        all_invoice_ids = schedule_invoice_ids | plan_invoice_ids
        total_invoices = len(all_invoice_ids)

        # Successful plans
        # "Completed plans where every installment is paid", counted in SQL.
        # The loop this replaces walked `plan.installment_schedule_ids` for
        # each completed plan, which on a plan with 144 installments means
        # fetching all of them just to ask whether any is unpaid.
        self.env.cr.execute("""
            SELECT count(*) FROM installment_plan p
             WHERE p.state = 'completed' AND p.company_id = %s
               AND EXISTS (SELECT 1 FROM installment_schedule s
                            WHERE s.plan_id = p.id)
               AND NOT EXISTS (SELECT 1 FROM installment_schedule s
                                WHERE s.plan_id = p.id AND s.state <> 'paid')
        """, [current_company.id])
        successful_plans_count = self.env.cr.fetchone()[0]

        # Sales Orders (linked to plans if exists)
        sale_orders = set()
        for plan in confirmed_plans:
            if hasattr(plan, 'sale_order_id') and plan.sale_order_id:
                sale_orders.add(plan.sale_order_id.id)

        # Collection Rate: Payments made on time vs total due
        # Total expected = payment structures + installment schedules
        total_expected = total_payment_structure + schedules_amount_total
        # Total collected = structures paid + installments paid
        total_collected = total_amount_paid
        payment_collection_rate = (total_collected / total_expected * 100) if total_expected else 0

        return {
            # Plans
            'total_sales': total_sales,
            'total_plans': total_plans_count,
            'booking_records': booking_count,
            'confirmed_plans': total_plans_count,
            'successful_plans': successful_plans_count,

            # Commission
            'total_commission': total_commission,
            'pending_commission': pending_commission,
            'total_withdrawn': total_withdrawn,
            'pending_withdrawal': pending_withdrawal,
            'commission_balance': total_commission - total_withdrawn,

            # Installments/Schedules
            'total_schedules': schedules_total,
            'paid_schedules': schedules_paid,
            'due_schedules': schedules_due,
            'overdue_schedules': schedules_overdue,
            'total_amount_paid': total_amount_paid,  # Structures + Installments
            'total_amount_due': total_amount_due,
            'total_overdue_amount': total_overdue_amount,

            # Payment Structures (Upfront Payments)
            'total_payment_structure': total_payment_structure,
            'paid_payment_structure': structure_paid_amount,
            'unpaid_payment_structure': structure_unpaid_amount,
            'paid_upfront_count': len(paid_structures),
            'unpaid_upfront_count': len(unpaid_structures),
            'total_upfront_count': len(all_structures),

            # Payments
            'total_receipts': total_receipts,
            'total_receipt_amount': total_receipt_amount,
            'total_refunds': total_refunds,
            'total_refund_amount': total_refund_amount,

            # Others
            'total_invoices': total_invoices,
            'total_sms_sent': len(sent_sms),
            'total_sms_failed': len(failed_sms),
            'total_sale_orders': len(sale_orders),

            # Rates
            'payment_collection_rate': payment_collection_rate,

            # Project + Investment KPIs (Phase A/D)
            **self._compute_project_investment_kpis(current_company, date_domain),
        }

    def _compute_project_investment_kpis(self, company, date_domain):
        """Aggregates project + investment metrics for the dashboard."""
        Project = self.env['project.project']
        Investment = self.env['investment.record']
        RoyaltyLine = self.env['investment.royalty.line']
        CommissionRecord = self.env['commission.record']

        projects = Project.search([
            ('is_real_estate', '=', True),
            ('company_id', 'in', (False, company.id)),
        ])

        investments = Investment.search([
            ('company_id', '=', company.id),
        ] + date_domain)
        active_states = ('confirmed', 'active', 'matured')
        active_investments = investments.filtered(lambda i: i.state in active_states)

        capital_raised = sum(active_investments.mapped('amount'))
        capital_target = sum(projects.mapped('capital_target'))
        units_total = sum(projects.mapped('total_units'))
        units_sold = sum(projects.mapped('units_sold'))

        # Royalty obligation: pending + due lines
        pending_lines = RoyaltyLine.search([
            ('record_id.company_id', '=', company.id),
            ('state', 'in', ('pending', 'due')),
        ])
        royalty_obligation = sum(pending_lines.mapped('expected_amount'))

        # Royalty already paid
        paid_lines = RoyaltyLine.search([
            ('record_id.company_id', '=', company.id),
            ('state', '=', 'paid'),
        ])
        royalty_paid = sum(paid_lines.mapped('expected_amount'))

        # Referral commission generated for investors
        referral_amount = sum(CommissionRecord.search([
            ('company_id', '=', company.id),
            ('stream_type', '=', 'referral'),
        ]).mapped('commission_amount'))

        # Maturing in next 30 / 90 days
        today = fields.Date.today()
        in_30 = today + timedelta(days=30)
        in_90 = today + timedelta(days=90)
        maturing_30 = Investment.search_count([
            ('company_id', '=', company.id),
            ('state', 'in', active_states),
            ('end_date', '>=', today), ('end_date', '<=', in_30),
        ])
        maturing_90 = Investment.search_count([
            ('company_id', '=', company.id),
            ('state', 'in', active_states),
            ('end_date', '>=', today), ('end_date', '<=', in_90),
        ])

        return {
            'total_projects': len(projects),
            'capital_raised': capital_raised,
            'capital_target': capital_target,
            'capital_raise_rate': (capital_raised / capital_target * 100) if capital_target else 0,
            'units_total': units_total,
            'units_sold': units_sold,
            'units_available': max(units_total - units_sold, 0),
            'unit_sell_through_rate': (units_sold / units_total * 100) if units_total else 0,

            'total_investments': len(investments),
            'active_investments': len(active_investments),
            'matured_investments': len(investments.filtered(lambda i: i.state == 'matured')),

            'royalty_obligation': royalty_obligation,
            'royalty_paid': royalty_paid,
            'referral_commission': referral_amount,

            'maturing_30_days': maturing_30,
            'maturing_90_days': maturing_90,
            **self._compute_advanced_kpis(company),
        }

    def _compute_advanced_kpis(self, company):
        """Customer / Salesman / Project pinboard / Sparklines / Donut / Funnel."""
        Plan = self.env['installment.plan']
        Schedule = self.env['installment.schedule']
        Commission = self.env['commission.record']
        Partner = self.env['res.partner']
        Project = self.env['project.project']
        Investment = self.env['investment.record']
        today = fields.Date.today()
        month_start = today.replace(day=1)

        # ─── Customer KPIs ──────────────────────────────────────
        customers = Partner.search([
            ('customer_rank', '>', 0),
        ])
        customers_with_plans = Partner.search([
            ('customer_rank', '>', 0),
            ('installment_plan_ids', '!=', False),
        ])
        new_customers_month = Partner.search_count([
            ('customer_rank', '>', 0),
            ('create_date', '>=', fields.Datetime.to_datetime(month_start)),
        ])
        active_customers = Partner.search_count([
            ('customer_rank', '>', 0),
            ('installment_plan_ids.state', 'in', ('confirmed', 'in_progress')),
        ])
        defaulter_count = Partner.search_count([
            ('payment_classification', 'in', ('defaulter', 'partial_defaulter', 'non_payer')),
        ]) if 'payment_classification' in Partner._fields else 0

        avg_score = 0.0
        if 'payment_score' in Partner._fields and customers_with_plans:
            scores = customers_with_plans.mapped('payment_score')
            avg_score = sum(scores) / len(scores) if scores else 0.0

        classification_breakdown = {}
        if 'payment_classification' in Partner._fields:
            for cls in ('fully_paid_on_time', 'paying_on_time', 'late_payer',
                        'chronic_late', 'defaulter', 'partial_defaulter', 'non_payer'):
                classification_breakdown[cls] = Partner.search_count([
                    ('payment_classification', '=', cls),
                ])

        # ─── Plan state funnel ──────────────────────────────────
        plan_states = ('draft', 'confirmed', 'in_progress', 'completed', 'cancelled')
        plan_funnel = []
        for st in plan_states:
            plan_funnel.append({
                'state': st,
                'label': st.replace('_', ' ').title(),
                'count': Plan.search_count([('state', '=', st), ('company_id', '=', company.id)]),
            })

        # ─── 12-month sparkline series ──────────────────────────
        def month_buckets():
            buckets = []
            for i in range(11, -1, -1):
                start = (month_start - relativedelta(months=i))
                end = (start + relativedelta(months=1, days=-1))
                buckets.append((start, end))
            return buckets

        # Three grouped queries for the twelve months, not three searches
        # per month.
        #
        # This loop ran Plan.search + .mapped(), Commission.search +
        # .mapped() and a Partner.search_count on every one of twelve
        # iterations — 25 repeated queries costing 3.07s, and the two
        # heaviest queries in the whole endpoint (1.49s and 1.42s) were the
        # ORM prefetching commission_amount and company_id for every
        # commission row a month's search had matched. Profiled with the SQL
        # collector rather than guessed at, per the performance guide's own
        # first rule.
        buckets = month_buckets()
        first_start = fields.Datetime.to_datetime(buckets[0][0])
        last_end = fields.Datetime.to_datetime(buckets[-1][1] + relativedelta(days=1))

        def by_month(table, amount_expr, extra_where='', params=()):
            self.env.cr.execute("""
                SELECT to_char(date_trunc('month', t.create_date), 'YYYY-MM') AS bucket,
                       count(*)                     AS rows_count,
                       coalesce(sum(%s), 0)         AS amount
                  FROM %s t
                 WHERE t.create_date >= %%s AND t.create_date < %%s %s
                 GROUP BY 1
            """ % (amount_expr, table, extra_where),
                (first_start, last_end) + tuple(params))
            return {r['bucket']: r for r in self.env.cr.dictfetchall()}

        plans_by_month = by_month('installment_plan', 't.total_amount',
                                  'AND t.company_id = %s', (company.id,))
        comm_by_month = by_month('commission_record', 't.commission_amount',
                                 'AND t.company_id = %s', (company.id,))
        cust_by_month = by_month('res_partner', '0',
                                 'AND t.customer_rank > 0')

        sales_series = []
        commission_series = []
        plans_series = []
        new_customer_series = []
        for start, _end in buckets:
            key = start.strftime('%Y-%m')
            plan_row = plans_by_month.get(key) or {}
            comm_row = comm_by_month.get(key) or {}
            cust_row = cust_by_month.get(key) or {}
            sales_series.append(float(plan_row.get('amount') or 0))
            plans_series.append(int(plan_row.get('rows_count') or 0))
            commission_series.append(float(comm_row.get('amount') or 0))
            new_customer_series.append(int(cust_row.get('rows_count') or 0))

        sparkline_labels = [b[0].strftime('%b %Y') for b in month_buckets()]

        # ─── Project pinboard (top 5 by capital raised) ────────
        # `capital_raised` is a non-stored computed field — sort in Python
        all_projects = Project.search([
            ('is_real_estate', '=', True),
            ('company_id', 'in', (False, company.id)),
        ])
        projects = all_projects.sorted(lambda p: p.capital_raised, reverse=True)[:5]
        pinboard = []
        for p in projects:
            pinboard.append({
                'id': p.id,
                'name': p.name,
                'project_code': p.project_code or '',
                'units_total': p.total_units,
                'units_sold': p.units_sold,
                'units_pct': (p.units_sold / p.total_units * 100) if p.total_units else 0,
                'capital_raised': p.capital_raised,
                'capital_target': p.capital_target,
                'capital_pct': (p.capital_raised / p.capital_target * 100) if p.capital_target else 0,
            })

        # ─── Salesman KPIs (count of pending promotions, active sellers) ──
        Promotion = self.env['promotion.log']
        promotions_pending = Promotion.search_count([('state', '=', 'pending_approval')])
        active_salesmen = self.env['hr.employee'].search_count([
            ('active', '=', True),
            ('id', 'in', Plan.search([
                ('company_id', '=', company.id),
                ('state', 'in', ('confirmed', 'in_progress', 'completed')),
            ]).mapped('employee_id').ids or [-1]),
        ])

        return {
            # Customer
            'total_customers': len(customers),
            'customers_with_plans': len(customers_with_plans),
            'new_customers_month': new_customers_month,
            'active_customers': active_customers,
            'defaulter_count': defaulter_count,
            'avg_customer_score': round(avg_score, 1),
            'classification_breakdown': classification_breakdown,
            # Salesman
            'promotions_pending': promotions_pending,
            'active_salesmen': active_salesmen,
            # Funnel + sparklines
            'plan_funnel': plan_funnel,
            'sparkline_labels': sparkline_labels,
            'sales_series': sales_series,
            'commission_series': commission_series,
            'plans_series': plans_series,
            'new_customer_series': new_customer_series,
            # Project pinboard
            'project_pinboard': pinboard,
        }

    @api.model
    # ── the four endpoints the dashboard calls and nobody had written ──
    #
    # controllers/main.py routes /commission/dashboard/{generation_stats,
    # records_stats,withdrawal_stats,customer_analytics} straight at these
    # names, and they did not exist. Each raised AttributeError, and because
    # the client awaited all eleven endpoints in a single Promise.all, ONE
    # rejection discarded the other ten results too: every card on the
    # dashboard rendered 0 and the only trace was a console line. The
    # dashboard had never displayed anything.
    #
    # All four group in SQL via _read_group. Looping 570,550 commission
    # records in Python to build a dashboard would be its own outage.

    @api.model
    def get_accounting_stats(self, date_from=None, date_to=None):
        """The ledger. There was no accounting section on this dashboard at all.

        For this database that is the substance: the A2Z migration's whole
        output is a general ledger of 48,626 posted entries carrying
        17,186,211,031 on each side, and none of it was visible here.

        Read straight from posted `account.move.line` in one SQL pass —
        account_move_line is 206,304 rows and browsing it through the ORM to
        add up a balance would be slow enough to notice.

        `code_store` rather than a `code` field: Odoo 19 keeps the account
        code in a per-company jsonb column, and there is no `code` column to
        read.
        """
        company = self.env.company
        params = [company.id]
        date_clause = ''
        if date_from:
            date_clause += ' AND m.date >= %s'
            params.append(date_from)
        if date_to:
            date_clause += ' AND m.date <= %s'
            params.append(date_to)

        self.env.cr.execute("""
            SELECT a.account_type,
                   round(sum(l.debit)::numeric, 2)  AS debit,
                   round(sum(l.credit)::numeric, 2) AS credit,
                   count(DISTINCT m.id)             AS entries
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
              JOIN account_account a ON a.id = l.account_id
             WHERE m.state = 'posted' AND m.company_id = %s
        """ + date_clause + """
             GROUP BY a.account_type
        """, params)
        by_type = {r[0]: {'debit': float(r[1] or 0), 'credit': float(r[2] or 0),
                          'entries': r[3]} for r in self.env.cr.fetchall()}

        def net(*types):
            total = 0.0
            for t in types:
                row = by_type.get(t)
                if row:
                    total += row['debit'] - row['credit']
            return total

        debit = sum(r['debit'] for r in by_type.values())
        credit = sum(r['credit'] for r in by_type.values())

        self.env.cr.execute("""
            SELECT count(*) FROM account_move
             WHERE state = 'posted' AND company_id = %s""" + date_clause.replace('m.', ''),
            params)
        posted_entries = self.env.cr.fetchone()[0]

        self.env.cr.execute("""
            SELECT count(*) FROM account_move
             WHERE state = 'draft' AND company_id = %s""", [company.id])
        draft_entries = self.env.cr.fetchone()[0]

        return {
            'receivable': net('asset_receivable'),
            'payable': -net('liability_payable'),
            'cash_and_bank': net('asset_cash'),
            'revenue': -net('income', 'income_other'),
            'expense': net('expense', 'expense_depreciation', 'expense_direct_cost'),
            'total_debit': debit,
            'total_credit': credit,
            # If this is not zero the books do not balance, and that is the
            # single most important number on an accounting dashboard.
            'balance_difference': round(debit - credit, 2),
            'posted_entries': posted_entries,
            'draft_entries': draft_entries,
            'currency': company.currency_id.name,
        }

    def _date_domain(self, date_from, date_to):
        """The same create_date window get_dashboard_statistics uses, so the
        cards on one page cannot be filtered by two different rules."""
        domain = []
        if date_from:
            domain.append(('create_date', '>=', date_from))
        if date_to:
            domain.append(('create_date', '<=', date_to))
        return domain

    def _commission_state_labels(self):
        return dict(self.env['commission.record']._fields['state'].selection)

    def _grouped_stats(self, model, domain, group_field, labels=None):
        """{total_count, total_amount, by_<group>, by_employee} in two reads."""
        Model = self.env[model]
        amount_field = ('withdrawal_amount' if model == 'commission.withdrawal'
                        else 'commission_amount')
        grouped = {}
        total_count = 0
        total_amount = 0.0
        for key, count, amount in Model._read_group(
                domain, groupby=[group_field],
                aggregates=['__count', '%s:sum' % amount_field]):
            raw = key[0] if isinstance(key, tuple) else key
            raw = raw if raw else 'unknown'
            grouped[raw] = {
                'name': (labels or {}).get(raw, str(raw).replace('_', ' ').title()),
                'count': count,
                'amount': amount or 0.0,
            }
            total_count += count
            total_amount += amount or 0.0

        by_employee = []
        for employee, count, amount in Model._read_group(
                domain, groupby=['employee_id'],
                aggregates=['__count', '%s:sum' % amount_field],
                order='%s:sum desc' % amount_field, limit=10):
            if not employee:
                continue
            by_employee.append({
                'employee_id': employee.id,
                'employee_name': employee.name,
                'count': count,
                'amount': amount or 0.0,
            })
        return {
            'total_count': total_count,
            'total_amount': total_amount,
            group_field: grouped,
            'by_employee': by_employee,
        }

    @api.model
    def get_generation_stats(self, date_from=None, date_to=None):
        """Commission generated, split by whether it has reached an invoice.

        `commission.record` has no payment-state field of its own — the
        closest real fact is whether an invoice was ever raised for it — so
        that is what this reports, rather than inventing a status.
        """
        domain = [('company_id', '=', self.env.company.id)] + self._date_domain(date_from, date_to)
        stats = self._grouped_stats(
            'commission.record', domain, 'invoice_id',
            labels=None)
        # invoice_id groups by record, which is not a status. Collapse it to
        # the question actually being asked: invoiced or not.
        invoiced = {'count': 0, 'amount': 0.0}
        not_invoiced = {'count': 0, 'amount': 0.0}
        for key, row in stats.pop('invoice_id').items():
            bucket = not_invoiced if key == 'unknown' else invoiced
            bucket['count'] += row['count']
            bucket['amount'] += row['amount']
        stats['by_payment_state'] = {
            'invoiced': dict(name=_('Invoiced'), **invoiced),
            'not_invoiced': dict(name=_('Not Invoiced'), **not_invoiced),
        }
        return stats

    @api.model
    def get_records_stats(self, date_from=None, date_to=None):
        """Commission records by their own state."""
        domain = [('company_id', '=', self.env.company.id)] + self._date_domain(date_from, date_to)
        stats = self._grouped_stats('commission.record', domain, 'state',
                                    labels=self._commission_state_labels())
        stats['by_state'] = stats.pop('state')
        return stats

    @api.model
    def get_withdrawal_stats(self, date_from=None, date_to=None):
        """Withdrawal requests by state."""
        domain = [('company_id', '=', self.env.company.id)] + self._date_domain(date_from, date_to)
        labels = dict(self.env['commission.withdrawal']._fields['state'].selection)
        stats = self._grouped_stats('commission.withdrawal', domain, 'state', labels=labels)
        stats['by_state'] = stats.pop('state')
        return stats

    @api.model
    def get_customer_analytics(self, date_from=None, date_to=None):
        """Customer standing, derived from the schedule rather than a field.

        There is no classification field on res.partner, so standing is read
        from what customers have actually done:
          non-payer     has a plan and has never paid anything
          bad standing  has at least one installment past its due date
          good standing everything either paid or not yet due
        """
        Schedule = self.env['installment.schedule']
        today = fields.Date.context_today(self)
        base = [('company_id', '=', self.env.company.id)]

        paid_by_partner = {}
        for partner, amount in Schedule._read_group(
                base, groupby=['partner_id'], aggregates=['paid_amount:sum']):
            if partner:
                paid_by_partner[partner.id] = amount or 0.0

        late = set()
        for partner in Schedule._read_group(
                base + [('state', '!=', 'paid'), ('due_date', '<', today)],
                groupby=['partner_id'], aggregates=[]):
            if partner[0]:
                late.add(partner[0].id)

        non_payers = [pid for pid, paid in paid_by_partner.items() if not paid]
        bad = [pid for pid in paid_by_partner if pid in late and pid not in non_payers]
        good = [pid for pid in paid_by_partner
                if pid not in late and pid not in non_payers]

        defaulters = self.env['res.partner'].browse(bad[:10])
        return {
            'total_customers': len(paid_by_partner),
            'good_standing': len(good),
            'bad_standing': len(bad),
            'non_payers': len(non_payers),
            'classification_data': {
                _('Good standing'): len(good),
                _('Past due'): len(bad),
                _('Never paid'): len(non_payers),
            },
            'top_defaulters': [{
                'id': p.id,
                'name': p.name,
                'phone': p.phone or '—',
                'classification': _('Past due'),
            } for p in defaulters],
        }

    def get_investment_analytics(self, date_from=None, date_to=None):
        """Detailed investment analytics block: tier breakdown, top investors,
        royalty forecast (next 12 months), state distribution.

        Returned as a single dict for the dashboard's `state.investmentAnalytics`.
        """
        Investment = self.env['investment.record']
        Tier = self.env['investment.tier']
        Line = self.env['investment.royalty.line']
        company = self.env.company

        domain = [('company_id', '=', company.id)]
        active_states = ('confirmed', 'active', 'matured')

        records = Investment.search(domain)
        active = records.filtered(lambda r: r.state in active_states)

        # ─── Tier breakdown (count + amount per tier) ───────────
        tier_breakdown = []
        for tier in Tier.search([], order='sequence'):
            tier_records = active.filtered(lambda r: r.tier_id.id == tier.id)
            if not tier_records:
                continue
            tier_breakdown.append({
                'tier_id': tier.id,
                'name': tier.name,
                'code': tier.code or '',
                'count': len(tier_records),
                'amount': sum(tier_records.mapped('amount')),
                'royalty_paid': sum(tier_records.mapped('total_royalty_paid')),
                'royalty_pending': sum(tier_records.mapped('total_royalty_pending')),
            })

        # ─── State distribution (for donut) ─────────────────────
        state_palette = {
            'draft':      ('Draft',      '#94a3b8'),
            'confirmed':  ('Confirmed',  '#0ea5e9'),
            'active':     ('Active',     '#16a34a'),
            'matured':    ('Matured',    '#7c3aed'),
            'terminated': ('Terminated', '#ef4444'),
        }
        state_breakdown = []
        for st_key, (label, colour) in state_palette.items():
            count = len(records.filtered(lambda r: r.state == st_key))
            if count:
                state_breakdown.append({'state': st_key, 'label': label, 'count': count, 'color': colour})

        # ─── Top 5 investors ────────────────────────────────────
        agg = {}
        for inv in active:
            partner = inv.partner_id
            if not partner:
                continue
            entry = agg.setdefault(partner.id, {
                'partner_id': partner.id,
                'name': partner.name,
                'amount': 0.0,
                'count': 0,
                'royalty_paid': 0.0,
            })
            entry['amount'] += inv.amount or 0.0
            entry['count'] += 1
            entry['royalty_paid'] += inv.total_royalty_paid or 0.0
        top_investors = sorted(agg.values(), key=lambda r: -r['amount'])[:5]

        # ─── 12-month royalty forecast (pending + due lines) ────
        today = fields.Date.today()
        month_start = today.replace(day=1)
        forecast_labels = []
        forecast_values = []
        for i in range(0, 12):
            start = month_start + relativedelta(months=i)
            end = start + relativedelta(months=1, days=-1)
            lines = Line.search([
                ('record_id.company_id', '=', company.id),
                ('state', 'in', ('pending', 'due')),
                ('period_end', '>=', start),
                ('period_end', '<=', end),
            ])
            forecast_labels.append(start.strftime('%b %Y'))
            forecast_values.append(sum(lines.mapped('expected_amount')))

        # ─── Headline aggregates ────────────────────────────────
        total_capital = sum(active.mapped('amount'))
        avg_ticket = (total_capital / len(active)) if active else 0
        total_paid = sum(active.mapped('total_royalty_paid'))
        total_pending = sum(active.mapped('total_royalty_pending'))

        return {
            'total_active': len(active),
            'total_capital': total_capital,
            'avg_ticket': avg_ticket,
            'total_royalty_paid': total_paid,
            'total_royalty_pending': total_pending,
            'tier_breakdown': tier_breakdown,
            'state_breakdown': state_breakdown,
            'top_investors': top_investors,
            'forecast_labels': forecast_labels,
            'forecast_values': forecast_values,
        }

    @api.model
    def get_top_products(self, limit=10):
        """Get top products by quantity and revenue"""
        InstallmentPlan = self.env['installment.plan']

        # Get all confirmed plans
        plans = InstallmentPlan.search([
            ('state', 'in', ['confirmed', 'in_progress', 'completed'])
        ])

        product_data = {}
        for plan in plans:
            # Access product lines
            product_lines = plan.product_line_ids

            for line in product_lines:
                product_id = line.product_id.id
                if product_id not in product_data:
                    product_data[product_id] = {
                        'product_id': product_id,
                        'product_name': line.product_id.name,
                        'product_code': line.product_id.default_code or 'N/A',
                        'quantity_sold': 0,
                        'total_revenue': 0,
                        'plans_count': 0,
                    }

                product_data[product_id]['quantity_sold'] += line.quantity
                product_data[product_id]['total_revenue'] += line.price_subtotal
                product_data[product_id]['plans_count'] += 1

        # Sort by revenue
        top_products = sorted(product_data.values(), key=lambda x: x['total_revenue'], reverse=True)

        return top_products[:limit]

    @api.model
    def get_top_customers(self, limit=5):
        """Top customers by contract value.

        Was a loop over all 2,812 plans that read `plan.installment_schedule_ids`
        on each pass — 392,246 schedule rows fetched plan by plan and filtered
        twice in Python every time — all to return five rows. 24 seconds of a
        25-second dashboard load.

        One query, ordered and limited in the database, so the work is
        proportional to what is actually shown.
        """
        self.env.cr.execute("""
            SELECT p.partner_id                                  AS customer_id,
                   pa.name                                       AS customer_name,
                   coalesce(pa.phone, 'N/A')                     AS customer_phone,
                   coalesce(sum(p.total_amount), 0)              AS total_purchase,
                   count(*)                                      AS plans_count,
                   coalesce((SELECT sum(s.paid_amount)
                               FROM installment_schedule s
                              WHERE s.plan_id = ANY(array_agg(p.id))), 0)
                                                                 AS total_paid,
                   coalesce((SELECT sum(s.amount - coalesce(s.paid_amount, 0))
                               FROM installment_schedule s
                              WHERE s.plan_id = ANY(array_agg(p.id))
                                AND s.state <> 'paid'), 0)       AS total_due
              FROM installment_plan p
              JOIN res_partner pa ON pa.id = p.partner_id
             WHERE p.state IN ('confirmed', 'in_progress', 'completed')
               AND p.company_id = %s
             GROUP BY p.partner_id, pa.name, pa.phone
             ORDER BY total_purchase DESC
             LIMIT %s
        """, [self.env.company.id, limit])
        return [{
            'customer_id': r['customer_id'],
            'customer_name': r['customer_name'],
            'customer_phone': r['customer_phone'],
            'total_purchase': float(r['total_purchase'] or 0),
            'plans_count': r['plans_count'],
            'total_paid': float(r['total_paid'] or 0),
            'total_due': float(r['total_due'] or 0),
        } for r in self.env.cr.dictfetchall()]

    @api.model
    def get_employee_targets(self, limit=10):
        """Get employee target fulfillment status"""
        employees = self.env['hr.employee'].search([
            ('job_id.enable_commission', '=', True)
        ], limit=limit)

        target_data = []

        for employee in employees:
            # Get employee's sales this month
            today = fields.Date.today()
            month_start = today.replace(day=1)

            plans = self.env['installment.plan'].search([
                ('employee_id', '=', employee.id),
                ('state', 'in', ['confirmed', 'in_progress', 'completed']),
                ('create_date', '>=', month_start.strftime('%Y-%m-%d'))
            ])

            total_sales = sum(plans.mapped('total_amount'))
            commission_earned = sum(self.env['commission.record'].search([
                ('employee_id', '=', employee.id),
                ('state', 'in', ['approved', 'paid']),
                ('create_date', '>=', month_start.strftime('%Y-%m-%d'))
            ]).mapped('commission_amount'))

            # Assume monthly target (you can add a field to hr.employee for this)
            monthly_target = employee.job_id.monthly_target if hasattr(employee.job_id, 'monthly_target') else 1000000
            target_percentage = (total_sales / monthly_target * 100) if monthly_target else 0

            target_data.append({
                'employee_id': employee.id,
                'employee_name': employee.name,
                'job_title': employee.job_id.name if employee.job_id else 'N/A',
                'total_sales': total_sales,
                'commission_earned': commission_earned,
                'monthly_target': monthly_target,
                'target_percentage': min(target_percentage, 100),  # Cap at 100%
                'plans_count': len(plans),
            })

        # Sort by target percentage
        target_data.sort(key=lambda x: x['target_percentage'], reverse=True)

        return target_data

    @api.model
    def get_employee_hierarchy_data(self, department_id=None):
        """
        Get hierarchical employee data for organization chart.
        Optionally filter by department_id.
        """
        domain = []
        if department_id:
            domain.append(('department_id', '=', department_id))

        employees = self.env['hr.employee'].search(domain)

        hierarchy_data = []
        processed_ids = set()

        # Find root employees (no manager, or manager outside the filtered set)
        emp_ids = set(employees.ids)
        root_employees = employees.filtered(
            lambda e: not e.parent_id or e.parent_id.id not in emp_ids
        )

        for root in root_employees:
            node = self._build_employee_node(root, processed_ids)
            if node:
                hierarchy_data.append(node)

        return hierarchy_data

    @api.model
    def search_employees(self, query, limit=10):
        """Autocomplete search for employees — returns id, name, job, designation, department."""
        if not query or len(query) < 2:
            return []

        employees = self.env['hr.employee'].search([
            '|', '|',
            ('name', 'ilike', query),
            ('job_id.name', 'ilike', query),
            ('department_id.name', 'ilike', query),
        ], limit=limit, order='name')

        results = []
        for emp in employees:
            designation = emp.hierarchy_level_id
            results.append({
                'id': emp.id,
                'name': emp.name,
                'job_title': emp.job_id.name if emp.job_id else '',
                'designation': designation.name if designation else '',
                'department': emp.department_id.name if emp.department_id else '',
            })
        return results

    @api.model
    def get_focused_hierarchy(self, employee_id):
        """
        Get focused hierarchy for a specific employee:
        - Upline chain (employee → manager → manager's manager → ... → root)
        - Full subtree of subordinates below this employee

        Returns: { upline: [...], node: {employee + children tree} }
        """
        Employee = self.env['hr.employee']
        emp = Employee.browse(employee_id)
        if not emp.exists():
            return {'upline': [], 'node': None}

        # Build upline chain (bottom-up)
        upline = []
        current = emp.parent_id
        seen = {emp.id}
        while current and current.id not in seen:
            seen.add(current.id)
            designation = current.hierarchy_level_id
            upline.append({
                'id': current.id,
                'name': current.name,
                'job_title': current.job_id.name if current.job_id else '',
                'designation': designation.name if designation else '',
                'department': current.department_id.name if current.department_id else '',
            })
            current = current.parent_id
        upline.reverse()  # top-down: root first

        # Build the full subtree for this employee
        processed_ids = set()
        node = self._build_employee_node(emp, processed_ids)

        return {
            'upline': upline,
            'node': node,
        }

    @api.model
    def get_departments(self):
        """Return list of departments for the filter dropdown."""
        departments = self.env['hr.department'].search([], order='name')
        return [{'id': d.id, 'name': d.name} for d in departments]

    def _build_employee_node(self, employee, processed_ids):
        """Build a node for an employee with their data and children"""
        if employee.id in processed_ids:
            return None

        processed_ids.add(employee.id)

        # Get commission statistics
        commission_data = self._get_employee_commission_stats(employee.id)
        sales_data = self._get_employee_sales_stats(employee.id)

        # Designation info (from hierarchy_level_id linked via job position)
        designation = employee.hierarchy_level_id
        designation_name = designation.name if designation else ''

        # Commission rates from dynamic commission lines
        commission_rates = []
        if designation:
            Rule = self.env['designation.commission.rule'].sudo()
            rule = Rule.find_rule(designation, False)  # Global rule
            if rule and rule.commission_line_ids:
                for line in rule.commission_line_ids.sorted('sequence'):
                    commission_rates.append({
                        'payment_type': line.payment_type_id.name or '',
                        'payment_code': line.payment_type_id.code or '',
                        'rate_type': line.rate_type,
                        'rate': line.rate if line.rate_type == 'percent' else 0.0,
                        'flat_amount': line.flat_amount if line.rate_type == 'flat' else 0.0,
                    })

        node = {
            'id': employee.id,
            'name': employee.name,
            'job_title': employee.job_id.name if employee.job_id else 'No Position',
            'department': employee.department_id.name if employee.department_id else '',
            'designation': designation_name,
            'hierarchy_level': employee.job_id.hierarchy_level if employee.job_id else 0,
            'direct_rate': 0,
            'hierarchy_rate': 0,
            'commission_balance': commission_data['balance'],
            'total_earned': commission_data['total_earned'],
            'total_withdrawn': commission_data['total_withdrawn'],
            'products_sold': sales_data['products_count'],
            'sales_amount': sales_data['total_amount'],
            'commission_rates': commission_rates,
            'children': []
        }

        # Get subordinates
        subordinates = self.env['hr.employee'].search([
            ('parent_id', '=', employee.id),
        ])

        for sub in subordinates:
            child_node = self._build_employee_node(sub, processed_ids)
            if child_node:
                node['children'].append(child_node)

        return node

    def _get_employee_commission_stats(self, employee_id):
        """Get commission statistics for an employee"""
        CommissionRecord = self.env['commission.record']
        CommissionWithdrawal = self.env['commission.withdrawal']

        # Total earned (approved + paid)
        total_earned = sum(CommissionRecord.search([
            ('employee_id', '=', employee_id),
            ('state', 'in', ['approved', 'paid'])
        ]).mapped('commission_amount'))

        # Total withdrawn
        total_withdrawn = sum(CommissionWithdrawal.search([
            ('employee_id', '=', employee_id),
            ('state', '=', 'paid')
        ]).mapped('withdrawal_amount'))

        # Balance
        balance = total_earned - total_withdrawn

        return {
            'total_earned': total_earned,
            'total_withdrawn': total_withdrawn,
            'balance': balance
        }

    def _get_employee_sales_stats(self, employee_id):
        """Get sales statistics for an employee"""
        plans = self.env['installment.plan'].search([
            ('employee_id', '=', employee_id),
            ('state', 'in', ['confirmed', 'in_progress', 'completed'])
        ])

        products_count = sum(len(plan.product_line_ids) for plan in plans)
        total_amount = sum(plans.mapped('total_amount'))

        return {
            'products_count': products_count,
            'total_amount': total_amount
        }

    @api.model
    def get_commission_analytics(self, period='month', employee_id=None):
        """
        Get commission analytics by period
        period: 'month', 'quarter', 'year'
        employee_id: filter by specific employee (None = all)
        """
        today = fields.Date.today()

        if period == 'month':
            periods = self._get_last_12_months()
        elif period == 'quarter':
            periods = self._get_last_4_quarters()
        else:  # year
            periods = self._get_last_5_years()

        analytics = []

        # One query for all twelve periods, not twelve searches.
        #
        # This looped the periods and ran `commission.record.search(domain)`
        # on each pass, loading large slices of 408,738 approved-or-paid
        # records into the ORM and filtering them in Python — 21 seconds. The
        # periods are contiguous, so a single grouped query covers them all.
        if not periods:
            return analytics
        params = [periods[0]['start'], periods[-1]['end'], self.env.company.id]
        employee_clause = ''
        if employee_id:
            employee_clause = ' AND c.employee_id = %s'
            params.append(employee_id)

        self.env.cr.execute("""
            SELECT date_trunc('month', c.create_date)::date       AS bucket,
                   coalesce(sum(c.commission_amount), 0)          AS total,
                   coalesce(sum(c.commission_amount) FILTER (
                       WHERE c.commission_type = 'direct'), 0)    AS direct,
                   coalesce(sum(c.commission_amount) FILTER (
                       WHERE c.commission_type = 'hierarchy'), 0) AS hierarchy,
                   count(DISTINCT c.installment_plan_id)          AS sales_count,
                   count(DISTINCT c.employee_id)                  AS employee_count
              FROM commission_record c
             WHERE c.state IN ('approved', 'paid')
               AND c.create_date >= %s AND c.create_date <= %s
               AND c.company_id = %s
        """ + employee_clause + """
             GROUP BY 1
        """, params)
        # Key on the 'YYYY-MM' text, not on a date object. `_get_last_12_months`
        # returns `start` as a STRING ('%Y-%m-%d'), so calling .replace(day=1)
        # on it raised "str.replace() takes no keyword arguments" — a date
        # method invoked on a string. Comparing the month prefix works whether
        # the caller hands us a string or a date.
        by_month = {}
        for row in self.env.cr.dictfetchall():
            bucket = row['bucket']
            by_month[bucket.strftime('%Y-%m')] = row

        for period_data in periods:
            start = period_data['start']
            key = start[:7] if isinstance(start, str) else start.strftime('%Y-%m')
            row = by_month.get(key) or {}
            analytics.append({
                'period': period_data['label'],
                'start_date': period_data['start'],
                'end_date': period_data['end'],
                'total_commission': float(row.get('total') or 0),
                'direct_commission': float(row.get('direct') or 0),
                'hierarchy_commission': float(row.get('hierarchy') or 0),
                'sales_count': int(row.get('sales_count') or 0),
                'employee_count': int(row.get('employee_count') or 0),
            })

        return analytics

    def _get_last_12_months(self):
        """Get last 12 months date ranges"""
        today = fields.Date.today()
        periods = []

        for i in range(11, -1, -1):
            date = today - relativedelta(months=i)
            start = date.replace(day=1)
            end = (start + relativedelta(months=1)) - timedelta(days=1)

            periods.append({
                'label': date.strftime('%b %Y'),
                'start': start.strftime('%Y-%m-%d'),
                'end': end.strftime('%Y-%m-%d')
            })

        return periods

    def _get_last_4_quarters(self):
        """Get last 4 quarters date ranges"""
        today = fields.Date.today()
        periods = []

        for i in range(3, -1, -1):
            date = today - relativedelta(months=i*3)
            # Get quarter start
            quarter = (date.month - 1) // 3
            start = date.replace(month=quarter*3+1, day=1)
            end = (start + relativedelta(months=3)) - timedelta(days=1)

            periods.append({
                'label': f'Q{quarter+1} {start.year}',
                'start': start.strftime('%Y-%m-%d'),
                'end': end.strftime('%Y-%m-%d')
            })

        return periods

    def _get_last_5_years(self):
        """Get last 5 years date ranges"""
        today = fields.Date.today()
        periods = []

        for i in range(4, -1, -1):
            year = today.year - i
            start = f'{year}-01-01'
            end = f'{year}-12-31'

            periods.append({
                'label': str(year),
                'start': start,
                'end': end
            })

        return periods

    @api.model
    def get_top_performers(self, period='month', limit=10):
        """Get top performing employees by sales (products sold, quantity, sales price)"""
        today = fields.Date.today()

        if period == 'month':
            start_date = today.replace(day=1)
        elif period == 'quarter':
            quarter = (today.month - 1) // 3
            start_date = today.replace(month=quarter*3+1, day=1)
        else:  # year
            start_date = today.replace(month=1, day=1)

        # Get all employees with sales
        plans = self.env['installment.plan'].search([
            ('state', 'in', ['confirmed', 'in_progress', 'completed']),
            ('create_date', '>=', start_date.strftime('%Y-%m-%d')),
            ('employee_id', '!=', False)
        ])

        # Group by employee
        employee_data = {}
        for plan in plans:
            emp_id = plan.employee_id.id
            if emp_id not in employee_data:
                employee_data[emp_id] = {
                    'employee_id': emp_id,
                    'employee_name': plan.employee_id.name,
                    'job_title': plan.employee_id.job_id.name if plan.employee_id.job_id else 'N/A',
                    'total_sales_amount': 0,
                    'total_commission': 0,
                    'products_qty': 0,
                    'sales_count': 0,
                }

            # Sales amount
            employee_data[emp_id]['total_sales_amount'] += plan.total_amount
            employee_data[emp_id]['sales_count'] += 1

            # Products quantity
            for line in plan.product_line_ids:
                employee_data[emp_id]['products_qty'] += line.quantity

            # Commission
            commissions = self.env['commission.record'].search([
                ('employee_id', '=', emp_id),
                ('installment_plan_id', '=', plan.id),
                ('state', 'in', ['approved', 'paid'])
            ])
            employee_data[emp_id]['total_commission'] += sum(commissions.mapped('commission_amount'))

        # Convert to list and sort by sales amount
        top_performers = list(employee_data.values())
        top_performers.sort(key=lambda x: x['total_sales_amount'], reverse=True)

        return top_performers[:limit]

    @api.model
    def get_products_sold_by_employee(self, employee_id, period='month'):
        """Get products sold by an employee in a period"""
        today = fields.Date.today()

        if period == 'month':
            start_date = today.replace(day=1)
        elif period == 'quarter':
            quarter = (today.month - 1) // 3
            start_date = today.replace(month=quarter*3+1, day=1)
        else:  # year
            start_date = today.replace(month=1, day=1)

        plans = self.env['installment.plan'].search([
            ('employee_id', '=', employee_id),
            ('state', 'in', ['confirmed', 'in_progress', 'completed']),
            ('create_date', '>=', start_date.strftime('%Y-%m-%d'))
        ])

        products_data = {}
        for plan in plans:
            for line in plan.product_line_ids:
                product_id = line.product_id.id
                if product_id not in products_data:
                    products_data[product_id] = {
                        'product_id': product_id,
                        'product_name': line.product_id.name,
                        'quantity': 0,
                        'total_amount': 0,
                        'plans_count': 0
                    }

                products_data[product_id]['quantity'] += line.quantity
                products_data[product_id]['total_amount'] += line.price_subtotal
                products_data[product_id]['plans_count'] += 1

        return list(products_data.values())

    @api.model
    def get_commission_generation_stats(self):
        """
        Get commission generation statistics
        Groups by invoice payment state
        Returns count and amount by employee and sales team
        """
        CommissionRecord = self.env['commission.record']

        # Get all commission records with invoices
        all_commissions = CommissionRecord.search([
            ('invoice_id', '!=', False)
        ])

        stats = {
            'total_count': len(all_commissions),
            'total_amount': sum(all_commissions.mapped('commission_amount')),
            'by_payment_state': {},
            'by_employee': [],
            'by_sales_team': []
        }

        # Group by invoice payment state
        payment_states = {
            'not_paid': {'name': 'Not Paid', 'count': 0, 'amount': 0.0},
            'in_payment': {'name': 'In Payment', 'count': 0, 'amount': 0.0},
            'paid': {'name': 'Paid', 'count': 0, 'amount': 0.0},
            'partial': {'name': 'Partially Paid', 'count': 0, 'amount': 0.0},
            'reversed': {'name': 'Reversed', 'count': 0, 'amount': 0.0},
        }

        for comm in all_commissions:
            state = comm.invoice_id.payment_state if comm.invoice_id else 'not_paid'
            if state in payment_states:
                payment_states[state]['count'] += 1
                payment_states[state]['amount'] += comm.commission_amount

        stats['by_payment_state'] = payment_states

        # Group by employee
        employee_data = {}
        for comm in all_commissions:
            emp_id = comm.employee_id.id if comm.employee_id else False
            if emp_id:
                if emp_id not in employee_data:
                    employee_data[emp_id] = {
                        'employee_id': emp_id,
                        'employee_name': comm.employee_id.name,
                        'count': 0,
                        'amount': 0.0
                    }
                employee_data[emp_id]['count'] += 1
                employee_data[emp_id]['amount'] += comm.commission_amount

        stats['by_employee'] = sorted(employee_data.values(), key=lambda x: x['amount'], reverse=True)

        # Group by sales team (parent_id as team lead)
        team_data = {}
        for comm in all_commissions:
            if comm.employee_id and comm.employee_id.parent_id:
                team_id = comm.employee_id.parent_id.id
                if team_id not in team_data:
                    team_data[team_id] = {
                        'team_lead_id': team_id,
                        'team_lead_name': comm.employee_id.parent_id.name,
                        'count': 0,
                        'amount': 0.0
                    }
                team_data[team_id]['count'] += 1
                team_data[team_id]['amount'] += comm.commission_amount

        stats['by_sales_team'] = sorted(team_data.values(), key=lambda x: x['amount'], reverse=True)

        return stats

    @api.model
    def get_commission_records_stats(self):
        """
        Get commission records statistics
        Groups by state: pending, approved, paid
        Returns count and amount by employee and sales team
        """
        CommissionRecord = self.env['commission.record']

        all_commissions = CommissionRecord.search([])

        stats = {
            'total_count': len(all_commissions),
            'total_amount': sum(all_commissions.mapped('commission_amount')),
            'by_state': {},
            'by_employee': [],
            'by_sales_team': []
        }

        # Group by state
        states = {
            'pending': {'name': 'Pending', 'count': 0, 'amount': 0.0},
            'approved': {'name': 'Approved', 'count': 0, 'amount': 0.0},
            'paid': {'name': 'Paid', 'count': 0, 'amount': 0.0},
            'cancelled': {'name': 'Cancelled', 'count': 0, 'amount': 0.0}
        }

        for comm in all_commissions:
            state = comm.state
            if state in states:
                states[state]['count'] += 1
                states[state]['amount'] += comm.commission_amount

        stats['by_state'] = states

        # Group by employee
        employee_data = {}
        for comm in all_commissions:
            emp_id = comm.employee_id.id if comm.employee_id else False
            if emp_id:
                if emp_id not in employee_data:
                    employee_data[emp_id] = {
                        'employee_id': emp_id,
                        'employee_name': comm.employee_id.name,
                        'pending_count': 0,
                        'pending_amount': 0.0,
                        'approved_count': 0,
                        'approved_amount': 0.0,
                        'paid_count': 0,
                        'paid_amount': 0.0,
                        'total_count': 0,
                        'total_amount': 0.0
                    }

                employee_data[emp_id]['total_count'] += 1
                employee_data[emp_id]['total_amount'] += comm.commission_amount

                if comm.state == 'pending':
                    employee_data[emp_id]['pending_count'] += 1
                    employee_data[emp_id]['pending_amount'] += comm.commission_amount
                elif comm.state == 'approved':
                    employee_data[emp_id]['approved_count'] += 1
                    employee_data[emp_id]['approved_amount'] += comm.commission_amount
                elif comm.state == 'paid':
                    employee_data[emp_id]['paid_count'] += 1
                    employee_data[emp_id]['paid_amount'] += comm.commission_amount

        stats['by_employee'] = sorted(employee_data.values(), key=lambda x: x['total_amount'], reverse=True)

        # Group by sales team
        team_data = {}
        for comm in all_commissions:
            if comm.employee_id and comm.employee_id.parent_id:
                team_id = comm.employee_id.parent_id.id
                if team_id not in team_data:
                    team_data[team_id] = {
                        'team_lead_id': team_id,
                        'team_lead_name': comm.employee_id.parent_id.name,
                        'count': 0,
                        'amount': 0.0
                    }
                team_data[team_id]['count'] += 1
                team_data[team_id]['amount'] += comm.commission_amount

        stats['by_sales_team'] = sorted(team_data.values(), key=lambda x: x['amount'], reverse=True)

        return stats

    @api.model
    def get_commission_withdrawal_stats(self):
        """
        Get commission withdrawal statistics
        Groups by state: submitted, approved, paid, rejected
        Returns count and amount by employee
        """
        CommissionWithdrawal = self.env['commission.withdrawal']

        all_withdrawals = CommissionWithdrawal.search([])

        stats = {
            'total_count': len(all_withdrawals),
            'total_amount': sum(all_withdrawals.mapped('withdrawal_amount')),
            'by_state': {},
            'by_employee': []
        }

        # Group by state
        states = {
            'submitted': {'name': 'Submitted', 'count': 0, 'amount': 0.0},
            'approved': {'name': 'Approved', 'count': 0, 'amount': 0.0},
            'in_payment': {'name': 'In Payment', 'count': 0, 'amount': 0.0},
            'paid': {'name': 'Paid', 'count': 0, 'amount': 0.0},
            'rejected': {'name': 'Rejected', 'count': 0, 'amount': 0.0}
        }

        for withdrawal in all_withdrawals:
            state = withdrawal.state
            if state in states:
                states[state]['count'] += 1
                states[state]['amount'] += withdrawal.withdrawal_amount

        stats['by_state'] = states

        # Group by employee
        employee_data = {}
        for withdrawal in all_withdrawals:
            emp_id = withdrawal.employee_id.id if withdrawal.employee_id else False
            if emp_id:
                if emp_id not in employee_data:
                    employee_data[emp_id] = {
                        'employee_id': emp_id,
                        'employee_name': withdrawal.employee_id.name,
                        'submitted_count': 0,
                        'submitted_amount': 0.0,
                        'approved_count': 0,
                        'approved_amount': 0.0,
                        'paid_count': 0,
                        'paid_amount': 0.0,
                        'rejected_count': 0,
                        'rejected_amount': 0.0,
                        'total_count': 0,
                        'total_amount': 0.0
                    }

                employee_data[emp_id]['total_count'] += 1
                employee_data[emp_id]['total_amount'] += withdrawal.withdrawal_amount

                if withdrawal.state == 'submitted':
                    employee_data[emp_id]['submitted_count'] += 1
                    employee_data[emp_id]['submitted_amount'] += withdrawal.withdrawal_amount
                elif withdrawal.state == 'approved':
                    employee_data[emp_id]['approved_count'] += 1
                    employee_data[emp_id]['approved_amount'] += withdrawal.withdrawal_amount
                elif withdrawal.state == 'paid':
                    employee_data[emp_id]['paid_count'] += 1
                    employee_data[emp_id]['paid_amount'] += withdrawal.withdrawal_amount
                elif withdrawal.state == 'rejected':
                    employee_data[emp_id]['rejected_count'] += 1
                    employee_data[emp_id]['rejected_amount'] += withdrawal.withdrawal_amount

        stats['by_employee'] = sorted(employee_data.values(), key=lambda x: x['total_amount'], reverse=True)

        return stats

    @api.model
    def action_generate_commissions_bulk(self, force=False):
        """
        Generate commissions for all paid/in_payment invoices
        Skips duplicates unless force=True
        Returns statistics about generation
        """
        if not (self.env.user.has_group('installment_management.group_installment_manager')
                or self.env.user.has_group('installment_management.group_investment_manager')):
            raise UserError(_('Only an Installment or Investment Manager can generate commissions in bulk.'))

        AccountMove = self.env['account.move']

        # Find all invoices that need commission generation
        invoices = AccountMove.search([
            ('move_type', '=', 'out_invoice'),
            ('payment_state', 'in', ['in_payment', 'paid']),
            ('installment_plan_id', '!=', False),
            ('company_id', '=', self.env.company.id),
        ])
        invoices = invoices.filtered(lambda inv: inv._installment_is_operationally_paid())

        stats = {
            'total': len(invoices),
            'generated': 0,
            'skipped': 0,
            'errors': 0,
            'in_payment_count': 0,
            'paid_count': 0,
            'error_messages': []
        }

        for invoice in invoices:
            # Check if commissions already exist
            existing = self.env['commission.record'].search_count([
                ('invoice_id', '=', invoice.id)
            ])

            if existing > 0 and not force:
                stats['skipped'] += 1
                continue

            # Count by payment state
            if invoice.payment_state == 'in_payment':
                stats['in_payment_count'] += 1
            elif invoice.payment_state == 'paid':
                stats['paid_count'] += 1

            # Generate commissions
            try:
                invoice._generate_commissions_for_invoice()
                stats['generated'] += 1
            except Exception as e:
                stats['errors'] += 1
                stats['error_messages'].append({
                    'invoice': invoice.name,
                    'error': str(e)
                })

        return stats

    @api.model
    def action_approve_pending_commissions_bulk(self):
        """
        Approve all pending commission records
        Returns statistics about approvals
        """
        if not (self.env.user.has_group('installment_management.group_installment_manager')
                or self.env.user.has_group('installment_management.group_investment_manager')):
            raise UserError(_('Only an Installment or Investment Manager can approve commissions in bulk.'))

        CommissionRecord = self.env['commission.record']

        # Find all pending commissions
        pending_commissions = CommissionRecord.search([
            ('state', '=', 'pending'),
            ('company_id', '=', self.env.company.id),
        ])

        stats = {
            'total': len(pending_commissions),
            'approved': 0,
            'errors': 0,
            'error_messages': []
        }

        for commission in pending_commissions:
            try:
                commission.action_approve()
                stats['approved'] += 1
            except Exception as e:
                stats['errors'] += 1
                stats['error_messages'].append({
                    'commission': commission.name,
                    'employee': commission.employee_id.name if commission.employee_id else 'N/A',
                    'error': str(e)
                })

        return stats

    @api.model
    def action_approve_submitted_withdrawals_bulk(self):
        """
        Approve all submitted commission withdrawal requests
        Returns statistics about approvals
        """
        if not (self.env.user.has_group('installment_management.group_installment_manager')
                or self.env.user.has_group('installment_management.group_investment_manager')):
            raise UserError(_('Only an Installment or Investment Manager can approve withdrawals in bulk.'))

        CommissionWithdrawal = self.env['commission.withdrawal']

        # Find all submitted withdrawals
        submitted_withdrawals = CommissionWithdrawal.search([
            ('state', '=', 'submitted'),
            ('company_id', '=', self.env.company.id),
        ])

        stats = {
            'total': len(submitted_withdrawals),
            'approved': 0,
            'errors': 0,
            'error_messages': []
        }

        for withdrawal in submitted_withdrawals:
            try:
                withdrawal.action_approve()
                stats['approved'] += 1
            except Exception as e:
                stats['errors'] += 1
                stats['error_messages'].append({
                    'withdrawal': withdrawal.name,
                    'employee': withdrawal.employee_id.name if withdrawal.employee_id else 'N/A',
                    'error': str(e)
                })

        return stats

    @api.model
    def get_customer_analytics_data(self):
        """
        Get customer analytics data for dashboard.
        Returns classification distribution + top defaulters.
        """
        self.env.cr.execute("""
            SELECT
                rp.payment_classification,
                COUNT(*) as count
            FROM res_partner rp
            WHERE rp.payment_classification IS NOT NULL
              AND EXISTS (SELECT 1 FROM installment_plan ip WHERE ip.partner_id = rp.id)
            GROUP BY rp.payment_classification
            ORDER BY count DESC
        """)
        classification_data = {}
        total_customers = 0
        for row in self.env.cr.dictfetchall():
            classification_data[row['payment_classification']] = row['count']
            total_customers += row['count']

        # Top 5 defaulters
        defaulters = self.env['res.partner'].search([
            ('payment_classification', 'in', ['defaulter', 'partial_defaulter', 'non_payer']),
        ], order='total_overdue_count desc', limit=5)

        top_defaulters = []
        for d in defaulters:
            top_defaulters.append({
                'id': d.id,
                'name': d.name,
                'phone': d.phone or d.mobile or '-',
                'classification': d.payment_classification,
                'overdue_count': d.total_overdue_count,
                'total_amount': d.total_installment_amount,
                'paid_amount': d.total_paid_amount,
            })

        # Summary counts
        good_standing = sum(
            classification_data.get(k, 0)
            for k in ('fully_paid_on_time', 'paying_on_time', 'repeat_customer'))
        bad_standing = sum(
            classification_data.get(k, 0)
            for k in ('defaulter', 'partial_defaulter', 'non_payer'))

        return {
            'classification_data': classification_data,
            'total_customers': total_customers,
            'good_standing': good_standing,
            'bad_standing': bad_standing,
            'non_payers': classification_data.get('non_payer', 0),
            'top_defaulters': top_defaulters,
        }

    @api.model
    def action_sync_payment_status_bulk(self):
        """
        Sync payment status for:
        1. Installment schedules with invoices
        2. Payment structures (booking money, down payment) with invoices
        Returns statistics about synchronization
        """
        InstallmentSchedule = self.env['installment.schedule']
        PaymentStructure = self.env['installment.payment.structure']

        # 1. Find all schedules with invoices that might need syncing
        schedules_to_sync = InstallmentSchedule.search([
            ('invoice_id', '!=', False),
            ('state', 'in', ['pending', 'overdue', 'partial'])
        ])

        # 2. Find all payment structures with invoices that might need syncing
        structures_to_sync = PaymentStructure.search([
            ('invoice_id', '!=', False),
            ('is_paid', '=', False)
        ])

        stats = {
            'total_schedules': len(schedules_to_sync),
            'total_structures': len(structures_to_sync),
            'synced_schedules': 0,
            'synced_structures': 0,
            'errors': 0,
            'error_messages': []
        }

        # Sync installment schedules
        for schedule in schedules_to_sync:
            try:
                if schedule._sync_with_invoice_payment():
                    stats['synced_schedules'] += 1
            except Exception as e:
                stats['errors'] += 1
                stats['error_messages'].append({
                    'type': 'Schedule',
                    'record': f"{schedule.plan_id.name} - Installment #{schedule.installment_number}",
                    'error': str(e)
                })

        # Sync payment structures
        for structure in structures_to_sync:
            try:
                if structure._sync_with_invoice_payment():
                    stats['synced_structures'] += 1
            except Exception as e:
                stats['errors'] += 1
                stats['error_messages'].append({
                    'type': 'Payment Structure',
                    'record': f"{structure.plan_id.name} - {structure.payment_type_name}",
                    'error': str(e)
                })

        return stats
