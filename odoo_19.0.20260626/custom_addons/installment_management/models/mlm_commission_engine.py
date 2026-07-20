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
            'INVEST': 'invest_sale',
            'INVEST_TRAIL': 'invest_renewal',
            'ROYALTY': 'royalty',
        }
        return mapping.get(code, 'legacy')

    # ==================== INVESTMENT-SIDE CASCADE ====================

    def cascade_for_investment(self, investment_record, payment_type_code='INVEST'):
        """One-time designation commission when an investor buys.

        Fired at confirmation (the investor pays the full amount up front).
        Pays from the investment's FROZEN commission structure when one
        exists — so later promotions never change this sale's payout — and
        falls back to the live rules for records without a snapshot.
        """
        investment_record.ensure_one()
        Commission = self.env['commission.record']
        created = Commission

        base_amount = investment_record.amount or 0.0
        if investment_record.commission_structure_ids:
            rows = investment_record.commission_structure_ids.filtered(
                lambda s: s.payment_type_id.code == payment_type_code
            ).sorted('cascade_level')
            for row in rows:
                amount = row.compute_amount(base_amount)
                if not amount:
                    continue
                created |= Commission.create(self._investment_commission_vals(
                    investment_record,
                    employee=row.employee_id,
                    designation=row.designation_id,
                    level=row.cascade_level,
                    amount=amount,
                    rate=row.rate if row.rate_type == 'percent' else 0.0,
                    base_amount=base_amount,
                    stream=self._payment_code_to_stream(payment_type_code),
                ))
            return created

        Rule = self.env['designation.commission.rule']
        for level, employee in self._get_upline(investment_record.referrer_employee_id):
            designation = self._designation_for(employee)
            rule = Rule.find_rule(designation, investment_record.project_id)
            if not rule:
                continue
            amount = self._compute_stream_amount(rule, payment_type_code, base_amount)
            if not amount:
                continue
            line = rule.get_commission_line(payment_type_code)
            created |= Commission.create(self._investment_commission_vals(
                investment_record,
                employee=employee,
                designation=designation,
                level=level,
                amount=amount,
                rate=line.rate if line and line.rate_type == 'percent' else 0.0,
                base_amount=base_amount,
                stream=self._payment_code_to_stream(payment_type_code),
            ))
        return created

    def _investment_commission_vals(self, record, employee, designation, level,
                                    amount, rate, base_amount, stream,
                                    royalty_line=False):
        return {
            'employee_id': employee.id,
            'partner_id': record.partner_id.id,
            'investment_record_id': record.id,
            'royalty_line_id': royalty_line.id if royalty_line else False,
            'project_id': record.project_id.id,
            'commission_amount': amount,
            'commission_type': 'direct' if level == 0 else 'hierarchy',
            'commission_rate': rate,
            'base_amount': base_amount or 0.0,
            'is_direct_sale': level == 0,
            'hierarchy_level': level,
            'stream_type': stream,
            'cascade_level': level,
            'designation_level': designation.id if designation else False,
            'company_id': record.company_id.id,
            'currency_id': record.currency_id.id,
            'state': 'pending',
        }

    # ==================== IN-CHARGE POOL ====================

    def distribute_incharge_pool(self, pool_amount, incharge_lines, vals_base,
                                 renewal_line=None):
        """Split an in-charge pool among the record's in-charge lines.

        Every line gets share% of the pool; the last line absorbs the rounding
        remainder so the payouts always sum to the exact pool. ``vals_base``
        carries the source linkage (investment/plan/partner/company/currency).
        """
        Commission = self.env['commission.record']
        created = Commission
        lines = incharge_lines.sorted(lambda l: (l.sequence, l.id))
        if not lines or pool_amount <= 0:
            return created
        currency = self.env['res.currency'].browse(vals_base.get('currency_id'))
        remaining = pool_amount
        for index, line in enumerate(lines):
            if index == len(lines) - 1:
                amount = currency.round(remaining) if currency else remaining
            else:
                amount = currency.round(pool_amount * line.share_percent / 100.0) \
                    if currency else pool_amount * line.share_percent / 100.0
                remaining -= amount
            if amount <= 0:
                continue
            vals = dict(vals_base,
                        employee_id=line.employee_id.id,
                        commission_amount=amount,
                        commission_type='incharge',
                        commission_rate=line.share_percent,
                        base_amount=pool_amount,
                        is_direct_sale=False,
                        hierarchy_level=0,
                        cascade_level=0,
                        stream_type='incharge',
                        designation_level=line.employee_id.job_id.id or False,
                        state='pending')
            if renewal_line is not None:
                vals['renewal_line_id'] = renewal_line.id
            created |= Commission.create(vals)
        return created

    # ==================== SPECIAL BONUS (SB) POOL ====================

    def distribute_sb_pool(self, pool_amount, sb_lines, vals_base,
                           renewal_line=None):
        """Split a Special Bonus pool among the record's SB recipient lines.

        Unlike in-charge, SB shares may total LESS than 100 — each line gets
        share% of the pool and any undistributed remainder is NOT forced onto a
        line (the caller routes it to the company). Returns the created
        commission records. The last DISTRIBUTED line absorbs only the rounding
        of the distributed portion, never the deliberately-undistributed part.
        """
        Commission = self.env['commission.record']
        created = Commission
        lines = sb_lines.sorted(lambda l: (l.sequence, l.id))
        if not lines or pool_amount <= 0:
            return created
        currency = self.env['res.currency'].browse(vals_base.get('currency_id'))
        total_share = sum(lines.mapped('share_percent'))
        distributed_target = pool_amount * min(total_share, 100.0) / 100.0
        distributed_target = currency.round(distributed_target) if currency else distributed_target
        running = 0.0
        last_index = len(lines) - 1
        for index, line in enumerate(lines):
            if index == last_index:
                amount = currency.round(distributed_target - running) if currency \
                    else distributed_target - running
            else:
                amount = currency.round(pool_amount * line.share_percent / 100.0) \
                    if currency else pool_amount * line.share_percent / 100.0
                running += amount
            if amount <= 0:
                continue
            vals = dict(vals_base,
                        employee_id=line.employee_id.id,
                        commission_amount=amount,
                        commission_type='sb_bonus',
                        commission_rate=line.share_percent,
                        base_amount=pool_amount,
                        is_direct_sale=False,
                        hierarchy_level=0,
                        cascade_level=0,
                        stream_type='special_bonus',
                        designation_level=line.employee_id.job_id.id or False,
                        state='pending')
            if renewal_line is not None:
                vals['renewal_line_id'] = renewal_line.id
            created |= Commission.create(vals)
        return created

    def distribute_renewal(self, renewal_line):
        """Pay the yearly Renewal Commission for a matured schedule line.

        Base is always the FULL investment amount. Rates come from the
        investment's frozen commission snapshot. New contracts carry one
        Year-2-onward row that repeats through maturity; legacy contracts keep
        their exact frozen year rows. A live-rule fallback exists only for
        records confirmed before snapshot support.
        """
        renewal_line.ensure_one()
        record = renewal_line.record_id
        Commission = self.env['commission.record']
        created = Commission
        base_amount = renewal_line.base_amount or record.amount

        # Legacy confirmed contracts may have one exact frozen row per
        # year. New contracts have one Year-2 row with repeat_from_year=True.
        # Exact legacy rows win, preserving their original paid-as-sold terms;
        # otherwise the static Year-2-onward snapshot repeats through maturity.
        all_frozen_renewal_rows = record.commission_structure_ids.filtered(
            lambda s: s.payment_type_id.code == 'INVEST_TRAIL'
        )
        exact_rows = all_frozen_renewal_rows.filtered(
            lambda s: not s.repeat_from_year
            and s.year_number == renewal_line.year_number
        )
        if exact_rows:
            snapshot_rows = exact_rows.sorted('cascade_level')
        else:
            snapshot_rows = all_frozen_renewal_rows.filtered(
                lambda s: s.repeat_from_year
                and s.year_number <= renewal_line.year_number
            ).sorted('cascade_level')
        if snapshot_rows:
            for row in snapshot_rows:
                amount = row.compute_amount(base_amount)
                if not amount:
                    continue
                vals = self._investment_commission_vals(
                    record,
                    employee=row.employee_id,
                    designation=row.designation_id,
                    level=row.cascade_level,
                    amount=amount,
                    rate=row.rate if row.rate_type == 'percent' else 0.0,
                    base_amount=base_amount,
                    stream='invest_renewal',
                )
                vals['renewal_line_id'] = renewal_line.id
                created |= Commission.create(vals)
        elif not all_frozen_renewal_rows:
            # Only pre-snapshot contracts may fall back to live rules. A
            # legacy frozen contract with no exact row for this year means the
            # promised rate was zero for that year; do not reinterpret it using
            # the newly configured repeating rate.
            Rule = self.env['designation.commission.rule']
            for level, employee in self._get_upline(record.referrer_employee_id):
                designation = self._designation_for(employee)
                rule = Rule.find_rule(designation, record.project_id)
                if not rule:
                    continue
                line = rule.get_commission_line(
                    'INVEST', product=record.product_id or None,
                    plan_project=record.project_id or None,
                )
                legacy_trail = False
                if not line:
                    legacy_trail = rule.get_commission_line(
                        'INVEST_TRAIL', product=record.product_id or None,
                        plan_project=record.project_id or None,
                    )
                    line = legacy_trail
                if not line:
                    continue
                # Pre-snapshot legacy contracts can still have the old
                # exact-year table. Preserve that historical behaviour when
                # possible; newly confirmed contracts never reach this branch
                # because they carry a frozen repeating snapshot.
                if legacy_trail and line.year_rate_ids:
                    legacy_row = line.year_rate_ids.filtered(
                        lambda row: row.year_number == renewal_line.year_number
                    )[:1]
                    amount = base_amount * (legacy_row.rate or 0.0) / 100.0 if legacy_row else 0.0
                    applied_rate = legacy_row.rate if legacy_row else 0.0
                else:
                    amount = line.get_renewal_amount(base_amount)
                    applied_rate = line.get_year_rate(renewal_line.year_number)
                if not amount:
                    continue
                vals = self._investment_commission_vals(
                    record,
                    employee=employee,
                    designation=designation,
                    level=level,
                    amount=amount,
                    rate=applied_rate,
                    base_amount=base_amount,
                    stream='invest_renewal',
                )
                vals['renewal_line_id'] = renewal_line.id
                created |= Commission.create(vals)

        # In-charge renewal: FROZEN rate/pool base captured on the line at
        # confirmation, split among the record's in-charge lines.
        incharge_created = Commission
        if renewal_line.incharge_rate and record.incharge_line_ids:
            incharge_pool = record.currency_id.round(
                (renewal_line.incharge_pool_base or 0.0) * renewal_line.incharge_rate / 100.0
            )
            incharge_created = self.distribute_incharge_pool(
                incharge_pool, record.incharge_line_ids, {
                    'partner_id': record.partner_id.id,
                    'investment_record_id': record.id,
                    'project_id': record.project_id.id,
                    'company_id': record.company_id.id,
                    'currency_id': record.currency_id.id,
                }, renewal_line=renewal_line)
            created |= incharge_created

        # Special Bonus renewal: FROZEN rate/pool base captured on the line at
        # confirmation, split among the record's SB recipient lines. Any
        # undistributed part of the pool stays with the company (recorded by
        # the SB remainder backfill at funding).
        if renewal_line.sb_rate and record.sb_line_ids:
            sb_pool = record.currency_id.round(
                (renewal_line.sb_pool_base or 0.0) * renewal_line.sb_rate / 100.0
            )
            sb_created = self.distribute_sb_pool(
                sb_pool, record.sb_line_ids, {
                    'partner_id': record.partner_id.id,
                    'investment_record_id': record.id,
                    'project_id': record.project_id.id,
                    'company_id': record.company_id.id,
                    'currency_id': record.currency_id.id,
                }, renewal_line=renewal_line)
            created |= sb_created

        self._record_renewal_company_saving(renewal_line, created)

        renewal_line.write({'state': 'due'})
        if created:
            record.message_post(body=_(
                'Renewal commission for year %(year)s distributed: %(count)d record(s), total %(total).2f.'
            ) % {
                'year': renewal_line.year_number,
                'count': len(created),
                'total': sum(created.mapped('commission_amount')),
            })
        return created

    def _record_renewal_company_saving(self, renewal_line, created_commissions):
        """Renewal years may pay less than year 1 under the static
        Year-2-onward designation and in-charge structures. The saved difference stays with the company —
        record it on the Amount Splits page as a company-amount addition with
        a full note so the admin (and the books) can see where it came from.
        No journal entry is made: no money moves, the company simply pays out
        less commission that year.
        """
        record = renewal_line.record_id
        initial = self.env['investment.amount.split'].sudo().search([
            ('investment_record_id', '=', record.id),
            ('split_type', '=', 'initial'),
        ], limit=1)
        if not initial:
            return
        designation_paid = record.currency_id.round(sum(
            created_commissions.filtered(
                lambda commission: commission.stream_type == 'invest_renewal'
            ).mapped('commission_amount')
        ))
        incharge_paid = record.currency_id.round(sum(
            created_commissions.filtered(
                lambda commission: commission.stream_type == 'incharge'
            ).mapped('commission_amount')
        ))
        designation_saved = record.currency_id.round(
            (initial.commission_amount or 0.0) - designation_paid
        )
        incharge_saved = record.currency_id.round(
            (initial.incharge_amount or 0.0) - incharge_paid
        )
        saved = record.currency_id.round(designation_saved + incharge_saved)
        if saved <= 0:
            return
        note = _(
            'Renewal year %(year)s of %(record)s uses the frozen Year-2-onward structure. '
            'Designation: Year-1 pool %(comm_pool).2f, paid %(comm_paid).2f, retained '
            '%(comm_saved).2f. In-charge: Year-1 pool %(inch_pool).2f, paid '
            '%(inch_paid).2f, retained %(inch_saved).2f. Total %(saved).2f stays with '
            'the company. No journal entry is created because this is an avoided '
            'commission expense, not new cash received.'
        ) % {
            'year': renewal_line.year_number,
            'record': record.display_name,
            'comm_pool': initial.commission_amount,
            'comm_paid': designation_paid,
            'comm_saved': designation_saved,
            'inch_pool': initial.incharge_amount,
            'inch_paid': incharge_paid,
            'inch_saved': incharge_saved,
            'saved': saved,
        }
        adjustment = self.env['investment.amount.split']._create_renewal_adjustment(
            renewal_line,
            saved,
            note,
            designation_paid=designation_paid,
            incharge_paid=incharge_paid,
            designation_saved=designation_saved,
            incharge_saved=incharge_saved,
        )
        if adjustment:
            record.message_post(body=note)

    def distribute_royalty(self, royalty_line):
        """For a royalty line that just matured:
        - Investor share → commission.record(type=royalty, partner-payee).
        - Staff share → cascade_percent applied to upline of the referrer.
        """
        royalty_line.ensure_one()
        record = royalty_line.record_id
        config = self.env['royalty.config'].search([('project_id', '=', record.project_id.id)], limit=1)
        Commission = self.env['commission.record']
        existing = Commission.search([
            ('royalty_line_id', '=', royalty_line.id),
            ('state', '!=', 'cancelled'),
        ])
        if existing:
            return existing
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
                'commission_type': 'investor_royalty',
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
            # Paid as sold: use the frozen structure captured at confirmation
            # when it exists, so a later promotion never changes the staff
            # payout of a royalty cycle on an already-sold investment.
            snapshot_rows = record.commission_structure_ids.filtered(
                lambda s: s.payment_type_id.code == 'ROYALTY'
            ).sorted('cascade_level')
            if snapshot_rows:
                for row in snapshot_rows:
                    amount = row.compute_amount(staff_amount_pool)
                    if not amount:
                        continue
                    vals = self._investment_commission_vals(
                        record,
                        employee=row.employee_id,
                        designation=row.designation_id,
                        level=row.cascade_level,
                        amount=amount,
                        rate=row.rate if row.rate_type == 'percent' else 0.0,
                        base_amount=royalty_line.expected_amount,
                        stream='royalty',
                        royalty_line=royalty_line,
                    )
                    vals['is_direct_sale'] = False
                    created |= Commission.create(vals)
            else:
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
                    vals = self._investment_commission_vals(
                        record,
                        employee=employee,
                        designation=designation,
                        level=level,
                        amount=amount,
                        rate=line.rate if line and line.rate_type == 'percent' else 0.0,
                        base_amount=royalty_line.expected_amount,
                        stream='royalty',
                        royalty_line=royalty_line,
                    )
                    vals['is_direct_sale'] = False
                    created |= Commission.create(vals)

        if royalty_line.state != 'paid':
            royalty_line.write({'state': 'due'})
        return created
