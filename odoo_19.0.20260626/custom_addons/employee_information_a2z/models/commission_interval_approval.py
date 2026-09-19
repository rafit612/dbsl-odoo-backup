# -*- coding: utf-8 -*-
"""Interval-wise commission approval.

An investment pays the investor its royalty every interval — monthly,
quarterly, half-yearly or yearly — but the employee's commission is a YEARLY
figure, and installment_management releases it only when the whole royalty
year is paid: until the last period of the year is posted the commission sits
Partial (not in the balance, not withdrawable), then the full year approves at
once.

The owner wants a second option per project: release the SAME yearly money in
step with the royalty periods. A ৳12,000 year with a 3-month interval then
approves ৳3,000 four times instead of ৳12,000 once. The total never changes —
only when it lands in the employee's balance.

How it works: at each royalty payment the year's commission row is SPLIT, and
the slice for that period is approved (the split is the same copy()/reduce
pattern installment_management uses when a withdrawal takes part of a
commission). The last period needs no slice — the original row holds exactly
the remainder by then and is approved in place, so the money adds up to the
cent and no zero-amount rows are left behind.

Everything is gated on the project's setting, FROZEN onto the investment at
confirmation, so an investment always pays what it was sold with and the two
modes can run side by side in one database. Yearly mode calls straight into
installment_management and behaves exactly as before.
"""
from odoo import _, api, fields, models
from odoo.exceptions import UserError

TIMING_SELECTION = [
    ('yearly', 'Yearly — the whole year at once'),
    ('interval', 'Interval-wise — a share with every royalty payment'),
]
# States a commission row can be in before its money has been released.
OPEN_STATES = ('forecast', 'new', 'pending', 'partial')
TIMING_GROUP = 'employee_information_a2z.group_feature_commission_timing'


class ProjectProject(models.Model):
    _inherit = 'project.project'

    a2z_commission_timing = fields.Selection(
        TIMING_SELECTION, string='Commission Approval Timing', default='yearly',
        help='WHEN the employee commission of a royalty year is approved.\n'
             'Yearly (default): nothing is released until every royalty period of '
             'the year is paid, then the whole year approves at once.\n'
             'Interval-wise: each royalty payment releases its share of the same '
             'yearly commission — a 3-month interval approves a quarter four times. '
             'The total paid over the year is identical either way.\n'
             'Frozen onto each investment when it is confirmed, so changing this '
             'never alters an investment that has already been sold.')

    def _a2z_check_commission_timing_authorized(self, vals, creating=False):
        """Only someone with "Commission Timing: Change" may set it.

        Same shape as installment_management's guard on "Pay First Commission
        at Funding": on create only a real choice is gated (a form posts every
        field, and a default must not block project creation); on write the key
        is present only when it actually changed."""
        if 'a2z_commission_timing' not in vals:
            return
        if creating and (vals.get('a2z_commission_timing') or 'yearly') == 'yearly':
            return
        if not self.env.user.has_group(TIMING_GROUP):
            raise UserError(_(
                'Only a user with "Commission Timing: Change" can set how commissions '
                'are released on this project — it decides when employees can withdraw '
                'the commission of every new investment sold here. Ask an administrator '
                'to grant that right (Settings > Users).'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._a2z_check_commission_timing_authorized(vals, creating=True)
        return super().create(vals_list)

    def write(self, vals):
        self._a2z_check_commission_timing_authorized(vals)
        return super().write(vals)


class CommissionRecord(models.Model):
    _inherit = 'commission.record'

    a2z_interval_period_id = fields.Many2one(
        'investment.royalty.line', string='Released By Royalty Period',
        readonly=True, copy=False, index=True,
        help='The royalty payment whose share this commission slice is. Set only '
             'on investments that release commission interval-wise.')
    a2z_interval_source_id = fields.Many2one(
        'commission.record', string='Split From', readonly=True, copy=False,
        help='The year commission row this slice was split from.')


class InvestmentRecord(models.Model):
    _inherit = 'investment.record'

    a2z_commission_timing = fields.Selection(
        TIMING_SELECTION, string='Commission Approval Timing', default='yearly',
        readonly=True, copy=False,
        help='Frozen from the project when this investment was confirmed. '
             'Yearly: the whole year approves when its last royalty period is paid. '
             'Interval-wise: every royalty payment approves its share of the same '
             'yearly commission.')

    def action_confirm(self):
        """Freeze the project's choice, exactly like upfront_commission_enabled."""
        result = super().action_confirm()
        for record in self:
            if record.state == 'confirmed':
                record.a2z_commission_timing = (
                    record.project_id.a2z_commission_timing or 'yearly')
        return result

    def _a2z_interval_mode(self):
        self.ensure_one()
        return self.a2z_commission_timing == 'interval'

    # ------------------------------------------------------------------
    # Releasing a year's commission period by period
    # ------------------------------------------------------------------
    def _a2z_year_periods(self, year_number):
        """The royalty periods that finance this commission year, in order."""
        self.ensure_one()
        lines = self.royalty_line_ids.filtered(
            lambda line: line.active
            and line.state not in ('cancelled', 'skipped')
            and line.year_number == year_number)
        return lines.sorted(lambda line: (line.due_date or fields.Date.today(), line.id))

    def _a2z_year_sources(self, year_number, renewal_line=None):
        """The commission rows holding this year's money.

        Slices are excluded (they are already released or waiting on their own
        period) and so are unallocated in-charge pool rows, which are not an
        employee's money until the pool is assigned — installment_management
        approves those on their own path."""
        self.ensure_one()
        domain = [
            ('investment_record_id', '=', self.id),
            ('employee_id', '!=', False),
            ('incharge_pool_allocation_id', '=', False),
            ('a2z_interval_source_id', '=', False),
            ('a2z_interval_period_id', '=', False),
            ('withdrawal_id', '=', False),
            ('balance_adjustment_id', '=', False),
            ('state', 'in', OPEN_STATES + ('approved',)),
        ]
        if renewal_line is not None:
            domain.append(('renewal_line_id', '=', renewal_line.id))
        else:
            domain.append(('renewal_line_id', '=', False))
        return self.env['commission.record'].sudo().search(domain)

    def _a2z_release_year(self, year_number, renewal_line=None):
        """Approve each paid period's share of this year's commissions.

        Runs on every royalty payment AND every reversal, and is idempotent:
        a period that already has its slice is left alone, and a period whose
        payment is gone releases nothing. Returns the commission rows approved
        by this call."""
        self.ensure_one()
        approved = self.env['commission.record']
        periods = self._a2z_year_periods(year_number)
        if not periods:
            return approved
        sources = self._a2z_year_sources(year_number, renewal_line=renewal_line)
        if not sources:
            return approved
        currency = self.currency_id or self.env.company.currency_id
        total_periods = len(periods)
        paid_flags = [line.state == 'paid' for line in periods]

        for source in sources:
            slices = self.env['commission.record'].sudo().search([
                ('a2z_interval_source_id', '=', source.id),
                ('state', '!=', 'cancelled'),
            ])
            done = {slice_.a2z_interval_period_id.id: slice_ for slice_ in slices}
            # The year's full figure, wherever it currently sits.
            year_gross = source.commission_amount + sum(slices.mapped('commission_amount'))
            share = currency.round(year_gross / total_periods) if total_periods else 0.0

            for index, line in enumerate(periods):
                is_last = index == total_periods - 1
                existing = done.get(line.id)
                if not paid_flags[index]:
                    # Payment reversed or not yet made: nothing may stay approved
                    # on the strength of it (a withdrawn slice is never touched —
                    # that money is already out of the door).
                    if existing and existing.state == 'approved' and not existing.withdrawal_id:
                        existing.sudo().write({'state': 'pending'})
                    continue
                if is_last:
                    # The source row now holds exactly what is left of the year:
                    # approve it in place. No extra row, no rounding drift.
                    if source.state != 'approved' and source.commission_amount:
                        source.sudo().write({'royalty_line_id': line.id})
                        source.sudo().action_approve()
                        approved |= source
                    continue
                if existing:
                    if existing.state in OPEN_STATES:
                        existing.sudo().action_approve()
                        approved |= existing
                    continue
                if currency.compare_amounts(share, 0.0) <= 0:
                    continue
                approved |= self._a2z_cut_slice(source, line, share, currency)
        return approved

    def _a2z_cut_slice(self, source, period, share, currency):
        """Split `share` off `source` as its own approved commission row.

        Gross, base and both deductions scale by the same ratio and are then
        SUBTRACTED from the source, so the year's figures stay exact however
        many times this runs."""
        self.ensure_one()
        share = min(share, source.commission_amount)
        ratio = (share / source.commission_amount) if source.commission_amount else 0.0
        split_base = currency.round(source.base_amount * ratio) if source.base_amount else source.base_amount
        split_deduction = currency.round(source.deduction_amount * ratio)
        split_admin = currency.round(source.administration_deduction_amount * ratio)
        split_net = currency.round(share - split_deduction - split_admin)
        slice_ = source.sudo().copy(default={
            'commission_amount': share,
            'base_amount': split_base,
            'deduction_percent': source.deduction_percent,
            'deduction_amount': split_deduction,
            'administration_deduction_percent': source.administration_deduction_percent,
            'administration_deduction_amount': split_admin,
            'net_amount': split_net,
            'state': 'pending',
            'royalty_line_id': period.id,
            'a2z_interval_period_id': period.id,
            'a2z_interval_source_id': source.id,
            'withdrawal_id': False,
            'notes': _('%(notes)s\nInterval share %(share).2f released by royalty period '
                       '%(period)s (%(start)s – %(end)s), split from %(name)s.') % {
                'notes': source.notes or '',
                'share': share,
                'period': period.period_number,
                'start': period.period_start,
                'end': period.period_end,
                'name': source.name,
            },
        })
        source.sudo().write({
            'commission_amount': source.commission_amount - share,
            'base_amount': (source.base_amount - split_base) if source.base_amount else source.base_amount,
            'deduction_amount': source.deduction_amount - split_deduction,
            'administration_deduction_amount': source.administration_deduction_amount - split_admin,
            'net_amount': source.net_amount - split_net,
        })
        slice_.sudo().action_approve()
        return slice_


class InvestmentRoyaltyLine(models.Model):
    _inherit = 'investment.royalty.line'

    def _process_year_one_commissions(self):
        """Year 1: interval-wise release instead of all-or-nothing."""
        self.ensure_one()
        if not self.record_id._a2z_interval_mode():
            return super()._process_year_one_commissions()
        approved = self.record_id._a2z_release_year(1)
        if approved:
            self.record_id.message_post(body=_(
                'Royalty period %(period)s paid: %(count)d year-1 commission share(s) '
                'approved, total %(total).2f. The rest of the year follows with its own '
                'royalty payments.') % {
                    'period': self.period_number,
                    'count': len(approved),
                    'total': sum(approved.mapped('commission_amount')),
                })
        return approved

    def _process_renewal_commissions(self):
        """Renewal years: distribute as usual, then release period by period."""
        record = self.record_id
        if not record._a2z_interval_mode():
            return super()._process_renewal_commissions()
        approved = self.env['commission.record']
        engine = self.env['mlm.commission.engine'].sudo()
        renewal_lines = record.renewal_line_ids.filtered(
            lambda line: line.state in ('pending', 'due')
            and line.year_number <= self.year_number)
        for renewal in renewal_lines:
            if renewal.state == 'pending':
                engine.distribute_renewal(renewal)
            approved |= record._a2z_release_year(renewal.year_number, renewal_line=renewal)
        return approved


class InvestmentRenewalLine(models.Model):
    _inherit = 'investment.renewal.line'

    def _approve_if_backed(self):
        """Interval mode releases a renewal year through its royalty periods
        (see investment.record._a2z_release_year), so the all-periods-paid
        approval must not also fire — it would approve the remainder early."""
        interval = self.filtered(lambda line: line.record_id._a2z_interval_mode())
        return super(InvestmentRenewalLine, self - interval)._approve_if_backed()

    def _sync_commission_backing_state(self):
        """Keep the base Partial/Pending bookkeeping off the slices.

        It demotes any approved-but-not-withdrawn row of a part-paid year,
        which is exactly what an interval slice is — its own period IS paid."""
        interval = self.filtered(lambda line: line.record_id._a2z_interval_mode())
        result = super(InvestmentRenewalLine, self - interval)._sync_commission_backing_state()
        for line in interval:
            line.record_id._a2z_release_year(line.year_number, renewal_line=line)
        return result
