# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import models, fields, api
from odoo.exceptions import ValidationError
from datetime import date
from odoo.exceptions import UserError
from dateutil.relativedelta import relativedelta


class WorkshopQuotationContract(models.Model):
    _name = 'workshop.quotation.contract'
    _description = 'Workshop Quotation Contract'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'sequence_no'

    sequence_no = fields.Char(string="Contract #", required=True, copy=False, readonly=True,
                              default='New', tracking=True)
    partner_id = fields.Many2one('res.partner', string="Customer", required=True, tracking=True)
    create_date = fields.Datetime(string="Created On", readonly=True, default=fields.Datetime.now)
    start_date = fields.Date(string="Start Date", default=fields.Date.today, tracking=True)
    end_date = fields.Date(string="End Date", tracking=True)
    pricelist_id = fields.Many2one("product.pricelist", string="PriceList", tracking=True)
    payment_term_id = fields.Many2one('account.payment.term', string="Payment Terms", tracking=True)
    currency_id = fields.Many2one('res.currency', string="Currency", required=True,
                                  default=lambda self: self.env.company.currency_id, tracking=True)
    note = fields.Html(string='Notes')
    type_id = fields.Many2one('contract.type', string='Type', tracking=True)
    description = fields.Html(string='Terms and Condition')
    state = fields.Selection(
        [('draft', 'Draft'), ('confirm', 'Confirm'), ('approved', 'Approved'), ('close', 'Closed'),
         ('expired', 'Expired')],
        default='draft', string='Status', tracking=True)

    line_ids = fields.One2many('workshop.contract.line', 'contract_id', string="Contract Lines")
    sale_order_ids = fields.One2many('sale.order', 'contract_id', string="Sale Orders", copy=False, tracking=True)
    sale_order_id = fields.Many2one('sale.order', string="Sale Order", copy=False, tracking=True)
    project_duration_value = fields.Integer(string="Project Duration", compute="_compute_duration", store=True)
    project_duration_unit = fields.Selection(
        [
            ('days', 'Days'),
            ('months', 'Months'),
            ('years', 'Years'),
        ],
        string="Duration Unit",
        compute="_compute_duration",
        store=True
    )

    # @api.constrains('end_date')
    # def _check_end_date(self):
    #     for rec in self:
    #         if rec.end_date and rec.end_date <= date.today():
    #             raise ValidationError("End Date must be greater than today's date.")

    @api.depends('start_date', 'end_date')
    def _compute_duration(self):
        for rec in self:
            rec.project_duration_value = 0
            rec.project_duration_unit = False
            if rec.start_date and rec.end_date and rec.end_date > rec.start_date:
                delta = relativedelta(rec.end_date, rec.start_date)

                if delta.years > 0:
                    rec.project_duration_value = delta.years
                    rec.project_duration_unit = 'years'
                elif delta.months > 0:
                    rec.project_duration_value = delta.months
                    rec.project_duration_unit = 'months'
                else:
                    rec.project_duration_value = (rec.end_date - rec.start_date).days+1
                    rec.project_duration_unit = 'days'

    def action_create_sale_order(self):
        """Create Sale Order from Contract"""
        for contract in self:

            # prepare order lines
            line_vals = []
            for line in contract.line_ids:
                line_vals.append((0, 0, {
                    'product_id': line.product_id.id,
                    'name': line.product_id.display_name or line.name,
                    'product_uom_qty': line.quantity,
                    'price_unit': line.price_unit,
                    'tax_ids': [(6, 0, line.tax_ids.ids)],
                }))

            so_vals = {
                'partner_id': contract.partner_id.id,
                'date_order': fields.Date.today(),
                'validity_date': contract.end_date,
                'pricelist_id': contract.pricelist_id.id,
                'payment_term_id': contract.payment_term_id.id,
                'currency_id': contract.currency_id.id,
                'order_line': line_vals,
                'contract_id': contract.id,
                'description': contract.note or '',
                'note': contract.description or '',
                'project_duration_value': contract.project_duration_value,
                'project_duration_unit': contract.project_duration_unit,
            }

            sale_order = self.env['sale.order'].create(so_vals)
            contract.sale_order_id = sale_order.id

    def action_update_sale_order(self):
        for contract in self:
            if not contract.sale_order_id:
                raise UserError("No Sale Order found to update.")
            sale_order = contract.sale_order_id

            sale_order.order_line.unlink()

            product_map = {}
            for l in contract.line_ids:
                if l.product_id.id in product_map:
                    product_map[l.product_id.id]['product_uom_qty'] += l.quantity
                else:
                    product_map[l.product_id.id] = {
                        'product_id': l.product_id.id,
                        'name': l.product_id.display_name or l.name,
                        'product_uom_qty': l.quantity,
                        'price_unit': l.price_unit,
                        'tax_ids': [(6, 0, l.tax_ids.ids)],
                    }
            new_lines = [(0, 0, vals) for vals in product_map.values()]
            sale_order.write({'order_line': new_lines})

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('sequence_no', 'New') == 'New':
                vals['sequence_no'] = self.env['ir.sequence'].next_by_code('workshop.quotation.contract') or 'New'
        return super(WorkshopQuotationContract, self).create(vals_list)

    def action_approved(self):
        self.state = 'approved'

    def action_close(self):
        self.state = 'close'

    sale_order_count = fields.Integer(string="Sale Order Count", compute="_compute_sale_order_count")

    def _compute_sale_order_count(self):
        for rec in self:
            rec.sale_order_count = len(rec.sale_order_ids)

    def action_view_sale_orders(self):
        self.ensure_one()
        order_ids = self.sale_order_ids.ids
        action = self.env.ref("sale.action_orders").sudo().read()[0]

        if len(order_ids) > 1:
            action['domain'] = [('id', 'in', order_ids)]
        elif len(order_ids) == 1:
            action['views'] = [(self.env.ref('sale.view_order_form').id, 'form')]
            action['res_id'] = order_ids[0]
        else:
            # No SO → just close
            return {'type': 'ir.actions.act_window_close'}

        return action

    def action_confirm_contract(self):
        for rec in self:
            if not rec.line_ids:
                raise UserError("Cannot confirm contract without lines.")
            rec.state = 'confirm'

    attachment_count = fields.Integer(string='Attachment Total Count', compute='_compute_attachment_count')

    def _compute_attachment_count(self):
        for rec in self:
            rec.attachment_count = self.env['ir.attachment'].search_count([
                ('res_model', '=', self._name),
                ('res_id', '=', rec.id)
            ])

    def action_view_attachments(self):
        self.ensure_one()
        Attachment = self.env['ir.attachment']
        attachments = Attachment.search([
            ('res_model', '=', self._name),
            ('res_id', '=', self.id)
        ])
        if not attachments:
            return {'type': 'ir.actions.act_window_close'}
        action = self.env["ir.actions.actions"]._for_xml_id('base.action_attachment')
        action['domain'] = [
            ('res_model', '=', self._name),
            ('res_id', '=', self.id)
        ]
        if len(attachments) == 1:
            action['views'] = [(self.env.ref('base.view_attachment_form').id, 'form')]
            action['res_id'] = attachments.id

        return action


class WorkshopContractLine(models.Model):
    _name = 'workshop.contract.line'
    _description = 'Workshop Contract Line'

    contract_id = fields.Many2one('workshop.quotation.contract', string="Contract")
    product_id = fields.Many2one('product.product', string="Product", required=True)
    quantity = fields.Float(string="Quantity", default=1.0)
    product_uom_id = fields.Many2one('uom.uom',string='UoM',required=True)
    price_unit = fields.Float(string="Unit Price")
    tax_ids = fields.Many2many('account.tax', string="Taxes")
    amount = fields.Monetary(string="Amount", compute='_compute_amount', store=True)
    currency_id = fields.Many2one('res.currency', related='contract_id.currency_id', store=True, readonly=True)

    @api.depends('quantity', 'price_unit', 'tax_ids')
    def _compute_amount(self):
        for line in self:
            taxes = line.tax_ids.compute_all(
                line.price_unit, line.currency_id, line.quantity
            )
            line.amount = taxes['total_included']

    @api.onchange('product_id')
    def _onchange_product_id(self):
        for line in self:
            if line.product_id:
                line.price_unit = line.product_id.lst_price
                line.tax_ids = line.product_id.taxes_id
                taxes = line.tax_ids.compute_all(
                    line.price_unit, line.currency_id, line.quantity
                )
                line.amount = taxes['total_included']

    @api.onchange('price_unit', 'quantity', 'tax_ids')
    def _onchange_amount(self):
        for line in self:
            if line.price_unit and line.quantity:
                taxes = line.tax_ids.compute_all(
                    line.price_unit, line.currency_id, line.quantity
                )
                line.amount = taxes['total_included']
            else:
                line.amount = 0.0



