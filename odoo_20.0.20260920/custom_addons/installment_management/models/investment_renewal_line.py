# -*- coding: utf-8 -*-

import logging

from odoo import _, api, fields, models

_logger = logging.getLogger(__name__)


class InvestmentRenewalLine(models.Model):
    """Yearly renewal-commission schedule for an investment.

    Created at confirmation: one line per year from year 2 until the
    investment's maturity (same tenure as the royalty schedule). When a line
    matures, the daily cron pays the upline from the FROZEN per-year rates in
    the investment's commission structure snapshot — so the declining yearly
    rates are locked at sale time ("paid as sold"), exactly like the
    Investment Sale and Royalty streams.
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
        digits=(5, 2),
        help='In-charge pool percent for this renewal year, FROZEN at confirmation. '
             'With the declining option this comes from the per-year rate table '
             '(missing year = 0); otherwise it repeats the full In-charge %.',
    )
    incharge_pool_base = fields.Monetary(
        string='In-charge Pool Base',
        currency_field='currency_id',
        help='Amount the in-charge percent applies to, FROZEN at confirmation '
             '(full amount, or the premium above base price).',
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

    def action_distribute_now(self):
        """Manual trigger: distribute this year's renewal commission immediately."""
        engine = self.env['mlm.commission.engine']
        for line in self:
            if line.state != 'pending':
                continue
            engine.distribute_renewal(line)
        return True

    # ==================== CRON ====================

    @api.model
    def cron_process_due_renewals(self):
        """Distribute renewal commissions for matured schedule lines."""
        today = fields.Date.today()
        lines = self.search([
            ('state', '=', 'pending'),
            ('due_date', '<=', today),
            ('record_id.state', 'in', ('confirmed', 'active')),
        ])
        engine = self.env['mlm.commission.engine']
        for line in lines:
            try:
                # Savepoint so one failing line rolls back only its own
                # commissions and the cron continues for the rest.
                with self.env.cr.savepoint():
                    engine.distribute_renewal(line)
            except Exception as exc:  # noqa: BLE001
                _logger.exception('Renewal distribution failed for line %s', line.id)
                line.record_id.message_post(body=_(
                    'Renewal commission distribution failed for %(line)s: %(error)s'
                ) % {'line': line.display_name, 'error': exc})
