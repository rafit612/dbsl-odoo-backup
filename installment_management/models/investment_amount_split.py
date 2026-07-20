# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class InvestmentAmountSplit(models.Model):
    """3-way split record of an investment amount.

    Every funded investment is split into Company / Agency / Commission
    buckets using percentages configured on the project (wins if set) or the
    product template. Percentages and amounts are snapshotted here so later
    changes to the configuration never rewrite history. The commission bucket
    is only the recorded pool; its distribution (designation commission,
    special bonus, in-charge) is handled separately by the MLM engine.
    """
    _name = 'investment.amount.split'
    _description = 'Investment Amount Split (Company/Agency/Commission)'
    _inherit = ['mail.thread']
    _order = 'date desc, id desc'

    name = fields.Char(
        string='Reference', required=True, copy=False, readonly=True,
        default=lambda self: _('New'),
    )
    investment_record_id = fields.Many2one(
        'investment.record',
        string='Investment',
        required=True,
        ondelete='cascade',
        index=True,
        tracking=True,
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Investor',
        index=True,
        tracking=True,
    )
    referrer_employee_id = fields.Many2one(
        'hr.employee',
        string='Referred By',
        index=True,
        help='Employee who brought this investor in (snapshot from the investment).',
    )
    product_id = fields.Many2one(
        'product.product',
        string='Product',
        index=True,
    )
    product_tmpl_id = fields.Many2one(
        'product.template',
        string='Product Template',
        related='product_id.product_tmpl_id',
        store=True,
        index=True,
    )
    project_id = fields.Many2one(
        'project.project',
        string='Project',
        index=True,
    )
    date = fields.Date(
        string='Split Date',
        default=fields.Date.context_today,
        required=True,
        index=True,
    )
    percent_source = fields.Selection([
        ('project', 'Project'),
        ('product', 'Product'),
    ], string='Percentages From', readonly=True,
        help='Which configuration level provided the split percentages.')

    total_amount = fields.Monetary(
        string='Investment Amount',
        currency_field='currency_id',
        required=True,
    )
    company_percent = fields.Float(string='Company %', digits=(5, 2), readonly=True)
    agency_percent = fields.Float(string='Agency %', digits=(5, 2), readonly=True)
    commission_percent = fields.Float(string='Commission %', digits=(5, 2), readonly=True)

    company_amount = fields.Monetary(
        string='Company Amount',
        currency_field='currency_id',
        readonly=True,
    )
    agency_amount = fields.Monetary(
        string='Agency Amount',
        currency_field='currency_id',
        readonly=True,
    )
    commission_amount = fields.Monetary(
        string='Commission Amount',
        currency_field='currency_id',
        readonly=True,
        help='Commission pool (designation commission + special bonus + in-charge); distribution is handled separately.',
    )

    company_id = fields.Many2one(
        'res.company',
        related='investment_record_id.company_id',
        store=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='investment_record_id.currency_id',
        store=True,
    )
    note = fields.Char()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('investment.amount.split') or _('New')
        return super().create(vals_list)

    def unlink(self):
        if not self.env.user.has_group('installment_management.group_installment_manager'):
            raise UserError(_('Only an Investment Manager can delete amount split records.'))
        return super().unlink()

    @api.model
    def _create_for_investment(self, record):
        """Create the split record for a funded investment (idempotent)."""
        record.ensure_one()
        existing = self.sudo().search([('investment_record_id', '=', record.id)], limit=1)
        if existing:
            return existing
        percents, source = record._get_amount_split_percents()
        if not percents:
            return self.browse()
        currency = record.currency_id
        company_amount = currency.round(record.amount * percents['company'] / 100.0)
        agency_amount = currency.round(record.amount * percents['agency'] / 100.0)
        # Commission takes the remainder so the three buckets always sum to
        # the exact investment amount (last-line-is-the-balance pattern).
        commission_amount = currency.round(record.amount - company_amount - agency_amount)
        return self.sudo().create({
            'investment_record_id': record.id,
            'partner_id': record.partner_id.id,
            'referrer_employee_id': record.referrer_employee_id.id,
            'product_id': record.product_id.id,
            'project_id': record.project_id.id,
            'date': record.funding_date or fields.Date.context_today(record),
            'percent_source': source,
            'total_amount': record.amount,
            'company_percent': percents['company'],
            'agency_percent': percents['agency'],
            'commission_percent': percents['commission'],
            'company_amount': company_amount,
            'agency_amount': agency_amount,
            'commission_amount': commission_amount,
        })
