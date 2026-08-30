# -*- coding: utf-8 -*-

import logging

from odoo import _, api, fields, models

_logger = logging.getLogger(__name__)


class InvestmentRenewalLine(models.Model):
    """Yearly renewal-commission schedule for an investment.

    Created at confirmation: one line per year from year 2 until the
    investment's maturity (same tenure as the royalty schedule). When a line
    matures, the daily cron pays the upline from one FROZEN Year-2-onward
    structure in the investment's commission snapshot. The same structure
    repeats every year until maturity and never changes after sale ("paid as
    sold"), exactly like the Investment Sale and Royalty streams.
    """
    _name = 'investment.renewal.line'
    _description = 'Investment Renewal Commission Schedule Line'
    _order = 'record_id, due_date, year_number'

    record_id = fields.Many2one(
        'investment.record',
        string='Investment',
        required=True,
        ondelete='cascade',
        index=True,
    )
    investment_voucher = fields.Char(
        string='A2Z Invoice', related='record_id.maryland_voucher',
        store=True, index=True, readonly=True,
        help='Invoice/voucher of the investment this came from, so it can be '
             'found by the same number used everywhere else.')

    partner_id = fields.Many2one(
        'res.partner',
        string='Investor',
        related='record_id.partner_id',
        store=True,
        index=True,
    )
    project_id = fields.Many2one(
        'project.project',
        string='Project',
        related='record_id.project_id',
        store=True,
        index=True,
    )
    year_number = fields.Integer(
        string='Year',
        required=True,
        help='Investment year this renewal belongs to (year 1 is the one-time sale commission).',
    )
    due_date = fields.Date(string='Due Date', required=True, index=True)
    base_amount = fields.Monetary(
        string='Base Amount',
        currency_field='currency_id',
        help='Full investment amount the renewal commission is computed on.',
    )
    incharge_rate = fields.Float(
        string='In-charge %',
        digits='Commission Rate',
        help='In-charge pool percent for this renewal year, FROZEN at confirmation. '
             'New investments repeat the same Year-2-onward rate on every renewal line.',
    )
    incharge_pool_base = fields.Monetary(
        string='In-charge Pool Base',
        currency_field='currency_id',
        help='Amount the in-charge percent applies to, FROZEN at confirmation '
             '(full amount, or the premium above base price).',
    )
    sb_rate = fields.Float(
        string='Special Bonus %',
        digits='Commission Rate',
        help='Special Bonus pool percent for this renewal year, FROZEN at '
             'confirmation (the Year-2-onward SB rate).',
    )
    sb_pool_base = fields.Monetary(
        string='SB Pool Base',
        currency_field='currency_id',
        help='Amount the SB percent applies to, FROZEN at confirmation (full amount).',
    )
    sb_line_ids = fields.One2many(
        'investment.renewal.sb.line', 'renewal_line_id',
        string='Special Bonus Recipients',
        help='v19.0.2.1.27+: per-designation Special Bonus rates frozen for '
             'THIS renewal year, generated once at renewal-schedule creation. '
             'Legacy investments (confirmed before this) use the flat '
             '"Special Bonus %%" field above against the investment-level SB '
             'recipient list instead — this stays empty for those.',
    )
    state = fields.Selection([
        ('pending', 'Upcoming'),
        ('due', 'Distributed'),
        ('cancelled', 'Cancelled'),
    ], default='pending', required=True, index=True)
    commission_record_ids = fields.One2many(
        'commission.record',
        'renewal_line_id',
        string='Generated Commission Records',
    )
    commission_total = fields.Monetary(
        string='Commission Distributed',
        compute='_compute_commission_total',
        currency_field='currency_id',
    )
    unpaid_backing_count = fields.Integer(
        string='Royalty Periods Left',
        compute='_compute_backing_progress',
        help='How many royalty schedule payments must still be posted before '
             "this year's employee/in-charge commissions approve automatically.",
    )
    backing_progress = fields.Char(
        string='Royalty Payments',
        compute='_compute_backing_progress',
        help="Paid vs total royalty periods backing this commission year.",
    )
    backing_status = fields.Selection([
        ('waiting', 'Waiting Royalty'),
        ('partial', 'Partial'),
        ('complete', 'Year Paid'),
    ], string='Royalty Year Status',
        compute='_compute_backing_progress',
        help='Waiting: no royalty payment of the year posted yet. Partial: some '
             'periods paid, some left. Year Paid: every royalty payment of the '
             "year is posted — the year's commissions approve automatically. "
             'The employee always earns the FULL year commission, never a '
             'per-period fraction.',
    )

    company_id = fields.Many2one(
        'res.company',
        related='record_id.company_id',
        store=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='record_id.currency_id',
        store=True,
    )
    note = fields.Char()

    def _compute_commission_total(self):
        for line in self:
            line.commission_total = sum(line.commission_record_ids.mapped('commission_amount'))

    def _compute_backing_progress(self):
        """Commissions are per YEAR, royalty payments per PERIOD (a year can
        hold 1, 2, 4… periods). The counter shows the year's OWN periods so
        the admin sees exactly how many payments of THAT year are left."""
        for line in self:
            own = line._get_backing_royalty_lines(own_only=True)
            full = line._get_backing_royalty_lines()
            own_unpaid = own.filtered(lambda royalty: royalty.state != 'paid')
            full_unpaid = full.filtered(lambda royalty: royalty.state != 'paid')
            line.unpaid_backing_count = len(own_unpaid)
            if not own:
                line.backing_progress = _('no royalty periods')
                line.backing_status = 'waiting'
                continue
            line.backing_progress = _('%(paid)d of %(total)d paid — %(left)d left') % {
                'paid': len(own) - len(own_unpaid),
                'total': len(own),
                'left': len(own_unpaid),
            }
            if not full_unpaid:
                line.backing_status = 'complete'
            elif line._own_year_started():
                line.backing_status = 'partial'
            else:
                line.backing_status = 'waiting'

    def _get_backing_royalty_lines(self, own_only=False):
        """Royalty periods that finance this commission year.

        Owner mapping: renewal year N is paid by the royalty payments OF
        year N (royalty year 1 → year-1 commissions, royalty year 2 → the
        first renewal, and so on). Years are sequential, so the full backing
        also includes every earlier year — year N never approves while an
        older year is unpaid. ``own_only=True`` returns just year N's own
        periods (used for the progress counter and the Partial state)."""
        self.ensure_one()
        lines = self.record_id.royalty_line_ids.filtered(
            lambda royalty: royalty.active
            and royalty.state not in ('cancelled', 'skipped')
        )
        if own_only:
            return lines.filtered(lambda royalty: royalty.year_number == self.year_number)
        return lines.filtered(lambda royalty: royalty.year_number <= self.year_number)

    def action_distribute_now(self):
        """Manual trigger: distribute this year's renewal commission immediately."""
        engine = self.env['mlm.commission.engine'].sudo()
        for line in self:
            if line.state != 'pending':
                continue
            engine.distribute_renewal(line)
        self._approve_if_backed()
        return True

    def _approve_if_backed(self):
        """Approve this line's employee/in-charge commissions when every
        royalty period due on or before it is already paid.

        Renewal year N matures at the same date the year-(N-1) royalty pays
        out, so the commissions are financed by the royalty payments — they
        stay Pending until that money is confirmed, then approve
        automatically and get linked to the latest backing royalty line so
        the royalty schedule shows them.
        """
        approved = self.env['commission.record']
        for line in self:
            backing = line._get_backing_royalty_lines()
            if any(royalty.state != 'paid' for royalty in backing):
                continue
            commissions = line.commission_record_ids.filtered(
                lambda commission: commission.employee_id
                and commission.state in ('forecast', 'new', 'pending', 'partial')
            )
            if not commissions:
                continue
            # Link to the year's OWN last royalty payment (the one that
            # actually released this year's commission).
            own = line._get_backing_royalty_lines(own_only=True)
            anchor = (own or backing).sorted('due_date')[-1:]
            unlinked = commissions.filtered(lambda commission: not commission.royalty_line_id)
            if anchor and unlinked:
                unlinked.sudo().write({'royalty_line_id': anchor.id})
            commissions.sudo().action_approve()
            approved |= commissions
        return approved

    def _own_year_started(self, backing=None):
        """True when THIS commission year's own royalty periods have started
        paying AND every earlier year is fully paid (years are sequential).
        Keeps year 3 from turning Partial just because year 1 paid."""
        self.ensure_one()
        own = self._get_backing_royalty_lines(own_only=True)
        prior = self._get_backing_royalty_lines() - own
        if prior.filtered(lambda royalty: royalty.state != 'paid'):
            return False
        return bool(own.filtered(lambda royalty: royalty.state == 'paid'))

    def _sync_commission_backing_state(self):
        """Keep the commission records' Partial state in step with the year's
        royalty payments.

        Owner rule: as soon as the first royalty payment of a year is posted,
        the year's commission records are GENERATED and shown as Partial (not
        Pending); when the last payment posts, `_approve_if_backed` approves
        them. A reversal that leaves zero paid periods flips Partial back to
        Pending. Always for the FULL year amount — never a per-period cut.
        """
        engine = self.env['mlm.commission.engine'].sudo()
        for line in self:
            if line.state not in ('pending', 'due') or not line.due_date:
                continue
            backing = line._get_backing_royalty_lines()
            if not backing:
                continue
            unpaid = backing.filtered(lambda royalty: royalty.state != 'paid')
            if not unpaid:
                continue  # fully backed years are handled by _approve_if_backed
            # v19.0.2.1.37 FIX: 'approved' was missing from this filter, so
            # once a renewal year's commissions were fully approved
            # (_approve_if_backed), reversing one of its backing royalty
            # payments left them stuck 'approved' forever — this method ran
            # (unpaid is non-empty again after the reversal) but found no
            # matching commissions to demote. Excludes withdrawn/paid ones,
            # same as the analogous year-1 fix in investment_royalty_line.py.
            waiting = line.commission_record_ids.filtered(
                lambda commission: commission.state in ('forecast', 'new', 'pending', 'partial', 'approved')
                and not commission.withdrawal_id
                and not commission.balance_adjustment_id
            )
            if not line._own_year_started():
                waiting.filtered(lambda commission: commission.state in ('partial', 'approved')) \
                    .sudo().write({'state': 'pending'})
                continue
            if line.state == 'pending' and not waiting:
                # First payment of the year: generate the year's commission
                # records now so the admin sees them progressing.
                engine.distribute_renewal(line)
                waiting = line.commission_record_ids.filtered(
                    lambda commission: commission.state in ('forecast', 'new', 'pending')
                )
            waiting.filtered(lambda commission: commission.state != 'partial') \
                .sudo().write({'state': 'partial'})

    # ==================== CRON ====================

    @api.model
    def cron_process_due_renewals(self):
        """Distribute renewal commissions for matured schedule lines."""
        today = fields.Date.today()
        # 'due' lines are included: a year may have been distributed early
        # (Partial flow) and still needs its approval once the royalties
        # complete, even if no further royalty payment event fires.
        lines = self.search([
            ('state', 'in', ('pending', 'due')),
            ('due_date', '<=', today),
            ('record_id.state', 'in', ('confirmed', 'active')),
        ])
        engine = self.env['mlm.commission.engine'].sudo()
        for line in lines:
            try:
                # Savepoint so one failing line rolls back only its own
                # commissions and the cron continues for the rest.
                with self.env.cr.savepoint():
                    if line.state == 'pending':
                        engine.distribute_renewal(line)
                    line._approve_if_backed()
            except Exception as exc:  # noqa: BLE001
                _logger.exception('Renewal distribution failed for line %s', line.id)
                line.record_id.message_post(body=_(
                    'Renewal commission distribution failed for %(line)s: %(error)s'
                ) % {'line': line.display_name, 'error': exc})
