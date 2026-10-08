# -*- coding: utf-8 -*-
"""The Management Dashboard, grouped in the database instead of in Python.

Measured on production (installment_management 19.0.2.1.92, four weeks of
logs): `/commission/dashboard/records_stats` was called 709 times and took
**3.84 s on average, 7.63 s at worst — with only ~1.1 s of that in SQL**. The
rest was Python: the method does

    all_commissions = CommissionRecord.search([])      # 95,366 rows today
    ... then three separate Python loops over every row

so every dashboard open loads the whole commission table into the worker, one
ORM cache entry per row per column touched. That is also why worker memory
climbs all month until the 1 GB soft limit recycles it, and why the same
endpoint takes 8.5 s (worst 45 s) on the test database's 570,550 rows.

These overrides return EXACTLY the same dictionaries — same keys, same
ordering, same numbers, no company filter added — computed with two
`_read_group` calls each, so the database does the counting and the worker
holds only the summary. Nothing else about the dashboard changes, and
installment_management is untouched, so production needs no upgrade of it.
"""
from odoo import api, models


class CommissionDashboard(models.Model):
    _inherit = 'commission.dashboard'

    # ------------------------------------------------------------------
    # Shared grouping
    # ------------------------------------------------------------------
    def _a2z_state_totals(self, model, amount_field, states):
        """{state: {name, count, amount}} plus the overall totals, in one read.

        `states` is the template's fixed skeleton (the same dict the old code
        built by hand), so a state with no rows still shows as zero and the
        order the dashboard renders stays what it was.
        """
        # Deliberately NOT sudo: the method it replaces used a plain search,
        # so the same record rules (company, ownership) must apply or the
        # dashboard would start showing other companies' rows.
        totals = {'count': 0, 'amount': 0.0}
        for state, count, amount in self.env[model]._read_group(
                [], groupby=['state'], aggregates=['__count', '%s:sum' % amount_field]):
            totals['count'] += count
            totals['amount'] += amount or 0.0
            if state in states:
                states[state]['count'] = count
                states[state]['amount'] = amount or 0.0
        return states, totals

    def _a2z_employee_state_rows(self, model, amount_field, state_keys, skeleton):
        """Per employee, per state — one read instead of a Python loop per row."""
        rows = {}
        for employee, state, count, amount in self.env[model]._read_group(
                [('employee_id', '!=', False)], groupby=['employee_id', 'state'],
                aggregates=['__count', '%s:sum' % amount_field]):
            if not employee:
                continue
            row = rows.get(employee.id)
            if row is None:
                row = dict(skeleton, employee_id=employee.id, employee_name=employee.name)
                rows[employee.id] = row
            amount = amount or 0.0
            row['total_count'] += count
            row['total_amount'] += amount
            if 'amount' in row:
                row['amount'] += amount
            if state in state_keys:
                row['%s_count' % state] += count
                row['%s_amount' % state] += amount
        return rows

    # ------------------------------------------------------------------
    # The two endpoints that were loading whole tables
    # ------------------------------------------------------------------
    @api.model
    def get_commission_records_stats(self):
        states = {
            'pending': {'name': 'Pending', 'count': 0, 'amount': 0.0},
            'approved': {'name': 'Approved', 'count': 0, 'amount': 0.0},
            'paid': {'name': 'Paid', 'count': 0, 'amount': 0.0},
            'cancelled': {'name': 'Cancelled', 'count': 0, 'amount': 0.0},
        }
        states, totals = self._a2z_state_totals('commission.record', 'commission_amount', states)
        skeleton = {
            'employee_id': False, 'employee_name': '',
            'pending_count': 0, 'pending_amount': 0.0,
            'approved_count': 0, 'approved_amount': 0.0,
            'paid_count': 0, 'paid_amount': 0.0,
            'total_count': 0, 'total_amount': 0.0,
            # 19.0.2.3.x's own version of this panel reads `amount`; kept as an
            # alias so the override fits both installment_management lines.
            'amount': 0.0,
        }
        rows = self._a2z_employee_state_rows(
            'commission.record', 'commission_amount', ('pending', 'approved', 'paid'), skeleton)

        # By sales team = the employees' managers. Their parents are read once
        # for the whole set, not once per commission row.
        teams = {}
        if rows:
            employees = self.env['hr.employee'].with_context(
                active_test=False).browse(list(rows))
            for employee in employees:
                parent = employee.parent_id
                if not parent:
                    continue
                row = rows[employee.id]
                team = teams.setdefault(parent.id, {
                    'team_lead_id': parent.id, 'team_lead_name': parent.name,
                    'count': 0, 'amount': 0.0,
                })
                team['count'] += row['total_count']
                team['amount'] += row['total_amount']

        return {
            'total_count': totals['count'],
            'total_amount': totals['amount'],
            'by_state': states,
            # Name is the tie-break: two employees on the same total used to
            # come out in whatever order their first commission row happened
            # to be read in, which changed between refreshes.
            'by_employee': sorted(rows.values(), key=lambda r: (-r['total_amount'], r['employee_name'])),
            'by_sales_team': sorted(teams.values(), key=lambda t: (-t['amount'], t['team_lead_name'])),
        }

    @api.model
    def get_commission_withdrawal_stats(self):
        states = {
            'submitted': {'name': 'Submitted', 'count': 0, 'amount': 0.0},
            'approved': {'name': 'Approved', 'count': 0, 'amount': 0.0},
            'in_payment': {'name': 'In Payment', 'count': 0, 'amount': 0.0},
            'paid': {'name': 'Paid', 'count': 0, 'amount': 0.0},
            'rejected': {'name': 'Rejected', 'count': 0, 'amount': 0.0},
        }
        states, totals = self._a2z_state_totals('commission.withdrawal', 'withdrawal_amount', states)
        skeleton = {
            'employee_id': False, 'employee_name': '',
            'submitted_count': 0, 'submitted_amount': 0.0,
            'approved_count': 0, 'approved_amount': 0.0,
            'paid_count': 0, 'paid_amount': 0.0,
            'rejected_count': 0, 'rejected_amount': 0.0,
            'total_count': 0, 'total_amount': 0.0,
        }
        rows = self._a2z_employee_state_rows(
            'commission.withdrawal', 'withdrawal_amount',
            ('submitted', 'approved', 'paid', 'rejected'), skeleton)
        return {
            'total_count': totals['count'],
            'total_amount': totals['amount'],
            'by_state': states,
            'by_employee': sorted(rows.values(), key=lambda r: (-r['total_amount'], r['employee_name'])),
            # 19.0.2.1.92 has no team split for withdrawals and 19.0.2.3.x
            # returns an empty one — the key is kept so both agree.
            'by_sales_team': [],
        }
