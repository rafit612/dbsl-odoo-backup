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

from .precision_utils import rate_round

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
        # sudo(): the commission cascade must run for whoever triggers the
        # sale, and walking the referral upline reads hr.employee.parent_id /
        # job_id. In Odoo 19 job_id resolves through hr.employee.version_id,
        # which a user without HR rights cannot read — so an investment-only
        # salesman confirming their own sale hit
        # "You do not have enough rights to access the field version_id on
        # Employee". This is internal calculation, not data shown to the
        # user: only the resulting commission.record rows are exposed, and
        # those are governed by their own ACLs and record rules.
        employee = employee.sudo()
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

    # ==================== NEAREST-WINS + RANK-INVERSION RESOLUTION ====================
    # Single source of truth for "who actually wins their own designation slot
    # in this chain" — used by SB eligibility, the frozen commission
    # snapshot, and the renewal-pool guard, so all three always agree.
    #
    # Two independent reasons an upline employee is SKIPPED (never wins their
    # own slot, becomes SB-eligible instead of normal commission):
    #
    # 1. Duplicate: a nearer employee already won this exact designation
    #    (the original SB rule — two "Deputy Director"s in a row, only the
    #    nearer one is paid normally).
    #
    # 2. Rank inversion (v19.0.2.1.21): this employee's OWN hierarchy_level
    #    is more junior (a HIGHER number) than the hierarchy_level of the
    #    person immediately below them in this chain — e.g. an "Assistant
    #    Director" (level 9) who is the actual upline/manager of a "Deputy
    #    Director" (level 7) team, even though by the numbers Deputy
    #    Director should outrank Assistant Director. Their title doesn't
    #    reflect real seniority over the person they're managing here, so
    #    they don't win the normal commission the usual way — they become
    #    SB-eligible instead, and their designation is freed up (never
    #    added to ``seen_designations``) so hierarchy-level-gap bridging can
    #    fold it onto whoever the legitimate, properly-ranked senior winner
    #    turns out to be further down the chain. This is what makes it safe:
    #    the money isn't paid twice — it comes out of the SEPARATE Special
    #    Bonus pool (carved from Company) for the inverted person, while the
    #    Commission % pool's share for that designation goes to the bridge.

    def resolve_designation_winners(self, chain, project):
        """Walk an upline ``chain`` (``[(level, employee)]``, as returned by
        ``_get_upline``) and resolve, for every employee with an applicable
        commission rule, whether they WIN their own designation slot or are
        SKIPPED (SB-eligible).

        Only the NEAREST occurrence of a designation in the chain ever
        decides its fate. If that nearest occurrence wins, every farther
        occurrence is a plain duplicate (SB-eligible). If the nearest
        occurrence is itself skipped — duplicate or rank-inversion — the
        designation is NOT handed off to a farther occurrence to try again;
        every farther occurrence is skipped too (also a duplicate of the
        nearest claimant), and the designation stays out of
        ``seen_designations`` so hierarchy-level-gap bridging (which only
        fires for designations nobody actually won) picks it up and folds
        it onto the nearest real winner below it — never onto someone
        distant up the chain who merely happens to share that title.

        Returns ``(winners, skipped, seen_designations, blocker_by_designation)``:
          - ``winners``: ``[(level, employee, designation, rule)]``, chain order
          - ``skipped``: ``[(level, employee, designation, blocker_employee, reason_type)]``
            — ``blocker_employee`` is the nearest same-designation claimant
            (winner or not) when ``reason_type == 'duplicate'``, or the
            junior report whose level triggered the inversion when
            ``reason_type == 'rank_inversion'``
          - ``seen_designations``: set of designation ids actually WON
          - ``blocker_by_designation``: ``{designation_id: winning_employee}``
        """
        Rule = self.env['designation.commission.rule'].sudo()
        seen_designations = set()
        blocker_by_designation = {}
        first_claim_by_designation = {}
        winners = []
        skipped = []
        prev_employee = None
        for level, employee in chain:
            designation = employee.job_id
            if not designation:
                prev_employee = employee
                continue
            rule = Rule.find_rule(designation, project)
            if not rule:
                prev_employee = employee
                continue
            if designation.id in first_claim_by_designation:
                # A nearer employee already claimed this designation's fate
                # (won it or was skipped trying) — never let a farther one
                # take another shot at winning it.
                skipped.append((level, employee, designation, first_claim_by_designation[designation.id], 'duplicate'))
                prev_employee = employee
                continue
            inverted = bool(
                prev_employee is not None and prev_employee.job_id
                and designation.hierarchy_level and prev_employee.job_id.hierarchy_level
                and designation.hierarchy_level > prev_employee.job_id.hierarchy_level
            )
            first_claim_by_designation[designation.id] = employee
            if inverted:
                skipped.append((level, employee, designation, prev_employee, 'rank_inversion'))
            else:
                seen_designations.add(designation.id)
                blocker_by_designation[designation.id] = employee
                winners.append((level, employee, designation, rule))
            prev_employee = employee
        return winners, skipped, seen_designations, blocker_by_designation

    # ==================== DIRECT-SALE DESIGNATION STACKING ====================
    # When someone senior personally closes a sale (instead of a junior team
    # member under them doing it), the junior designation's slice of the
    # Commission % pool has no one to pay in THIS particular referral chain.
    # Rather than let it go unclaimed, it is folded onto the direct seller —
    # they did that role's job themselves this time.
    #
    # v19.0.2.1.63 — the qualifying set is now RANK-based, not downline-based.
    # It used to require the seller to actually employ somebody holding that
    # designation, which produced a result the owner rejected: a Deputy
    # Director whose only subordinate was an Assistant Director collected
    # DD + AD, while the Marketing Manager rate (the largest one, 5%) went
    # unclaimed and silently stayed with the company purely because he
    # happened to have no MM under him. The business rule is simply "he sold
    # it himself, so every rank below his is his": a DD direct sale pays
    # DD + AD + MM. Whether he employs anyone at that rank is irrelevant —
    # nobody below him did any work on this sale either way.
    #
    # Designations already claimed in the chain (paid, or skipped for Special
    # Bonus) stay out via ``seen_designations``, so nothing is ever paid
    # twice, and a designation with no configured rule is still skipped.

    def _get_downline_designations(self, employee):
        """Unique designations (hr.job) found anywhere in an employee's org
        downline (all subordinates, any depth), excluding the employee's own
        designation."""
        if not employee:
            return self.env['hr.job'].browse()
        own = employee.job_id
        designations = self.env['hr.job']
        seen = set()
        stack = list(employee.child_ids.ids)
        Employee = self.env['hr.employee']
        while stack:
            emp_id = stack.pop()
            if emp_id in seen:
                continue
            seen.add(emp_id)
            emp = Employee.browse(emp_id)
            if emp.job_id and emp.job_id != own:
                designations |= emp.job_id
            stack.extend(emp.child_ids.ids)
        return designations

    def _get_ranks_below(self, employee):
        """Every commission-bearing designation ranked BELOW ``employee``'s own.

        `hr.job.hierarchy_level` ranks the ladder with 1 = most senior, so
        "below" means a strictly greater level. Level 0 means "not on the
        sales ladder" and is excluded, as is any designation with commission
        disabled.

        This is what direct-sale stacking uses. It deliberately does NOT look
        at who the employee actually manages — see the section comment above.
        """
        if not employee or not employee.job_id or not employee.job_id.hierarchy_level:
            return self.env['hr.job'].browse()
        return self.env['hr.job'].sudo().search([
            ('hierarchy_level', '>', employee.job_id.hierarchy_level),
            ('enable_commission', '=', True),
            ('company_id', 'in', [False, employee.company_id.id]),
        ], order='hierarchy_level')

    def _resolve_missing_designation_lines(self, pairs, project, product):
        """For ``[(employee, designation)]`` pairs, resolve each designation's
        applicable commission rule/lines for ``project``/``product``.
        Returns ``[(employee, designation, commission_line)]`` — designations
        with no applicable rule, or no configured line for a payment type,
        are silently omitted (nothing to stack)."""
        Rule = self.env['designation.commission.rule'].sudo()
        result = []
        for employee, designation in pairs:
            rule = Rule.find_rule(designation, project)
            if not rule:
                continue
            codes = set(rule.commission_line_ids.mapped('payment_type_id.code'))
            codes.discard('INVEST_TRAIL')
            for code in codes:
                if not code:
                    continue
                line = rule.get_commission_line(code, product=product, plan_project=project)
                if not line:
                    continue
                result.append((employee, designation, line))
        return result

    def _get_stackable_designation_lines(self, direct_seller, project, product, seen_designations):
        """Return [(designation, commission_line)] for every downline
        designation of ``direct_seller`` that is missing from this sale's
        actual referral chain (not in ``seen_designations``) but has an
        applicable commission rule. Mutates ``seen_designations`` so a
        designation is never stacked twice."""
        if not direct_seller or not direct_seller.job_id:
            return []
        own_level = direct_seller.job_id.hierarchy_level
        if not own_level:
            # level 0 = not part of the sales ladder (e.g. Company Account);
            # there is no "below" to resolve, so never stack.
            return []
        # Per-project switch, ON by default. OFF falls back to the pre-v63
        # behaviour (only ranks the seller actually employs someone at).
        rank_based = True
        if project and 'direct_sale_rank_stacking' in project._fields:
            rank_based = bool(project.direct_sale_rank_stacking)
        candidates = (self._get_ranks_below(direct_seller) if rank_based
                      else self._get_downline_designations(direct_seller))
        pairs = []
        for designation in candidates:
            if designation.id in seen_designations:
                continue
            pairs.append((direct_seller, designation))
            seen_designations.add(designation.id)
        resolved = self._resolve_missing_designation_lines(pairs, project, product)
        return [(designation, line) for _employee, designation, line in resolved]

    # ==================== HIERARCHY LEVEL-GAP STACKING ====================
    # Separate from the downline stacking above: this covers gaps INSIDE the
    # actual referral chain itself. `hr.job.hierarchy_level` ranks every
    # designation (1 = most senior); when two people who are directly linked
    # by parent_id (an immediate manager relationship) have a level gap
    # bigger than 1, the rank(s) numerically between them simply have nobody
    # occupying that exact link in THIS sale's chain — e.g. a Deputy Director
    # (level 4) reporting straight to the Chairman (level 1), skipping
    # whichever designations sit at level 2 and 3. Rather than let those
    # ranks' commission go unclaimed, it is folded onto the senior party who
    # directly bridges the gap (the Chairman here) — on top of their own
    # normal commission. Requires hierarchy_level to resolve a skipped rank
    # to exactly ONE designation; ambiguous (duplicate-level) or unconfigured
    # levels are silently skipped rather than guessed (see hr_job.py's
    # uniqueness check, which is enforced going forward but never
    # retroactively breaks existing data).

    def _get_level_gap_bridges(self, chain, seen_designations, blocker_by_designation):
        """For each consecutive (junior, senior) pair in an upline ``chain``
        (as returned by ``_get_upline``), if the senior party actually won
        their own designation slot (wasn't skipped as an SB duplicate) and
        their hierarchy_level is more than one rank above the junior party's,
        return ``(senior_employee, designation)`` for every rank strictly
        between them that resolves to exactly one designation. Mutates
        ``seen_designations``."""
        Job = self.env['hr.job']
        result = []
        for (_junior_pos, junior), (_senior_pos, senior) in zip(chain, chain[1:]):
            if not senior.job_id or blocker_by_designation.get(senior.job_id.id) != senior:
                continue  # senior wasn't actually paid their own slot — don't extend them further
            if not junior.job_id:
                continue
            junior_level = junior.job_id.hierarchy_level
            senior_level = senior.job_id.hierarchy_level
            if not junior_level or not senior_level or senior_level >= junior_level - 1:
                continue  # adjacent ranks (or 0 = not in the sales hierarchy) — no gap
            for gap_level in range(senior_level + 1, junior_level):
                candidates = Job.search([
                    ('hierarchy_level', '=', gap_level),
                    ('company_id', 'in', [False, senior.company_id.id]),
                ])
                if len(candidates) != 1:
                    continue  # unconfigured or ambiguous (duplicate) level — don't guess
                designation = candidates
                if designation.id in seen_designations:
                    continue
                result.append((senior, designation))
                seen_designations.add(designation.id)
        return result

    def get_level_gap_stacked_lines(self, chain, seen_designations, blocker_by_designation, project, product):
        """Return [(bridging_employee, designation, commission_line)] for
        every hierarchy-level gap found in ``chain`` (see
        ``_get_level_gap_bridges``)."""
        pairs = self._get_level_gap_bridges(chain, seen_designations, blocker_by_designation)
        return self._resolve_missing_designation_lines(pairs, project, product)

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

        Rule = self.env['designation.commission.rule'].sudo()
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
            if not row.employee_id:
                continue  # defensive: plan rows are never diverted (see _snapshot_commission_structure)
            amount = row.compute_amount(base_amount)
            if not amount:
                continue
            is_extra = row.is_extra_commission
            is_direct = (row.cascade_level == 0) and not is_extra
            commission_rate = row.rate if row.rate_type == 'percent' else 0.0
            created |= Commission.create({
                'employee_id': row.employee_id.id,
                'partner_id': plan.partner_id.id,
                'installment_plan_id': plan.id,
                'sale_order_id': plan.sale_order_id.id if plan.sale_order_id else False,
                'installment_schedule_id': schedule.id if schedule else False,
                'project_id': plan.project_id.id if plan.project_id else False,
                'commission_amount': amount,
                'commission_type': 'extra' if is_extra else ('direct' if is_direct else 'hierarchy'),
                'commission_rate': commission_rate,
                'base_amount': base_amount or 0.0,
                'is_direct_sale': is_direct,
                'hierarchy_level': row.cascade_level,
                'stream_type': 'extra_commission' if is_extra else self._payment_code_to_stream(payment_type_code),
                'cascade_level': row.cascade_level,
                'designation_level': row.designation_id.id,
                'extra_commission_source_employee_id': row.source_employee_id.id if is_extra else False,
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
                if not row.employee_id:
                    continue  # diverted to Company/Administration/Agency — handled separately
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
                    is_extra=row.is_extra_commission,
                    extra_source_employee=row.source_employee_id,
                ))
            return created

        Rule = self.env['designation.commission.rule'].sudo()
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
                                    royalty_line=False, is_extra=False,
                                    extra_source_employee=False):
        return {
            'employee_id': employee.id,
            'partner_id': record.partner_id.id,
            'investment_record_id': record.id,
            'royalty_line_id': royalty_line.id if royalty_line else False,
            'project_id': record.project_id.id,
            'commission_amount': amount,
            'commission_type': 'extra' if is_extra else ('direct' if level == 0 else 'hierarchy'),
            'commission_rate': rate,
            'base_amount': base_amount or 0.0,
            'is_direct_sale': level == 0 and not is_extra,
            'hierarchy_level': level,
            'stream_type': 'extra_commission' if is_extra else stream,
            'cascade_level': level,
            'designation_level': designation.id if designation else False,
            'extra_commission_source_employee_id': extra_source_employee.id if (is_extra and extra_source_employee) else False,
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

    def generate_sb_lines(self, candidates, project, renewal=False):
        """Group frozen SB candidates (``investment.sb.candidate`` /
        ``installment.plan.sb.candidate`` recordset) by designation, resolve
        each designation's ``designation.sb.rule`` (Year-1 rate, or the
        renewal rate when ``renewal=True``), and split that designation's
        configured rate EQUALLY among the eligible employees of that
        designation on THIS chain. The last member of each group absorbs the
        rounding remainder so a group's rates always sum exactly to the
        configured rate.

        Returns ``(rows, unresolved_designations)``:
          - ``rows``: ``[{'employee_id', 'designation_id', 'sb_rate', 'sb_rule_id'}]``
          - ``unresolved_designations``: ``hr.job`` recordset of SB-eligible
            designations with no configured rule anywhere (paid 0%) — the
            caller posts a non-blocking chatter note naming them.
        """
        Rule = self.env['designation.sb.rule'].sudo()
        Job = self.env['hr.job']
        groups = {}
        for candidate in candidates:
            groups.setdefault(candidate.designation_id.id, []).append(candidate.employee_id.id)

        rows = []
        unresolved_ids = []
        for designation_id, employee_ids in groups.items():
            designation = Job.browse(designation_id)
            rule = Rule.find_rule(designation, project)
            total_rate = (rule.sb_renewal_rate if renewal else rule.sb_rate) if rule else 0.0
            if not rule or not total_rate:
                unresolved_ids.append(designation_id)
            count = len(employee_ids)
            if not count:
                continue
            # Still freeze a (zero-rate) row per employee even when
            # unresolved — visible/auditable in the recipient list, rather
            # than silently absent, matching the module's "never silently
            # drop a row" convention.
            per_rate = rate_round(self.env, total_rate / count) if total_rate else 0.0
            running = 0.0
            last_index = count - 1
            for index, employee_id in enumerate(employee_ids):
                if index == last_index:
                    rate = rate_round(self.env, total_rate - running) if total_rate else 0.0
                else:
                    rate = per_rate
                    running += rate
                rows.append({
                    'employee_id': employee_id,
                    'designation_id': designation_id,
                    'sb_rate': rate,
                    'sb_rule_id': rule.id if rule else False,
                })
        return rows, Job.browse(unresolved_ids)

    def distribute_sb_pool(self, base_amount, sb_lines, vals_base,
                           renewal_line=None, legacy_pool_percent=0.0):
        """Pay every SB recipient line, branching per line on which
        mechanism generated it:

        - NEW (``sb_rate`` set, v19.0.2.1.27+): pay ``base_amount *
          sb_rate / 100`` directly. Each line's rate was already divided
          among its designation group at generation time — lines from
          different designation groups are fully independent of each other
          (no shared pool, no ceiling to cap against).
        - LEGACY (``share_percent`` set, pre-v19.0.2.1.27): unchanged
          formula — a flat pool of ``base_amount * legacy_pool_percent / 100``
          is split by each line's ``share_percent`` (shares may total up to,
          never more than, 100; the last DISTRIBUTED line absorbs only the
          rounding of the distributed portion). Kept byte-identical to the
          pre-v19.0.2.1.27 behavior so already-confirmed investments and
          in-flight installment plans keep paying exactly what they always
          have — ``legacy_pool_percent`` must be passed by the caller
          (``record.sb_percent`` / ``renewal_line.sb_rate`` / ``plan.sb_percent``,
          whichever applied before).

        Returns the created commission records.
        """
        Commission = self.env['commission.record']
        created = Commission
        lines = sb_lines.sorted(lambda l: (l.sequence, l.id))
        if not lines or base_amount <= 0:
            return created
        currency = self.env['res.currency'].browse(vals_base.get('currency_id'))

        new_style = lines.filtered(lambda l: l.sb_rate)
        legacy_style = lines.filtered(lambda l: not l.sb_rate and getattr(l, 'share_percent', 0.0))

        for line in new_style:
            amount = currency.round(base_amount * line.sb_rate / 100.0) \
                if currency else base_amount * line.sb_rate / 100.0
            if amount <= 0:
                continue
            vals = dict(vals_base,
                        employee_id=line.employee_id.id,
                        commission_amount=amount,
                        commission_type='sb_bonus',
                        commission_rate=line.sb_rate,
                        base_amount=base_amount,
                        is_direct_sale=False,
                        hierarchy_level=0,
                        cascade_level=0,
                        stream_type='special_bonus',
                        designation_level=line.designation_id.id or line.employee_id.job_id.id or False,
                        state='pending')
            if renewal_line is not None:
                vals['renewal_line_id'] = renewal_line.id
            created |= Commission.create(vals)

        if legacy_style and legacy_pool_percent:
            pool_amount = currency.round(base_amount * legacy_pool_percent / 100.0) \
                if currency else base_amount * legacy_pool_percent / 100.0
            total_share = sum(legacy_style.mapped('share_percent'))
            distributed_target = pool_amount * min(total_share, 100.0) / 100.0
            distributed_target = currency.round(distributed_target) if currency else distributed_target
            running = 0.0
            last_index = len(legacy_style) - 1
            for index, line in enumerate(legacy_style):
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
                if not row.employee_id:
                    # Diverted to Company/Administration/Agency (Skipped
                    # Designation Destination setting) — no commission.record;
                    # amount recomputed and recorded on the Amount Splits page
                    # via _get_renewal_diverted_amounts below.
                    continue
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
                    is_extra=row.is_extra_commission,
                    extra_source_employee=row.source_employee_id,
                )
                vals['renewal_line_id'] = renewal_line.id
                created |= Commission.create(vals)
        elif not all_frozen_renewal_rows:
            # Only pre-snapshot contracts may fall back to live rules. A
            # legacy frozen contract with no exact row for this year means the
            # promised rate was zero for that year; do not reinterpret it using
            # the newly configured repeating rate.
            Rule = self.env['designation.commission.rule'].sudo()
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

        # Special Bonus renewal — two mechanisms depending on when this
        # investment was confirmed:
        # LEGACY (pre-v19.0.2.1.27): a flat FROZEN rate/pool base on the
        # renewal line, split among the investment-level sb_line_ids
        # (share_percent, same lines reused every year). Any undistributed
        # part of the pool stays with the company (SB remainder backfill).
        # Bug fix (found in production, 2026-08-11): `record.sb_line_ids` is
        # non-empty for EVERY v19.0.2.1.27+ investment too (the Year-1
        # per-designation rows), and `renewal_line.sb_rate` is always frozen
        # regardless of mechanism — so this branch used to fire for new-style
        # investments as well, double-paying Special Bonus at renewal (once
        # correctly via the NEW branch below using Year-2's own rate, once
        # again here by mis-treating the Year-1 rows as "legacy" and re-
        # applying their YEAR-1 rate to the renewal's base amount). Filter to
        # genuinely legacy lines (no designation_id — the marker the new
        # mechanism always sets, see AGENTS.md gotcha #31) so this branch is
        # a no-op for every investment using the new mechanism.
        legacy_sb_lines = record.sb_line_ids.filtered(lambda line: not line.designation_id)
        if renewal_line.sb_rate and legacy_sb_lines:
            sb_created = self.distribute_sb_pool(
                renewal_line.sb_pool_base or 0.0, legacy_sb_lines, {
                    'partner_id': record.partner_id.id,
                    'investment_record_id': record.id,
                    'project_id': record.project_id.id,
                    'company_id': record.company_id.id,
                    'currency_id': record.currency_id.id,
                }, renewal_line=renewal_line, legacy_pool_percent=renewal_line.sb_rate)
            created |= sb_created
        # NEW (v19.0.2.1.27+): per-designation rates frozen onto this
        # specific renewal line at renewal-schedule creation time (see
        # investment.record's renewal generation) — independent per
        # designation group, no shared pool.
        if renewal_line.sb_line_ids:
            sb_created = self.distribute_sb_pool(
                renewal_line.sb_pool_base or record.amount or 0.0, renewal_line.sb_line_ids, {
                    'partner_id': record.partner_id.id,
                    'investment_record_id': record.id,
                    'project_id': record.project_id.id,
                    'company_id': record.company_id.id,
                    'currency_id': record.currency_id.id,
                }, renewal_line=renewal_line)
            created |= sb_created

        self._record_renewal_company_saving(renewal_line, created)
        diverted = self._get_renewal_diverted_amounts(renewal_line)
        if diverted:
            record._record_skipped_designation_adjustment(
                renewal_line.year_number, diverted, renewal_line.due_date)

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

    def _get_renewal_diverted_amounts(self, renewal_line):
        """Recompute a renewal year's diverted (non-employee) designation
        amounts, grouped by destination, from the frozen structure — same
        row resolution as distribute_renewal. Used to backfill the
        skipped-designation adjustment at FUNDING time, since renewal
        commissions are distributed at CONFIRM (before the 'initial' amount
        split exists) and diverted rows create no commission.record to
        recover the amount from later."""
        record = renewal_line.record_id
        base_amount = renewal_line.base_amount or record.amount
        all_frozen_renewal_rows = record.commission_structure_ids.filtered(
            lambda s: s.payment_type_id.code == 'INVEST_TRAIL'
        )
        exact_rows = all_frozen_renewal_rows.filtered(
            lambda s: not s.repeat_from_year and s.year_number == renewal_line.year_number
        )
        snapshot_rows = exact_rows.sorted('cascade_level') if exact_rows else (
            all_frozen_renewal_rows.filtered(
                lambda s: s.repeat_from_year and s.year_number <= renewal_line.year_number
            ).sorted('cascade_level')
        )
        diverted = {}
        for row in snapshot_rows:
            if row.employee_id:
                continue
            amount = row.compute_amount(base_amount)
            if not amount:
                continue
            diverted[row.destination] = diverted.get(row.destination, 0.0) + amount
        return diverted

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
                Rule = self.env['designation.commission.rule'].sudo()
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
