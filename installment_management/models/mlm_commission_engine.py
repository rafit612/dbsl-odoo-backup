# -*- coding: utf-8 -*-
"""MLM commission cascade engine.

Generates commission.record rows by walking the upline of an employee, applying
the designation.commission.rule rate per cascade level. Used by:

- Sale flow (booking / down / installment / construction / registration / etc.)
- Investment flow (referral, royalty)

Commission rates are looked up dynamically from ``designation.commission.line``
records keyed by payment-type code on ``installment.payment.type``.

Default upline traversal is the direct manager chain (employee.parent_id), capped
at the configured max depth (``installment_management.max_hierarchy_levels``).
"""

import logging

from odoo import _, api, fields, models

_logger = logging.getLogger(__name__)


class MlmCommissionEngine(models.AbstractModel):
    _name = 'mlm.commission.engine'
    _description = 'MLM Commission Cascade Engine'

    # ==================== UPLINE WALKING ====================

    def _get_upline(self, employee, max_levels=None):
        """Return [(level, employee)] starting at level 0 (the salesperson) walking up.

        ``max_levels`` of 0 (the default) means unlimited — traverse to the top of
        the hierarchy. The ``seen`` set is what actually guards against infinite
        loops on cyclic ``parent_id`` data, so the traversal is safe without an
        artificial depth cap.
        """
        if not employee:
            return []
        if max_levels is None:
            max_levels = int(self.env['ir.config_parameter'].sudo().get_param(
                'installment_management.max_hierarchy_levels', '0'))
        chain = []
        seen = set()
        current = employee
        level = 0
        while current and current.id not in seen and (not max_levels or level < max_levels):
            chain.append((level, current))
            seen.add(current.id)
            current = current.parent_id
            level += 1
        return chain

    def _designation_for(self, employee):
        """Resolve an employee's designation (== Job Position)."""
        return employee.job_id or self.env['hr.job'].browse()

    # ==================== DYNAMIC RATE RESOLUTION ====================

    def _compute_stream_amount(self, rule, payment_type_code, base_amount,
                               product=None, plan_project=None):
        """Compute commission amount from a rule + payment-type code."""
        line = rule.get_commission_line(payment_type_code, product=product,
                                        plan_project=plan_project)
        if line:
            return line.compute_amount(base_amount)
        return 0.0

    # ==================== SALE-SIDE CASCADE ====================

    def cascade_for_sale(self, plan, payment_type_code, base_amount, schedule=None):
        """Generate commission rows for a sale-side payment.

        :param plan: installment.plan record
        :param payment_type_code: str code from installment.payment.type
                                  e.g. 'BOOK', 'DOWN', 'INSTALL',
                                  'CONST_DEMAR', 'REG_FEE', etc.
        :param base_amount: the gross payment amount
        :param schedule: installment.schedule record (optional, for monthly installments)
        """
        plan.ensure_one()
        if not plan.employee_id or not plan.partner_id:
            return self.env['commission.record']

        # If the plan has a frozen commission structure (captured at sale time),
        # pay from it — so promotions/transfers after the sale never change this
        # plan's payout. Plans created before this feature have no snapshot and
        # fall through to the live computation below.
        if plan.commission_structure_ids:
            return self._cascade_from_snapshot(plan, payment_type_code, base_amount, schedule)

        Rule = self.env['designation.commission.rule']
        Commission = self.env['commission.record']
        created = self.env['commission.record']

        # Resolve the plan's primary product for scope-specific line lookup
        product = plan.product_line_ids[:1].product_id if plan.product_line_ids else None

        for level, employee in self._get_upline(plan.employee_id):
            designation = self._designation_for(employee)
            if not designation:
                continue
            rule = Rule.find_rule(designation, plan.project_id)
            if not rule:
                continue

            is_direct = (level == 0)
            plan_project = plan.project_id or None
            amount = self._compute_stream_amount(
                rule, payment_type_code, base_amount,
                product=product, plan_project=plan_project,
            )
            if not amount:
                continue

            line = rule.get_commission_line(payment_type_code, product=product,
                                            plan_project=plan_project)
            commission_rate = line.rate if line and line.rate_type == 'percent' else 0.0

            vals = {
                'employee_id': employee.id,
                'partner_id': plan.partner_id.id,
                'installment_plan_id': plan.id,
                'sale_order_id': plan.sale_order_id.id if plan.sale_order_id else False,
                'installment_schedule_id': schedule.id if schedule else False,
                'project_id': plan.project_id.id if plan.project_id else False,
                'commission_amount': amount,
                'commission_type': 'direct' if is_direct else 'hierarchy',
                'commission_rate': commission_rate,
                'base_amount': base_amount or 0.0,
                'is_direct_sale': is_direct,
                'hierarchy_level': level,
                'stream_type': self._payment_code_to_stream(payment_type_code),
                'cascade_level': level,
                'designation_level': designation.id,
                'company_id': plan.company_id.id,
                'currency_id': plan.currency_id.id,
                'state': 'pending',
            }
            created |= Commission.create(vals)
        return created

    def _cascade_from_snapshot(self, plan, payment_type_code, base_amount, schedule=None):
        """Generate commission rows from the plan's FROZEN structure (snapshot
        captured at sale time). Same output shape as the live cascade, but the
        employees, designations and rates are the ones that applied when sold."""
        Commission = self.env['commission.record']
        created = Commission
        rows = plan.commission_structure_ids.filtered(
            lambda s: s.payment_type_id.code == payment_type_code
        ).sorted('cascade_level')
        for row in rows:
            amount = row.compute_amount(base_amount)
            if not amount:
                continue
            is_direct = (row.cascade_level == 0)
            commission_rate = row.rate if row.rate_type == 'percent' else 0.0
            created |= Commission.create({
                'employee_id': row.employee_id.id,
                'partner_id': plan.partner_id.id,
                'installment_plan_id': plan.id,
                'sale_order_id': plan.sale_order_id.id if plan.sale_order_id else False,
                'installment_schedule_id': schedule.id if schedule else False,
                'project_id': plan.project_id.id if plan.project_id else False,
                'commission_amount': amount,
                'commission_type': 'direct' if is_direct else 'hierarchy',
                'commission_rate': commission_rate,
                'base_amount': base_amount or 0.0,
                'is_direct_sale': is_direct,
                'hierarchy_level': row.cascade_level,
                'stream_type': self._payment_code_to_stream(payment_type_code),
                'cascade_level': row.cascade_level,
                'designation_level': row.designation_id.id,
                'company_id': plan.company_id.id,
                'currency_id': plan.currency_id.id,
                'state': 'pending',
            })
        return created

    @staticmethod
    def _payment_code_to_stream(code):
        """Map a payment-type code to the commission.record stream_type selection.

        New payment types that don't have a dedicated stream_type fall back
        to 'legacy' which is a catch-all.
        """
        mapping = {
            'BOOK': 'booking',
            'DOWN': 'down',
            'INSTALL': 'installment',
            'REFERRAL': 'referral',
            'ROYALTY': 'royalty',
        }
        return mapping.get(code, 'legacy')

    # ==================== INVESTMENT-SIDE CASCADE ====================

    def cascade_for_investment(self, investment_record):
        """Referral commission: paid once on investment confirm."""
        investment_record.ensure_one()
        Rule = self.env['designation.commission.rule']
        Commission = self.env['commission.record']
        created = Commission

        for level, employee in self._get_upline(investment_record.referrer_employee_id):
            designation = self._designation_for(employee)
            rule = Rule.find_rule(designation, investment_record.project_id)
            if not rule:
                continue
            amount = self._compute_stream_amount(rule, 'REFERRAL', investment_record.amount)
            if not amount:
                continue

            line = rule.get_commission_line('REFERRAL')
            commission_rate = line.rate if line and line.rate_type == 'percent' else 0.0

            created |= Commission.create({
                'employee_id': employee.id,
                'partner_id': investment_record.partner_id.id,
                'investment_record_id': investment_record.id,
                'project_id': investment_record.project_id.id,
                'commission_amount': amount,
                'commission_type': 'direct' if level == 0 else 'hierarchy',
                'commission_rate': commission_rate,
                'base_amount': investment_record.amount or 0.0,
                'is_direct_sale': level == 0,
                'hierarchy_level': level,
                'stream_type': 'referral',
                'cascade_level': level,
                'designation_level': designation.id,
                'company_id': investment_record.company_id.id,
                'currency_id': investment_record.currency_id.id,
                'state': 'pending',
            })
        return created

    def distribute_royalty(self, royalty_line):
        """For a royalty line that just matured:
        - Investor share → commission.record(type=royalty, partner-payee).
        - Staff share → cascade_percent applied to upline of the referrer.
        """
        royalty_line.ensure_one()
        record = royalty_line.record_id
        config = self.env['royalty.config'].search([('project_id', '=', record.project_id.id)], limit=1)
        Commission = self.env['commission.record']
        created = Commission

        # Investor share: keep this as a partner-payee royalty record. Do not
        # force it onto the referrer/first employee, otherwise employee
        # commission balances and withdrawal analytics become inflated.
        #
        # ``expected_amount`` IS the investor's payout — it is what the
        # schedule, the record totals, the portal, and the withdrawal payment
        # all show/pay. Splitting it here (old behaviour) made the investor
        # receive less than every investor-facing number promised. The staff
        # hierarchy share is therefore computed ON TOP of the investor amount,
        # preserving the configured investor:staff ratio (e.g. 16:13).
        investor_amount = royalty_line.expected_amount

        if investor_amount:
            created |= Commission.create({
                'employee_id': False,
                'partner_id': record.partner_id.id,
                'investment_record_id': record.id,
                'royalty_line_id': royalty_line.id,
                'project_id': record.project_id.id,
                'commission_amount': investor_amount,
                'commission_type': 'direct',
                'commission_rate': 0.0,
                'base_amount': royalty_line.expected_amount or 0.0,
                'is_direct_sale': False,
                'hierarchy_level': 0,
                'stream_type': 'royalty',
                'cascade_level': 0,
                'company_id': record.company_id.id,
                'currency_id': record.currency_id.id,
                'state': 'pending',
            })

        # Staff hierarchy share — cascade upline of the referrer.
        #
        # Legacy contracts (no product) size the staff pool by the configured
        # investor:staff ratio applied to the investor payout, so a 16/13
        # config still yields the historical 29% total cost. Product-based
        # contracts define their royalty entirely on the product/project rule
        # (royalty_percent is the investor's percent); royalty.config must not
        # silently change their economics, so the staff pool there is an
        # explicit company cost derived the same way ONLY when a config
        # exists for the project.
        staff_amount_pool = 0.0
        if config and config.staff_share_percent and record.referrer_employee_id:
            if config.investor_share_percent:
                staff_amount_pool = investor_amount * (
                    config.staff_share_percent / config.investor_share_percent
                )
            else:
                staff_amount_pool = investor_amount * (config.staff_share_percent / 100.0)
        if staff_amount_pool:
            Rule = self.env['designation.commission.rule']
            for level, employee in self._get_upline(record.referrer_employee_id):
                designation = self._designation_for(employee)
                rule = Rule.find_rule(designation, record.project_id)
                if not rule:
                    continue
                amount = self._compute_stream_amount(rule, 'ROYALTY', staff_amount_pool)
                if not amount:
                    continue

                line = rule.get_commission_line('ROYALTY')
                commission_rate = line.rate if line and line.rate_type == 'percent' else 0.0

                created |= Commission.create({
                    'employee_id': employee.id,
                    'partner_id': record.partner_id.id,
                    'investment_record_id': record.id,
                    'royalty_line_id': royalty_line.id,
                    'project_id': record.project_id.id,
                    'commission_amount': amount,
                    'commission_type': 'direct' if level == 0 else 'hierarchy',
                    'commission_rate': commission_rate,
                    'base_amount': royalty_line.expected_amount or 0.0,
                    'is_direct_sale': False,
                    'hierarchy_level': level,
                    'stream_type': 'royalty',
                    'cascade_level': level,
                    'designation_level': designation.id,
                    'company_id': record.company_id.id,
                    'currency_id': record.currency_id.id,
                    'state': 'pending',
                })

        royalty_line.write({'state': 'due'})
        return created
