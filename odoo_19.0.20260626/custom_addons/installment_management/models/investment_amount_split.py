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

    # Invoice traceability: every money record that hangs off an investment
    # carries the A2Z voucher, so anything derived from a collection —
    # royalty, commission, journal entry, company/agency/administration split,
    # deduction — can be traced back to the invoice it came from.
    investment_voucher = fields.Char(
        string='A2Z Invoice', related='investment_record_id.maryland_voucher',
        store=True, index=True, readonly=True)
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
    split_type = fields.Selection([
        ('initial', 'Initial Split'),
        ('renewal_adjustment', 'Renewal-Year Company Adjustment'),
        ('sb_adjustment', 'Special Bonus Unsettled Adjustment'),
        ('skipped_designation_adjustment', 'Skipped Designation Adjustment'),
        ('extra_commission_adjustment', 'Extra Commission Agency Adjustment'),
    ], string='Type', default='initial', required=True, index=True,
        help='Initial Split: the funding-time Company/Agency/Commission/In-charge split. '
             'Renewal-Year Company Adjustment: in renewal years the commission and '
             'in-charge percentages are lower than year 1; the saved difference is '
             'recorded here as an addition to the company amount, with details in the note. '
             'Special Bonus Unsettled Adjustment: the undistributed part of the SB pool '
             '(recipients selected for less than 100%% of it) routed to the frozen '
             'Company or Agency destination on the investment. Skipped Designation '
             'Adjustment: commission for a designation rank missing from the actual '
             'referral chain (stacked or level-gap-bridged), routed to Company/'
             'Administration/Agency instead of an employee (per the Skipped Designation '
             'Destination setting) — recorded as an addition to that bucket\'s amount. '
             'Extra Commission Agency Adjustment: informational only, no journal entry — '
             'shows Extra Commission paid on this sale as a reduction of the Agency amount.')
    year_number = fields.Integer(
        string='Year',
        help='Investment year for renewal-year adjustments (year 1 is the initial split).',
    )
    unsettled_destination = fields.Selection([
        ('company', 'Company'),
        ('agency', 'Agency'),
    ], string='Unsettled Destination', readonly=True,
        help='Frozen routing used for a Special Bonus unsettled adjustment.')
    unsettled_agency_partner_id = fields.Many2one(
        'res.partner', string='Unsettled Agency Partner', readonly=True,
        help='Frozen agency partner used when the unsettled destination is Agency.',
    )

    company_percent = fields.Float(string='Company %', digits='Commission Rate', readonly=True)
    agency_percent = fields.Float(string='Agency %', digits='Commission Rate', readonly=True)
    administration_percent = fields.Float(string='Administration Cost %', digits='Commission Rate', readonly=True)
    commission_percent = fields.Float(string='Commission %', digits='Commission Rate', readonly=True)
    incharge_percent = fields.Float(string='In-charge %', digits='Commission Rate', readonly=True)
    special_bonus_percent = fields.Float(string='Special Bonus %', digits='Commission Rate', readonly=True)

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
    administration_amount = fields.Monetary(
        string='Administration Cost Amount',
        currency_field='currency_id',
        readonly=True,
        help='Reclassified into the Administration Payable account at funding.',
    )
    commission_amount = fields.Monetary(
        string='Commission Amount',
        currency_field='currency_id',
        readonly=True,
        help='Designation commission pool; distribution is handled by the MLM engine.',
    )
    incharge_amount = fields.Monetary(
        string='In-charge Amount',
        currency_field='currency_id',
        readonly=True,
        help='In-charge pool, split among the in-charge employees added on the investment.',
    )
    special_bonus_amount = fields.Monetary(
        string='Special Bonus Amount',
        currency_field='currency_id',
        readonly=True,
        help='Reserved Special Bonus bucket (distribution not active yet).',
    )

    renewal_designation_paid = fields.Monetary(
        string='Renewal Designation Paid',
        currency_field='currency_id',
        readonly=True,
        help='Actual designation renewal commission distributed for this year.',
    )
    renewal_incharge_paid = fields.Monetary(
        string='Renewal In-charge Paid',
        currency_field='currency_id',
        readonly=True,
        help='Actual in-charge renewal commission distributed for this year.',
    )
    renewal_designation_saved = fields.Monetary(
        string='Designation Retained by Company',
        currency_field='currency_id',
        readonly=True,
        help='Year-1 designation commission pool minus the renewal designation amount.',
    )
    renewal_incharge_saved = fields.Monetary(
        string='In-charge Retained by Company',
        currency_field='currency_id',
        readonly=True,
        help='Year-1 in-charge pool minus the renewal in-charge amount.',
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
    note = fields.Text()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('investment.amount.split') or _('New')
        return super().create(vals_list)

    def unlink(self):
        if not self.env.user.has_group('installment_management.group_investment_manager'):
            raise UserError(_('Only an Investment Manager can delete amount split records.'))
        return super().unlink()

    @api.model
    def _create_for_investment(self, record):
        """Create the initial split record for a funded investment (idempotent)."""
        record.ensure_one()
        existing = self.sudo().search([
            ('investment_record_id', '=', record.id),
            ('split_type', '=', 'initial'),
        ], limit=1)
        if existing:
            return existing
        percents, source = record._get_amount_split_percents()
        if not percents:
            return self.browse()
        currency = record.currency_id
        agency_amount = currency.round(record.amount * percents['agency'] / 100.0)
        administration_amount = currency.round(record.amount * percents.get('administration', 0.0) / 100.0)
        commission_amount = currency.round(record.amount * percents['commission'] / 100.0)
        incharge_amount = currency.round(record.amount * percents.get('incharge', 0.0) / 100.0)
        special_bonus_amount = currency.round(record.amount * percents.get('special_bonus', 0.0) / 100.0)
        # Company absorbs the rounding remainder so the buckets always sum to
        # the exact investment amount. Commission and In-charge must stay
        # exact — they are promised to the designation rules / in-charge lines.
        company_amount = currency.round(
            record.amount - agency_amount - administration_amount - commission_amount
            - incharge_amount - special_bonus_amount
        )
        return self.sudo().create({
            'investment_record_id': record.id,
            'partner_id': record.partner_id.id,
            'referrer_employee_id': record.referrer_employee_id.id,
            'product_id': record.product_id.id,
            'project_id': record.project_id.id,
            'date': record.funding_date or fields.Date.context_today(record),
            'percent_source': source,
            'split_type': 'initial',
            'year_number': 1,
            'total_amount': record.amount,
            'company_percent': percents['company'],
            'agency_percent': percents['agency'],
            'administration_percent': percents.get('administration', 0.0),
            'commission_percent': percents['commission'],
            'incharge_percent': percents.get('incharge', 0.0),
            'special_bonus_percent': percents.get('special_bonus', 0.0),
            'company_amount': company_amount,
            'agency_amount': agency_amount,
            'administration_amount': administration_amount,
            'commission_amount': commission_amount,
            'incharge_amount': incharge_amount,
            'special_bonus_amount': special_bonus_amount,
        })

    @api.model
    def _create_renewal_adjustment(
        self,
        renewal_line,
        saved_amount,
        note,
        designation_paid=0.0,
        incharge_paid=0.0,
        designation_saved=0.0,
        incharge_saved=0.0,
    ):
        """Record the renewal-year saving as an addition to the company amount.

        In renewal years the designation commission and in-charge percentages
        are lower than year 1, so part of the year-1 commission cost stays
        with the company. Admin sees it on the Amount Splits page with a full
        note; there is no journal entry because no money moves — the company
        simply pays out less commission that year.
        """
        record = renewal_line.record_id
        existing = self.sudo().search([
            ('investment_record_id', '=', record.id),
            ('split_type', '=', 'renewal_adjustment'),
            ('year_number', '=', renewal_line.year_number),
        ], limit=1)
        if existing:
            return existing
        return self.sudo().create({
            'investment_record_id': record.id,
            'partner_id': record.partner_id.id,
            'referrer_employee_id': record.referrer_employee_id.id,
            'product_id': record.product_id.id,
            'project_id': record.project_id.id,
            'date': renewal_line.due_date or fields.Date.context_today(record),
            'split_type': 'renewal_adjustment',
            'year_number': renewal_line.year_number,
            'total_amount': renewal_line.base_amount or record.amount,
            'company_amount': saved_amount,
            'renewal_designation_paid': designation_paid,
            'renewal_incharge_paid': incharge_paid,
            'renewal_designation_saved': designation_saved,
            'renewal_incharge_saved': incharge_saved,
            'note': note,
        })
