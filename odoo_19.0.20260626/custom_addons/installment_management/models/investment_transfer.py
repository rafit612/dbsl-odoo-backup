# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class InvestmentTransfer(models.Model):
    _name = 'investment.transfer'
    _description = 'Investment Project/Product Transfer'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'transfer_date desc, id desc'

    name = fields.Char(
        string='Reference',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('New'),
    )
    record_id = fields.Many2one(
        'investment.record',
        string='Investment Contract',
        required=True,
        ondelete='cascade',
        tracking=True,
    )

    # Invoice traceability: every money record that hangs off an investment
    # carries the A2Z voucher, so anything derived from a collection —
    # royalty, commission, journal entry, company/agency/administration split,
    # deduction — can be traced back to the invoice it came from.
    investment_voucher = fields.Char(
        string='A2Z Invoice', related='record_id.maryland_voucher',
        store=True, index=True, readonly=True)
    partner_id = fields.Many2one(
        'res.partner',
        string='Investor',
        required=True,
        tracking=True,
    )
    transfer_type = fields.Selection([
        ('internal_private', 'Company Private Transfer'),
        ('investor_requested', 'Investor Requested Transfer'),
    ], string='Transfer Type', default='internal_private', required=True, tracking=True)
    visible_to_investor = fields.Boolean(
        string='Visible to Investor',
        compute='_compute_visible_to_investor',
        store=True,
        readonly=False,
    )

    old_project_id = fields.Many2one(
        'project.project',
        string='Old Project',
        domain="[('is_real_estate', '=', True)]",
        readonly=True,
    )
    old_product_id = fields.Many2one(
        'product.product',
        string='Old Product',
        readonly=True,
    )
    new_project_id = fields.Many2one(
        'project.project',
        string='New Project',
        required=True,
        domain="[('is_real_estate', '=', True)]",
        tracking=True,
    )
    new_product_id = fields.Many2one(
        'product.product',
        string='New Product',
        domain="[('product_tmpl_id.is_investment_product', '=', True)]",
        tracking=True,
    )
    amount = fields.Monetary(
        string='Transfer Amount',
        currency_field='currency_id',
        readonly=True,
        help='Version 1 supports full investment transfer only.',
    )
    transfer_date = fields.Date(
        string='Transfer Date',
        default=fields.Date.context_today,
        required=True,
        tracking=True,
    )
    effective_date = fields.Date(
        string='Effective Date',
        default=fields.Date.context_today,
        required=True,
        tracking=True,
    )
    reason = fields.Text(required=True)
    schedule_policy = fields.Selection([
        ('no_change', 'Keep Royalty Schedule'),
        ('recalculate_future', 'Recalculate Future Unpaid Lines'),
    ], string='Schedule Policy', default='no_change', required=True)
    old_rule_snapshot = fields.Text(string='Old Royalty Rule Snapshot', readonly=True)
    new_rule_snapshot = fields.Text(string='New Royalty Rule Snapshot', readonly=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
        ('posted', 'Posted'),
        ('cancelled', 'Cancelled'),
    ], default='draft', required=True, tracking=True)
    approved_by = fields.Many2one('res.users', string='Approved By', readonly=True)
    approved_date = fields.Datetime(string='Approved Date', readonly=True)
    note = fields.Text()

    company_id = fields.Many2one(
        'res.company',
        related='record_id.company_id',
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='record_id.currency_id',
        store=True,
        readonly=True,
    )

    @api.depends('transfer_type')
    def _compute_visible_to_investor(self):
        for transfer in self:
            transfer.visible_to_investor = transfer.transfer_type == 'investor_requested'

    @api.onchange('record_id')
    def _onchange_record_id(self):
        for transfer in self:
            transfer._set_contract_defaults()

    @api.onchange('new_product_id')
    def _onchange_new_product_id(self):
        for transfer in self:
            if transfer.new_product_id and transfer.new_product_id.product_tmpl_id.real_estate_project_id:
                transfer.new_project_id = transfer.new_product_id.product_tmpl_id.real_estate_project_id

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('investment.transfer') or _('New')
            record = self.env['investment.record'].browse(vals.get('record_id')) if vals.get('record_id') else False
            if record:
                vals.setdefault('partner_id', record.partner_id.id)
                vals.setdefault('old_project_id', (record.internal_project_id or record.project_id).id)
                vals.setdefault('old_product_id', (record.internal_product_id or record.product_id).id)
                vals.setdefault('amount', record.amount)
                vals.setdefault('old_rule_snapshot', self._snapshot_rule(record, record.product_id))
                new_product = self.env['product.product'].browse(vals.get('new_product_id')) if vals.get('new_product_id') else False
                vals.setdefault('new_rule_snapshot', self._snapshot_rule(record, new_product))
        return super().create(vals_list)

    @api.constrains('amount', 'record_id')
    def _check_full_transfer_amount(self):
        for transfer in self:
            if transfer.record_id and transfer.amount != transfer.record_id.amount:
                raise ValidationError(_('Version 1 supports full investment transfer only.'))

    @api.constrains('transfer_type', 'record_id', 'partner_id')
    def _check_investor_visible_transfer_allowed(self):
        for transfer in self:
            if (
                transfer.transfer_type == 'investor_requested'
                and transfer.record_id
                and not transfer.record_id._is_investor_transfer_allowed(transfer.partner_id)
            ):
                raise ValidationError(_(
                    'Investor-visible transfers are not allowed for %(investor)s on %(contract)s. '
                    'Allow it on the investor, project, or product rule first.'
                ) % {
                    'investor': transfer.partner_id.display_name,
                    'contract': transfer.record_id.display_name,
                })

    def action_submit(self):
        for transfer in self.filtered(lambda item: item.transfer_type == 'investor_requested'):
            if not transfer.record_id._is_investor_transfer_allowed(transfer.partner_id):
                raise UserError(_('Investor-visible transfer is not allowed for this investor/contract.'))
        self.filtered(lambda transfer: transfer.state == 'draft').write({'state': 'submitted'})

    def action_approve(self):
        if not self.env.user.has_group('installment_management.group_investment_manager'):
            raise UserError(_('Only Investment Managers can approve transfers.'))
        now = fields.Datetime.now()
        for transfer in self:
            if transfer.state not in ('submitted', 'draft'):
                raise UserError(_('Only draft/submitted transfers can be approved.'))
            transfer.write({
                'state': 'approved',
                'approved_by': self.env.user.id,
                'approved_date': now,
            })

    def action_reject(self):
        if not self.env.user.has_group('installment_management.group_investment_manager'):
            raise UserError(_('Only Investment Managers can reject transfers.'))
        self.filtered(lambda transfer: transfer.state in ('draft', 'submitted', 'approved')).write({'state': 'rejected'})

    def action_cancel(self):
        self.filtered(lambda transfer: transfer.state != 'posted').write({'state': 'cancelled'})

    def action_post_transfer(self):
        for transfer in self:
            transfer._post_transfer()

    def _post_transfer(self):
        self.ensure_one()
        if self.state != 'approved':
            raise UserError(_('Only approved transfers can be posted.'))

        record = self.record_id
        if self.transfer_type == 'internal_private':
            record.write({
                'internal_project_id': self.new_project_id.id,
                'internal_product_id': self.new_product_id.id if self.new_product_id else False,
            })
            message = _('Private internal transfer posted. Investor-visible project/product were not changed.')
        else:
            if not record._is_investor_transfer_allowed(self.partner_id):
                raise UserError(_('Investor-visible transfer is not allowed for this investor/contract.'))
            record.write({
                'project_id': self.new_project_id.id,
                'product_id': self.new_product_id.id if self.new_product_id else record.product_id.id,
                'internal_project_id': self.new_project_id.id,
                'internal_product_id': self.new_product_id.id if self.new_product_id else record.internal_product_id.id,
            })
            message = _('Investor-visible transfer posted.')

        if self.schedule_policy == 'recalculate_future':
            record._generate_royalty_schedule(
                force=True,
                from_date=self.effective_date,
                product=self.new_product_id or record.product_id,
                transfer=self,
            )
            message += _(' Future unpaid royalty lines were recalculated.')

        self.write({'state': 'posted'})
        record.message_post(body='%s<br/>%s' % (message, self.reason or ''))

    def _set_contract_defaults(self):
        self.ensure_one()
        if not self.record_id:
            return
        record = self.record_id
        self.partner_id = record.partner_id
        self.old_project_id = record.internal_project_id or record.project_id
        self.old_product_id = record.internal_product_id or record.product_id
        self.amount = record.amount

    @api.model
    def _snapshot_rule(self, record, product=False):
        product = product or record.product_id
        if not product:
            return _(
                'Amount: %(amount)s\nProject: %(project)s\nLegacy Tier: %(tier)s\nDuration Years: %(duration)s'
            ) % {
                'amount': record.amount or 0.0,
                'project': record.project_id.display_name if record.project_id else '',
                'tier': record.tier_id.display_name if record.tier_id else '',
                'duration': record.duration_years or 0,
            }
        tmpl = product.product_tmpl_id
        project = tmpl.real_estate_project_id or record.project_id
        return _(
            'Product: %(product)s\nProject: %(project)s\nImplementation: %(impl)s %(impl_unit)s\n'
            'Interval: %(interval)s %(interval_unit)s\nTenure: %(tenure)s %(tenure_unit)s\n'
            'Royalty Type: %(royalty_type)s\nAnnual Percent: %(percent)s\nFixed Amount: %(fixed)s\n'
            'Investor Transfer: %(transfer)s'
        ) % {
            'product': product.display_name,
            'project': project.display_name if project else '',
            'impl': record.implementation_duration or 0,
            'impl_unit': record.implementation_duration_unit or '',
            'interval': record.royalty_interval_value or 0,
            'interval_unit': record.royalty_interval_unit or '',
            'tenure': record.royalty_tenure_value or 0,
            'tenure_unit': record.royalty_tenure_unit or 'years',
            'royalty_type': record.royalty_type or 'percent',
            'percent': record.royalty_percentage or 0.0,
            'fixed': record.fixed_royalty_amount or 0.0,
            'transfer': _('Allowed') if record._is_investor_transfer_allowed() else _('Blocked'),
        }
