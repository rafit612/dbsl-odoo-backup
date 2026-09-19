# -*- coding: utf-8 -*-
"""Employee Query page — one agent's whole commercial picture on one screen.

Backend for the ``a2z_employee_query_action`` client action. Everything the
page shows comes from one call, :meth:`get_employee_summary`, so the page and
its numbers can never disagree with each other half-way through a load.

Kept deliberately compatible with BOTH installment_management lines in use
(19.0.2.1.92 on production, 19.0.2.3.x on test): it relies only on fields that
exist in both, and where a field's storage could differ between them (plan
totals, schedule remaining amounts) it aggregates in Python rather than in a
``read_group`` that would break on the version where the field is not stored.
"""

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

# "See commission / balance information on an employee form" — implied by
# every installment/investment manager and admin group.
QUERY_GROUP = 'installment_management.group_feature_employee_commission_view'

PENDING_COMMISSION_STATES = ('pending', 'partial')
IN_PROCESS_WITHDRAWAL_STATES = ('submitted', 'approved', 'in_payment')
SOLD_PLAN_STATES = ('confirmed', 'in_progress', 'completed')
SOLD_INVESTMENT_STATES = ('confirmed', 'active', 'matured')
REFERRAL_EXCLUDED_STREAMS = ('incharge', 'extra_commission')
MAX_UPLINE_DEPTH = 30
MAX_DOWNLINE_ROWS = 60


class A2zEmployeeQuery(models.AbstractModel):
    _name = 'a2z.employee.query'
    _description = 'A2Z Employee Query'

    # ------------------------------------------------------------------
    # Access
    # ------------------------------------------------------------------
    @api.model
    def _check_query_access(self):
        user = self.env.user
        if self.env.is_superuser() or user.has_group('base.group_system'):
            return
        if user.has_group(QUERY_GROUP):
            return
        raise AccessError(_(
            "You are not allowed to look up other employees' commission and "
            "balance information."))

    @api.model
    def can_query(self):
        try:
            self._check_query_access()
            return True
        except AccessError:
            return False

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------
    @api.model
    def _employee_card(self, emp):
        return {
            'id': emp.id,
            'name': emp.name,
            'agent_code': emp.legacy_agent_code or '',
            'designation': emp.job_id.name or '',
            'department': emp.department_id.name or '',
            'mobile': emp.mobile_phone or emp.work_phone or '',
            'email': emp.work_email or '',
            'active': emp.active,
            'avatar': '/web/image/hr.employee/%s/avatar_128' % emp.id,
        }

    @api.model
    def search_employees(self, term, limit=8):
        """Suggestions for the search box: agent ID, mobile, email or name.

        Reuses installment_management's widened ``name_search`` (name, mobile,
        work phone, work/private email, agent ID) so this box finds exactly
        what the employee pickers elsewhere find. An exact agent-ID match is
        floated to the top, so typing a full "AG-000757" lands on that agent.
        """
        self._check_query_access()
        term = (term or '').strip()
        if len(term) < 2:
            return []
        limit = max(1, min(int(limit or 8), 25))
        Employee = self.env['hr.employee'].sudo()
        exact = Employee.search([('legacy_agent_code', '=ilike', term)], limit=1)
        if not exact and term.isdigit():
            # People say "757" for AG-000757. A bare number matches dozens of
            # mobiles and other codes (AG-000757 also contains "75"), so the
            # zero-padded agent ID has to be floated first explicitly or it
            # can fall outside the visible suggestions.
            exact = Employee.search(
                [('legacy_agent_code', '=like', '%%-%s' % term.lstrip('0').zfill(6))],
                limit=1)
        ids = [emp_id for emp_id, _name in Employee.name_search(term, limit=limit)]
        ordered = exact.ids + [i for i in ids if i not in exact.ids]
        return [self._employee_card(e) for e in Employee.browse(ordered[:limit])]

    # ------------------------------------------------------------------
    # Referral scope
    # ------------------------------------------------------------------
    @staticmethod
    def _tup(ids):
        """SQL IN needs a non-empty tuple; (0,) matches nothing."""
        return tuple(ids) or (0,)

    @api.model
    def _referred_ids(self, employee_id):
        """(investment ids, installment plan ids) under this employee's
        reference — any state. See the comment in get_employee_summary.

        In-charge and Extra Commission payments are left out on purpose: the
        in-charge pool is a separate assignment, and Extra Commission can go to
        a recipient outside the referral chain (structure rows carrying a
        source_employee_id are those recipients)."""
        self.env.flush_all()
        cr = self.env.cr
        params = {'e': employee_id, 'x': REFERRAL_EXCLUDED_STREAMS}
        cr.execute("""
            SELECT id FROM investment_record WHERE referrer_employee_id = %(e)s
            UNION SELECT record_id FROM investment_commission_structure
                   WHERE employee_id = %(e)s AND source_employee_id IS NULL
            UNION SELECT investment_record_id FROM commission_record
                   WHERE employee_id = %(e)s AND investment_record_id IS NOT NULL
                     AND coalesce(stream_type, '') NOT IN %(x)s""", params)
        inv_ids = sorted({r[0] for r in cr.fetchall() if r[0]})
        cr.execute("""
            SELECT id FROM installment_plan WHERE employee_id = %(e)s
            UNION SELECT plan_id FROM installment_plan_commission_structure
                   WHERE employee_id = %(e)s AND source_employee_id IS NULL
            UNION SELECT installment_plan_id FROM commission_record
                   WHERE employee_id = %(e)s AND installment_plan_id IS NOT NULL
                     AND coalesce(stream_type, '') NOT IN %(x)s""", params)
        plan_ids = sorted({r[0] for r in cr.fetchall() if r[0]})
        return inv_ids, plan_ids

    @api.model
    def action_open_referred(self, employee_id, kind):
        """List investment plans / installment plans / customers under this
        employee's reference. The ids are resolved here, not in the browser;
        the list itself still opens with the viewer's own access rights."""
        self._check_query_access()
        emp = self.env['hr.employee'].sudo().with_context(active_test=False).browse(int(employee_id)).exists()
        if not emp:
            return False
        inv_ids, plan_ids = self._referred_ids(emp.id)
        views = [[False, 'list'], [False, 'form']]
        if kind == 'investment':
            return {'type': 'ir.actions.act_window', 'res_model': 'investment.record',
                    'name': _('Investment Plans under %s', emp.name),
                    'domain': [('id', 'in', inv_ids)], 'views': views, 'target': 'current'}
        if kind == 'plan':
            return {'type': 'ir.actions.act_window', 'res_model': 'installment.plan',
                    'name': _('Installment Plans under %s', emp.name),
                    'domain': [('id', 'in', plan_ids)], 'views': views, 'target': 'current'}
        if kind == 'customer':
            cr = self.env.cr
            cr.execute("""SELECT DISTINCT partner_id FROM (
                              SELECT partner_id FROM investment_record WHERE id IN %s AND state IN %s
                              UNION ALL
                              SELECT partner_id FROM installment_plan WHERE id IN %s AND state IN %s
                          ) x WHERE partner_id IS NOT NULL""",
                       (self._tup(inv_ids), SOLD_INVESTMENT_STATES, self._tup(plan_ids), SOLD_PLAN_STATES))
            partner_ids = [r[0] for r in cr.fetchall()]
            return {'type': 'ir.actions.act_window', 'res_model': 'res.partner',
                    'name': _('Customers under %s', emp.name),
                    'domain': [('id', 'in', partner_ids)], 'views': views, 'target': 'current'}
        return False

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------
    @api.model
    def get_employee_summary(self, employee_id):
        self._check_query_access()
        Employee = self.env['hr.employee'].sudo().with_context(active_test=False)
        emp = Employee.browse(int(employee_id)).exists()
        if not emp:
            return {'found': False}

        today = fields.Date.context_today(self)
        currency = emp.company_id.currency_id or self.env.company.currency_id
        rnd = currency.round

        profile = self._employee_card(emp)
        profile.update({
            'work_phone': emp.work_phone or '',
            'joining_date': fields.Date.to_string(emp.first_joining_date)
            if 'first_joining_date' in emp._fields and emp.first_joining_date else '',
            'company': emp.company_id.name or '',
            'contact_id': emp.work_contact_id.id or False,
            'contact_name': emp.work_contact_id.display_name or '',
        })

        Commission = self.env['commission.record'].sudo()

        # ── Balance (the module's own single source of truth) ──────────
        totals = Commission._read_balance_totals([emp.id]).get(emp.id, {})
        earned = totals.get('earned', 0.0) or 0.0
        withdrawn = totals.get('withdrawn', 0.0) or 0.0

        Withdrawal = self.env['commission.withdrawal'].sudo()
        wd = {'paid_count': 0, 'paid_amount': 0.0, 'in_process_count': 0,
              'in_process_amount': 0.0, 'request_count': 0, 'last_paid_date': ''}
        for state, count, amount in Withdrawal._read_group(
                [('employee_id', '=', emp.id)], ['state'],
                ['__count', 'withdrawal_amount:sum']):
            if state in ('rejected', 'cancelled'):
                continue
            wd['request_count'] += count
            if state == 'paid':
                wd['paid_count'] += count
                wd['paid_amount'] += amount or 0.0
            elif state in IN_PROCESS_WITHDRAWAL_STATES:
                wd['in_process_count'] += count
                wd['in_process_amount'] += amount or 0.0
        # What the withdrawn money was actually FOR — the same records as the
        # totals above, split by purpose, so the page and the accounts agree.
        by_purpose = {}
        for purpose, state, count, amount in Withdrawal._read_group(
                [('employee_id', '=', emp.id)], ['withdrawal_purpose_id', 'state'],
                ['__count', 'withdrawal_amount:sum']):
            if state in ('rejected', 'cancelled'):
                continue
            row = by_purpose.setdefault(purpose.id or 0, {
                'id': purpose.id or False,
                'name': purpose.name or _('Purpose not set'),
                'code': purpose.code or '',
                'paid_count': 0, 'paid_amount': 0.0,
                'open_count': 0, 'open_amount': 0.0,
                'total_count': 0, 'total_amount': 0.0,
            })
            row['total_count'] += count
            row['total_amount'] += amount or 0.0
            if state == 'paid':
                row['paid_count'] += count
                row['paid_amount'] += amount or 0.0
            else:
                row['open_count'] += count
                row['open_amount'] += amount or 0.0
        wd['by_purpose'] = sorted(
            ({k: (rnd(v) if isinstance(v, float) else v) for k, v in row.items()}
             for row in by_purpose.values()),
            key=lambda r: -r['paid_amount'])

        # KPIs the owner reads first: where most of the money went, how much
        # left the balance for something other than plain commission, and what
        # is still waiting.
        paid_rows = [r for r in wd['by_purpose'] if r['paid_amount']]
        paid_all = sum(r['paid_amount'] for r in paid_rows)
        non_commission = [r for r in wd['by_purpose']
                          if r['code'] and r['code'] != 'commission']
        top = paid_rows[0] if paid_rows else None
        wd['purpose_kpi'] = {
            'top_name': top['name'] if top else '',
            'top_amount': rnd(top['paid_amount']) if top else 0.0,
            'top_share': rnd(top['paid_amount'] / paid_all * 100.0) if top and paid_all else 0.0,
            'purposes_used': len([r for r in wd['by_purpose'] if r['total_count']]),
            'non_commission_amount': rnd(sum(r['paid_amount'] for r in non_commission)),
            'non_commission_count': sum(r['paid_count'] for r in non_commission),
            'non_commission_share': rnd(
                sum(r['paid_amount'] for r in non_commission) / paid_all * 100.0) if paid_all else 0.0,
            'open_amount': rnd(sum(r['open_amount'] for r in wd['by_purpose'])),
            'open_count': sum(r['open_count'] for r in wd['by_purpose']),
        }

        last_paid = Withdrawal.search(
            [('employee_id', '=', emp.id), ('state', '=', 'paid'),
             ('payment_date', '!=', False)], order='payment_date desc', limit=1)
        wd['last_paid_date'] = fields.Date.to_string(last_paid.payment_date) if last_paid else ''

        Adjustment = self.env['commission.balance.adjustment'].sudo()
        loan = {'open_debit': 0.0, 'open_debit_count': 0, 'open_loan': 0.0,
                'open_credit': 0.0}
        for adj_type, category, count, open_amount in Adjustment._read_group(
                [('employee_id', '=', emp.id), ('state', '=', 'confirmed')],
                ['adjustment_type', 'category'], ['__count', 'open_amount:sum']):
            if adj_type == 'debit':
                loan['open_debit'] += open_amount or 0.0
                loan['open_debit_count'] += count
                if category == 'loan':
                    loan['open_loan'] += open_amount or 0.0
            else:
                loan['open_credit'] += open_amount or 0.0

        balance = {
            'available': rnd(totals.get('available', 0.0) or 0.0),
            'earned': rnd(earned),
            'pending': rnd(totals.get('pending', 0.0) or 0.0),
            'withdrawn': rnd(withdrawn),
            # Derived here rather than read from commission_overdrawn_amount,
            # which only exists on installment_management 19.0.2.1.98+.
            'overdrawn': rnd(max(withdrawn - earned, 0.0)),
            'loan_open': rnd(loan['open_debit']),
            'loan_open_count': loan['open_debit_count'],
            'loan_only_open': rnd(loan['open_loan']),
            'credit_open': rnd(loan['open_credit']),
        }
        balance['is_negative'] = balance['available'] < 0 or balance['loan_open'] > 0 \
            or balance['overdrawn'] > 0

        # Reconciliation: the balance formula made visible —
        # approved-not-withdrawn + open credits - open loans = current balance.
        company_leg = [('company_id', 'in', (False, emp.company_id.id))] if emp.company_id else []
        unwithdrawn = Commission._read_group(
            [('employee_id', '=', emp.id), ('state', '=', 'approved'),
             ('withdrawal_id', '=', False), ('balance_adjustment_id', '=', False)] + company_leg,
            [], ['net_amount:sum'])[0][0] or 0.0
        drafts = Withdrawal.search([('employee_id', '=', emp.id), ('state', '=', 'draft')],
                                   order='date desc, id desc')
        draft_amount = sum(drafts.mapped('withdrawal_amount'))
        balance.update({
            'approved_unwithdrawn': rnd(unwithdrawn),
            'draft_count': len(drafts),
            'draft_amount': rnd(draft_amount),
            'available_after_drafts': rnd(balance['available'] - draft_amount),
        })
        balance['reconcile_difference'] = rnd(
            balance['available'] - (balance['approved_unwithdrawn'] + balance['credit_open'] - balance['loan_open']))

        journals = self.env['account.journal'].sudo().search(
            [('type', 'in', ('cash', 'bank')), ('company_id', '=', emp.company_id.id or self.env.company.id)],
            order='type desc, sequence, name')
        default_journal = journals.filtered(lambda j: j.type == 'cash')[:1] or journals[:1]
        withdraw = {
            'min_amount': rnd(float(self.env['ir.config_parameter'].sudo().get_param(
                'installment_management.min_withdrawal_amount', '1000.0') or 0.0)),
            'can_create': self.env['commission.withdrawal'].has_access('create'),
            'can_confirm': self._can_confirm_withdrawals(),
            'can_discard': self.env['commission.withdrawal'].has_access('unlink'),
            'journals': [{'id': j.id, 'name': j.name, 'type': j.type,
                          'is_mfs': bool(j.is_mfs) if 'is_mfs' in j._fields else False} for j in journals],
            'default_journal_id': default_journal.id or False,
            'drafts': [{
                'id': d.id, 'name': d.name, 'date': fields.Date.to_string(d.date) if d.date else '',
                'amount': rnd(d.withdrawal_amount), 'journal': d.payment_journal_id.name or '',
                'reference': d.payment_reference or '', 'note': d.notes or '',
                'purpose': d.withdrawal_purpose_id.name or '',
                'purpose_note': d.purpose_note or '',
            } for d in drafts],
        }
        Purpose = self.env['a2z.withdrawal.purpose'].sudo()
        purposes = Purpose._available(emp.company_id or self.env.company)
        default_purpose = purposes.filtered('is_commission_payout')[:1] or purposes[:1]
        withdraw.update({
            'purposes': [{
                'id': p.id, 'name': p.name, 'code': p.code or '',
                'requires_note': p.requires_note,
                'description': p.description or '',
                'account': p.account_id.display_name or '',
            } for p in purposes],
            'default_purpose_id': default_purpose.id or False,
        })

        # ── Commissions by state ────────────────────────────────────────
        commissions = {k: {'count': 0, 'amount': 0.0} for k in ('approved', 'pending', 'paid')}
        for state, count, amount in Commission._read_group(
                [('employee_id', '=', emp.id),
                 ('state', 'in', ['approved', 'paid', *PENDING_COMMISSION_STATES])],
                ['state'], ['__count', 'commission_amount:sum']):
            key = 'pending' if state in PENDING_COMMISSION_STATES else state
            commissions[key]['count'] += count
            commissions[key]['amount'] += amount or 0.0
        for bucket in commissions.values():
            bucket['amount'] = rnd(bucket['amount'])

        # ── Sales under this employee's reference ───────────────────────
        # A senior agent rarely sells personally; they sit in the referral
        # chain above their team's sales. "Under reference" is every sale
        # where they are in that chain: their own, the ones whose frozen
        # commission structure names them, and the ones they are actually
        # paid commission on. Plain downline would drift when people move in
        # the tree, and the frozen structure alone misses migrated plans
        # (it is only written when a plan is confirmed in Odoo).
        inv_ids, plan_ids = self._referred_ids(emp.id)
        cr = self.env.cr
        t_inv, t_plan = self._tup(inv_ids), self._tup(plan_ids)
        cr.execute("SELECT id FROM investment_record WHERE id IN %s AND state IN %s",
                   (t_inv, SOLD_INVESTMENT_STATES))
        sold_inv = [r[0] for r in cr.fetchall()]
        cr.execute("SELECT id FROM installment_plan WHERE id IN %s AND state IN %s",
                   (t_plan, SOLD_PLAN_STATES))
        sold_plan = [r[0] for r in cr.fetchall()]
        s_inv, s_plan = self._tup(sold_inv), self._tup(sold_plan)

        cr.execute("""SELECT count(*), coalesce(sum(amount), 0),
                             count(*) FILTER (WHERE referrer_employee_id = %s)
                        FROM investment_record WHERE id IN %s""", (emp.id, s_inv))
        inv_count, inv_amount, inv_direct = cr.fetchone()
        cr.execute("""SELECT count(*), coalesce(sum(total_amount), 0),
                             count(*) FILTER (WHERE employee_id = %s)
                        FROM installment_plan WHERE id IN %s""", (emp.id, s_plan))
        plan_count, plan_amount, plan_direct = cr.fetchone()
        cr.execute("SELECT count(*) FROM investment_record WHERE id IN %s AND state = 'draft'", (t_inv,))
        inv_draft = cr.fetchone()[0]
        cr.execute("SELECT count(*) FROM installment_plan WHERE id IN %s AND state = 'draft'", (t_plan,))
        plan_draft = cr.fetchone()[0]

        def distinct(inv_col, plan_sql):
            cr.execute("""SELECT count(DISTINCT v) FROM (
                              SELECT %s AS v FROM investment_record WHERE id IN %%s
                              UNION ALL %s) x WHERE v IS NOT NULL""" % (inv_col, plan_sql),
                       (s_inv, s_plan))
            return cr.fetchone()[0]
        customer_count = distinct('partner_id', 'SELECT partner_id FROM installment_plan WHERE id IN %s')
        project_count = distinct('project_id', 'SELECT project_id FROM installment_plan WHERE id IN %s')
        product_count = distinct('product_id', 'SELECT product_id FROM installment_plan_line WHERE plan_id IN %s')
        cr.execute("""SELECT count(DISTINCT v) FROM (
                          SELECT partner_id AS v FROM investment_record WHERE id IN %s AND referrer_employee_id = %s
                          UNION ALL SELECT partner_id FROM installment_plan WHERE id IN %s AND employee_id = %s
                      ) x WHERE v IS NOT NULL""", (s_inv, emp.id, s_plan, emp.id))
        direct_customer_count = cr.fetchone()[0]

        sales = {
            'investment_count': inv_count,
            'investment_amount': rnd(float(inv_amount)),
            'investment_direct_count': inv_direct,
            'investment_draft_count': inv_draft,
            'plan_count': plan_count,
            'plan_amount': rnd(float(plan_amount)),
            'plan_direct_count': plan_direct,
            'plan_draft_count': plan_draft,
            'product_count': product_count,
            'project_count': project_count,
            'customer_count': customer_count,
            'direct_customer_count': direct_customer_count,
        }
        sales['sold_count'] = inv_count + plan_count
        sales['sold_amount'] = rnd(sales['investment_amount'] + sales['plan_amount'])
        sales['direct_count'] = inv_direct + plan_direct

        # ── Installment collection on those plans (SQL: 2,700 plans ≈ 0.15 s)
        cr.execute("""
            SELECT count(*),
                   coalesce(sum(paid_amount), 0),
                   count(*) FILTER (WHERE NOT open_),
                   coalesce(sum(rem) FILTER (WHERE open_ AND due_date < %(today)s), 0),
                   count(*) FILTER (WHERE open_ AND due_date < %(today)s),
                   coalesce(sum(rem) FILTER (WHERE open_ AND (due_date IS NULL OR due_date >= %(today)s)), 0),
                   count(*) FILTER (WHERE open_ AND (due_date IS NULL OR due_date >= %(today)s)),
                   min(due_date) FILTER (WHERE open_ AND due_date >= %(today)s)
              FROM (SELECT paid_amount, due_date,
                           greatest(coalesce(amount, 0) - coalesce(paid_amount, 0), 0) AS rem,
                           (state <> 'paid' AND coalesce(amount, 0) - coalesce(paid_amount, 0) > 0) AS open_
                      FROM installment_schedule WHERE plan_id IN %(plans)s) s""",
                   {'today': today, 'plans': s_plan})
        (sched_count, paid_amount, paid_count, due_amount, due_count,
         up_amount, up_count, next_due) = cr.fetchone()
        installment = {
            'plan_count': plan_count, 'schedule_count': sched_count,
            'paid_amount': rnd(float(paid_amount)), 'paid_count': paid_count,
            'due_amount': rnd(float(due_amount)), 'due_count': due_count,
            'upcoming_amount': rnd(float(up_amount)), 'upcoming_count': up_count,
            'next_due_date': fields.Date.to_string(next_due) if next_due else '',
        }
        collectable = installment['paid_amount'] + installment['due_amount'] + installment['upcoming_amount']
        installment['collected_pct'] = round(installment['paid_amount'] / collectable * 100, 1) if collectable else 0.0

        # ── Customers (top by value) ────────────────────────────────────
        cr.execute("""
            SELECT partner_id, sum(inv), sum(pl), sum(amt) FROM (
                SELECT partner_id, 1 AS inv, 0 AS pl, coalesce(amount, 0) AS amt
                  FROM investment_record WHERE id IN %s
                UNION ALL
                SELECT partner_id, 0, 1, coalesce(total_amount, 0)
                  FROM installment_plan WHERE id IN %s
            ) x WHERE partner_id IS NOT NULL
            GROUP BY partner_id ORDER BY sum(amt) DESC LIMIT 8""", (s_inv, s_plan))
        rows = cr.fetchall()
        partners = {p.id: p for p in self.env['res.partner'].sudo().browse([r[0] for r in rows])}
        top_customers = [{
            'id': pid, 'name': partners[pid].display_name, 'phone': partners[pid].phone or '',
            'investments': inv_n, 'plans': plan_n, 'amount': rnd(float(amount)),
        } for pid, inv_n, plan_n, amount in rows]

        # ── Hierarchy ───────────────────────────────────────────────────
        upline, seen, cursor = [], {emp.id}, emp.parent_id
        while cursor and cursor.id not in seen and len(upline) < MAX_UPLINE_DEPTH:
            upline.append(self._employee_card(cursor))
            seen.add(cursor.id)
            cursor = cursor.parent_id
        upline.reverse()  # top of the tree first, direct upline last

        ActiveEmployee = self.env['hr.employee'].sudo()
        children = emp.child_ids.filtered('active').sorted('name')
        downline = []
        for child in children[:MAX_DOWNLINE_ROWS]:
            card = self._employee_card(child)
            card['team_size'] = ActiveEmployee.search_count([('id', 'child_of', child.id)]) - 1
            downline.append(card)
        hierarchy = {
            'upline': upline,
            'downline': downline,
            'direct_count': len(children),
            'team_size': ActiveEmployee.search_count([('id', 'child_of', emp.id)]) - 1,
        }

        # ── KPI charts: last 12 months ──────────────────────────────────
        first = today.replace(day=1) - relativedelta(months=11)
        months = [first + relativedelta(months=i) for i in range(12)]
        slot = {(m.year, m.month): i for i, m in enumerate(months)}
        earned_series, pending_series = [0.0] * 12, [0.0] * 12
        for month, state, amount in Commission._read_group(
                [('employee_id', '=', emp.id), ('date', '>=', first),
                 ('state', 'in', ['approved', 'paid', *PENDING_COMMISSION_STATES])],
                ['date:month', 'state'], ['commission_amount:sum']):
            i = slot.get((month.year, month.month)) if month else None
            if i is None:
                continue
            if state in PENDING_COMMISSION_STATES:
                pending_series[i] += amount or 0.0
            else:
                earned_series[i] += amount or 0.0
        inv_series, plan_series = [0.0] * 12, [0.0] * 12
        cr.execute("""SELECT date_trunc('month', start_date)::date, coalesce(sum(amount), 0)
                        FROM investment_record WHERE id IN %s AND start_date >= %s
                       GROUP BY 1""", (s_inv, first))
        for month, amount in cr.fetchall():
            i = slot.get((month.year, month.month)) if month else None
            if i is not None:
                inv_series[i] += float(amount)
        # first_installment_date is read through the ORM: plans have no sale
        # date, and its storage is not guaranteed across module versions.
        for row in self.env['installment.plan'].sudo().browse(sold_plan).read(
                ['first_installment_date', 'total_amount']):
            d = row['first_installment_date']
            i = slot.get((d.year, d.month)) if d else None
            if i is not None:
                plan_series[i] += row['total_amount'] or 0.0
        stream_labels = dict(Commission._fields['stream_type']._description_selection(self.env))
        mix = []
        for stream, amount in Commission._read_group(
                [('employee_id', '=', emp.id),
                 ('state', 'in', ['approved', 'paid', *PENDING_COMMISSION_STATES])],
                ['stream_type'], ['commission_amount:sum']):
            if amount:
                mix.append({'label': stream_labels.get(stream, stream or _('Other')),
                            'amount': rnd(amount)})
        mix.sort(key=lambda m: -m['amount'])
        # Withdrawals by purpose over the same 12 months, stacked: the top
        # five purposes by amount, everything else folded into "Other
        # purposes" so a long list cannot make the chart unreadable.
        purpose_names = [r['name'] for r in wd['by_purpose'] if r['paid_amount']]
        top_names = purpose_names[:5]
        series = {name: [0.0] * 12 for name in top_names}
        other_series = [0.0] * 12
        has_other = False
        for withdrawal in Withdrawal.search(
                [('employee_id', '=', emp.id), ('state', '=', 'paid'),
                 ('payment_date', '>=', first)]):
            day = withdrawal.payment_date or withdrawal.date
            i = slot.get((day.year, day.month)) if day else None
            if i is None:
                continue
            name = withdrawal.withdrawal_purpose_id.name or _('Purpose not set')
            amount = float(withdrawal.withdrawal_amount or 0.0)
            if name in series:
                series[name][i] += amount
            else:
                other_series[i] += amount
                has_other = True
        # A purpose with nothing in these 12 months adds an empty bar and an
        # empty legend entry; dropped, so an agent whose last payout was years
        # ago gets the "nothing in the last 12 months" note instead of a chart
        # with no bars in it.
        purpose_months = [{'label': name, 'data': [rnd(v) for v in series[name]]}
                          for name in top_names if sum(series[name])]
        if has_other and sum(other_series):
            purpose_months.append({'label': _('Other purposes'),
                                   'data': [rnd(v) for v in other_series]})

        charts = {
            'labels': [m.strftime('%b %y') for m in months],
            'withdraw_purpose_mix': [
                {'label': r['name'], 'amount': r['paid_amount']}
                for r in wd['by_purpose'] if r['paid_amount']],
            'withdraw_purpose_months': purpose_months,
            'commission_earned': [rnd(v) for v in earned_series],
            'commission_pending': [rnd(v) for v in pending_series],
            'sales_investment': [rnd(v) for v in inv_series],
            'sales_installment': [rnd(v) for v in plan_series],
            'commission_mix': mix,
        }

        # ── Smart buttons ───────────────────────────────────────────────
        counts = {
            'commissions': Commission.search_count([('employee_id', '=', emp.id)]),
            'investments': len(inv_ids),
            'plans': len(plan_ids),
            'customers': customer_count,
            'withdrawals': Withdrawal.search_count([('employee_id', '=', emp.id)]),
        }

        return {
            'found': True,
            'withdraw': withdraw,
            'currency_id': currency.id,
            'today': fields.Date.to_string(today),
            'profile': profile,
            'balance': balance,
            'withdrawals': {k: (rnd(v) if isinstance(v, float) else v) for k, v in wd.items()},
            'commissions': commissions,
            'sales': sales,
            'installment': installment,
            'customers': top_customers,
            'hierarchy': hierarchy,
            'charts': charts,
            'counts': counts,
            # Checked as the REAL user, not sudo: the button is only offered to
            # someone the withdrawal form would actually let create one.
            'can_withdraw': self.env['commission.withdrawal'].has_access('create'),
        }

    # ------------------------------------------------------------------
    # Withdrawals from the page (Draft -> Confirm)
    # ------------------------------------------------------------------
    @api.model
    def _can_confirm_withdrawals(self):
        try:
            self.env['commission.withdrawal']._check_withdrawal_approver_access()
            return True
        except (UserError, AccessError):
            return False

    @api.model
    def _withdrawal_headroom(self, emp, exclude_id=False):
        """Available balance minus the other drafts still waiting."""
        currency = emp.company_id.currency_id or self.env.company.currency_id
        available = self.env['commission.record'].sudo()._read_balance_totals([emp.id]).get(emp.id, {}).get('available', 0.0)
        domain = [('employee_id', '=', emp.id), ('state', '=', 'draft')]
        if exclude_id:
            domain.append(('id', '!=', exclude_id))
        drafts = sum(self.env['commission.withdrawal'].sudo().search(domain).mapped('withdrawal_amount'))
        return currency, currency.round(available), currency.round(drafts), currency.round(available - drafts)

    @api.model
    def create_withdrawal(self, employee_id, amount, journal_id=False, reference='', note='',
                          confirm=False, purpose_id=False, purpose_note=''):
        """Create a draft withdrawal for the looked-up employee, optionally
        confirming it straight away. Created as the REAL user, so the normal
        withdrawal access rules apply; Confirm checks approver rights itself."""
        self._check_query_access()
        emp = self.env['hr.employee'].sudo().with_context(active_test=False).browse(int(employee_id)).exists()
        if not emp:
            raise UserError(_('That employee no longer exists.'))
        currency, available, drafts, headroom = self._withdrawal_headroom(emp)
        amount = currency.round(float(amount or 0.0))
        if currency.compare_amounts(amount, 0.0) <= 0:
            raise UserError(_('Enter a withdrawal amount greater than zero.'))
        if currency.compare_amounts(amount, headroom) > 0:
            raise UserError(_(
                'You can withdraw at most %(headroom).2f for %(name)s: the balance is %(available).2f '
                'and %(drafts).2f is already in draft withdrawals.',
                headroom=headroom, name=emp.name, available=available, drafts=drafts))
        Withdrawal = self.env['commission.withdrawal']
        vals = {
            'employee_id': emp.id,
            'withdrawal_amount': amount,
            'withdrawal_type': 'partial',
            'payment_journal_id': int(journal_id) if journal_id else False,
            'payment_reference': (reference or '').strip() or False,
            'notes': (note or '').strip() or False,
        }
        purpose = self.env['a2z.withdrawal.purpose'].sudo().browse(int(purpose_id)).exists() \
            if purpose_id else self.env['a2z.withdrawal.purpose']._default_purpose(emp.company_id)
        purpose_note = (purpose_note or '').strip()
        if purpose.requires_note and not purpose_note:
            raise UserError(_(
                'Write the reason for "%s" — it is kept with the withdrawal.', purpose.name))
        vals['withdrawal_purpose_id'] = purpose.id or False
        vals['purpose_note'] = purpose_note or False
        if 'payee_type' in Withdrawal._fields:
            vals['payee_type'] = 'employee'
        if 'company_id' in Withdrawal._fields and emp.company_id:
            vals['company_id'] = emp.company_id.id
        withdrawal = Withdrawal.create(vals)
        if confirm:
            withdrawal.action_a2z_confirm()
        return self._withdrawal_result(withdrawal)

    @api.model
    def confirm_withdrawal(self, withdrawal_id):
        self._check_query_access()
        withdrawal = self.env['commission.withdrawal'].browse(int(withdrawal_id)).exists()
        if not withdrawal:
            raise UserError(_('That withdrawal no longer exists.'))
        emp = withdrawal.employee_id.sudo()
        currency, available, drafts, headroom = self._withdrawal_headroom(emp, exclude_id=withdrawal.id)
        if currency.compare_amounts(withdrawal.withdrawal_amount, available) > 0:
            raise UserError(_(
                '%(name)s asks for %(amount).2f but the balance is only %(available).2f now.',
                name=withdrawal.name, amount=withdrawal.withdrawal_amount, available=available))
        withdrawal.action_a2z_confirm()
        return self._withdrawal_result(withdrawal)

    @api.model
    def discard_withdrawal(self, withdrawal_id):
        self._check_query_access()
        withdrawal = self.env['commission.withdrawal'].browse(int(withdrawal_id)).exists()
        if not withdrawal:
            return True
        if withdrawal.state != 'draft':
            raise UserError(_('Only a draft withdrawal can be discarded.'))
        withdrawal.unlink()
        return True

    @api.model
    def _withdrawal_result(self, withdrawal):
        invoice = withdrawal.sudo().invoice_id
        return {
            'id': withdrawal.id,
            'name': withdrawal.name,
            'state': withdrawal.state,
            'bill': invoice.name or '',
            'journal': withdrawal.sudo().payment_journal_id.name or '',
        }

    @api.model
    def action_open_withdrawals(self, employee_id, purpose_id=False):
        """The withdrawal list for this employee, optionally for one purpose —
        what the purpose chips on the page open."""
        self._check_query_access()
        emp = self.env['hr.employee'].sudo().with_context(active_test=False).browse(int(employee_id)).exists()
        if not emp:
            raise UserError(_('That employee no longer exists.'))
        domain = [('employee_id', '=', emp.id)]
        name = _('Withdrawals — %s', emp.name)
        if purpose_id:
            purpose = self.env['a2z.withdrawal.purpose'].sudo().browse(int(purpose_id)).exists()
            domain.append(('withdrawal_purpose_id', '=', purpose.id if purpose else False))
            if purpose:
                name = _('%(purpose)s — %(name)s', purpose=purpose.name, name=emp.name)
        elif purpose_id is None:
            domain.append(('withdrawal_purpose_id', '=', False))
        return {
            'type': 'ir.actions.act_window',
            'name': name,
            'res_model': 'commission.withdrawal',
            'view_mode': 'list,form',
            # A raw action dict must carry `views`: the web client reads it
            # directly and cannot fall back to view_mode on its own.
            'views': [(False, 'list'), (False, 'form')],
            'domain': domain,
            'context': {'search_default_group_by_purpose': 1 if not purpose_id else 0},
        }

    @api.model
    def print_withdrawal_history(self, employee_id):
        """The Withdrawal History PDF for this employee."""
        self._check_query_access()
        emp = self.env['hr.employee'].sudo().with_context(active_test=False).browse(int(employee_id)).exists()
        if not emp:
            raise UserError(_('That employee no longer exists.'))
        return self.env.ref(
            'employee_information_a2z.action_report_a2z_withdrawal_history'
        ).report_action(emp.ids)

    # ------------------------------------------------------------------
    # Statement with running balance
    # ------------------------------------------------------------------
    @api.model
    def get_statement(self, employee_id, limit=40, offset=0):
        """Everything that moved this employee's balance, oldest first for the
        running balance, returned newest first.

        In:  approved/paid commissions (net), grouped per day; balance credits.
        Out: confirmed withdrawals; loans / advances / penalties.
        Draft withdrawals are listed but do not move the balance.
        The final running balance is compared with the current balance, and
        any difference (e.g. history migrated with rounding) is reported, not
        hidden."""
        self._check_query_access()
        emp = self.env['hr.employee'].sudo().with_context(active_test=False).browse(int(employee_id)).exists()
        if not emp:
            return {'rows': [], 'total': 0, 'final_balance': 0.0, 'difference': 0.0}
        currency = emp.company_id.currency_id or self.env.company.currency_id
        rnd = currency.round
        self.env.flush_all()
        cr = self.env.cr
        company_sql, company_params = ('', ())
        if emp.company_id:
            company_sql, company_params = (' AND (company_id IS NULL OR company_id = %s)', (emp.company_id.id,))

        entries = []
        cr.execute("""SELECT date, count(*), coalesce(sum(net_amount), 0) FROM commission_record
                       WHERE employee_id = %s AND state IN ('approved', 'paid') AND (active IS NULL OR active)"""
                   + company_sql + " GROUP BY date", (emp.id,) + company_params)
        for day, count, amount in cr.fetchall():
            entries.append({'date': day, 'order': 0, 'kind': 'commission',
                            'label': _('Commissions approved (%s)', count), 'reference': '',
                            'amount_in': float(amount), 'amount_out': 0.0, 'pending': False})

        Withdrawal = self.env['commission.withdrawal'].sudo()
        for w in Withdrawal.search([('employee_id', '=', emp.id), ('state', 'in', ('paid', 'draft'))]):
            pending = w.state == 'draft'
            entries.append({
                'date': w.date if pending else (w.payment_date or w.date), 'order': 2 if pending else 1,
                'kind': 'draft' if pending else 'withdrawal',
                'label': (_('Draft withdrawal %s — not deducted yet', w.name) if pending
                          else _('Withdrawal %s', w.name)),
                'reference': ' · '.join(x for x in (
                    w.withdrawal_purpose_id.name, w.purpose_note, w.invoice_id.name,
                    w.payment_journal_id.name, w.payment_reference) if x),
                'amount_in': 0.0, 'amount_out': float(w.withdrawal_amount or 0.0), 'pending': pending,
                'record_id': w.id,
            })

        Adjustment = self.env['commission.balance.adjustment'].sudo()
        categories = dict(Adjustment._fields['category']._description_selection(self.env))
        for a in Adjustment.search([('employee_id', '=', emp.id), ('state', 'in', ('confirmed', 'settled'))]):
            debit = a.adjustment_type == 'debit'
            entries.append({
                'date': a.date, 'order': 1, 'kind': 'loan' if debit else 'credit',
                'label': '%s: %s' % (categories.get(a.category, a.category), a.reason or a.name or ''),
                'reference': a.name or '',
                'amount_in': 0.0 if debit else float(a.amount or 0.0),
                'amount_out': float(a.amount or 0.0) if debit else 0.0, 'pending': False,
            })

        entries.sort(key=lambda e: (e['date'] or fields.Date.today(), e['order']))
        running = 0.0
        for e in entries:
            if not e['pending']:
                running += e['amount_in'] - e['amount_out']
            e['balance'] = rnd(running)
            e['amount_in'] = rnd(e['amount_in'])
            e['amount_out'] = rnd(e['amount_out'])
            e['date'] = fields.Date.to_string(e['date']) if e['date'] else ''
        available = self.env['commission.record'].sudo()._read_balance_totals([emp.id]).get(emp.id, {}).get('available', 0.0)
        newest_first = list(reversed(entries))
        offset, limit = max(int(offset or 0), 0), max(1, min(int(limit or 40), 200))
        return {
            'rows': newest_first[offset:offset + limit],
            'total': len(entries),
            'final_balance': rnd(running),
            'difference': rnd(available - running),
        }
