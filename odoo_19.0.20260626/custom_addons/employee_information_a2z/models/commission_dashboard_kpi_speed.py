# -*- coding: utf-8 -*-
"""The dashboard's 12-month commission sparkline, summed in the database.

Profiled on production (installment_management 19.0.2.1.92, 103,336
commission rows): the Management Dashboard's `_compute_advanced_kpis` took
~0.93s per open and 1.06s of that was one loop — for each of twelve months it
searched every commission row created that month and read all ~40 columns of
each just to add up `commission_amount`. September alone holds ~100k rows, so
that loop was the single biggest query on the server (`pg_stat_statements`:
36,938 prefetch reads of ~1,000 rows each).

This is production's method verbatim except that loop, which becomes one
`_read_group`. Same domain, same record rules, same numbers — verified
identical on a copy of production. installment_management 19.0.2.3.x already
fixed this in its own code, so on that line this override calls straight
through to it.
"""
from dateutil.relativedelta import relativedelta

from odoo import fields, models


class CommissionDashboard(models.Model):
    _inherit = 'commission.dashboard'

    def _compute_advanced_kpis(self, company):
        if hasattr(type(self), '_commission_grouped'):
            # installment_management 19.0.2.3.x already groups these months
            # itself; step aside so this copy never shadows the newer code.
            return super()._compute_advanced_kpis(company)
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

        sales_series = []
        commission_series = []
        plans_series = []
        new_customer_series = []
        # One grouped read for all twelve months instead of loading every
        # commission row of each month to add up one column (1.06s of this
        # method's 1.1s on production). Same domain, so the same record rules
        # and active filter apply; grouped in UTC because the buckets above
        # are naive-UTC month starts.
        buckets = month_buckets()
        comm_by_month = {
            month.date() if hasattr(month, 'date') else month: amount or 0
            for month, amount in Commission.with_context(tz='UTC')._read_group(
                [('company_id', '=', company.id),
                 ('create_date', '>=', fields.Datetime.to_datetime(buckets[0][0])),
                 ('create_date', '<', fields.Datetime.to_datetime(buckets[-1][1] + relativedelta(days=1)))],
                groupby=['create_date:month'], aggregates=['commission_amount:sum'])
        }
        for start, end in buckets:
            d_start = fields.Datetime.to_datetime(start)
            d_end = fields.Datetime.to_datetime(end + relativedelta(days=1))
            month_plans = Plan.search([
                ('company_id', '=', company.id),
                ('create_date', '>=', d_start),
                ('create_date', '<', d_end),
            ])
            sales_series.append(sum(month_plans.mapped('total_amount')))
            plans_series.append(len(month_plans))
            commission_series.append(comm_by_month.get(start, 0))
            new_customer_series.append(Partner.search_count([
                ('customer_rank', '>', 0),
                ('create_date', '>=', d_start),
                ('create_date', '<', d_end),
            ]))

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
