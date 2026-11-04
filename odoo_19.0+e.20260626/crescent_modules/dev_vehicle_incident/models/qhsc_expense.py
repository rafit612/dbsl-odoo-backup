# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError


class QhscExpenseLine(models.Model):
    _name = "qhsc.expense"
    _description = "QHSE Expense"
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']
    _rec_name = 'sr_no'

    sr_no = fields.Char(string="Sr No", readonly=True, copy=False, index=True)
    date = fields.Date(string="Date", default=fields.Date.today, tracking=True)
    expense_type_id = fields.Many2one(
        "qhsc.expense.type",
        string="Expense Type",
        tracking=True
    )
    vendor_id = fields.Many2one(
        "res.partner",
        string="Vendor",
        tracking=True, required=True
    )

    quantity = fields.Float(string="Quantity", default=1.0, tracking=True)
    price = fields.Monetary(string="Unit Price", currency_field="currency_id", tracking=True, required=True)
    rate = fields.Monetary(string="Total Amount", compute="_compute_rate", store=True,
                           currency_field="currency_id", tracking=True)
    currency_id = fields.Many2one(
        'res.currency',
        string="Currency",
        default=lambda self: self.env.company.currency_id.id
    )
    bill_id = fields.Many2one('account.move', string="Vendor Bill", readonly=True, copy=False)
    state = fields.Selection([
        ('draft', 'New'),
        ('confirm', 'Confirmed'),
        ('to_approve', 'To Manager Approval'),
        ('approved', 'Approved'),
        ('bill_created', 'Bill Created'),
        ('not_paid', 'Not Paid'),
        ('paid', 'Paid'),
        ('cancel', 'Cancelled')
    ], string="Status", default="draft", tracking=True)
    
    
    vehicle_id = fields.Many2one('fleet.vehicle' , string='Vehicle#')

    account_id = fields.Many2one('account.account',string='Account')

    line_ids = fields.One2many('qhse.line', 'qhse_id', string='Lines')
    
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('sr_no') or vals.get('sr_no') == 'New':
                vals['sr_no'] = self.env['ir.sequence'].next_by_code('qhsc.expense') or 'New'
        return super(QhscExpenseLine, self).create(vals_list)


    @api.depends('quantity', 'price')
    def _compute_rate(self):
        for rec in self:
            rec.rate = rec.quantity * rec.price if rec.quantity and rec.price else 0.0

    # @api.constrains('price', 'quantity')
    # def _check_price_quantity(self):
    #     for rec in self:
    #         if rec.price <= 0:
    #             raise ValidationError(_("Unit Price must be greater than 0."))
    #         if rec.quantity <= 0:
    #             raise ValidationError(_("Quantity must be greater than 0."))

    def action_confirm(self):
        self.state = "confirm"

    def action_to_approve(self):
        self.state = 'to_approve'

    def action_approve(self):
        self.state = 'approved'

    def action_not_paid(self):
        self.state = 'not_paid'

    def action_paid(self):
        self.state = 'paid'

    def action_cancel(self):
        self.state = 'cancel'

    def action_reset_draft(self):
        self.state = 'draft'

    def action_create_vendor_bill(self):
        for rec in self:
            if not rec.vendor_id:
                raise UserError("Please set a Vendor before creating a bill.")
            if not rec.line_ids:
                raise UserError(_("Please add at least one expense line before creating a bill."))
            if rec.currency_id.is_zero(sum(rec.line_ids.mapped('rate'))):
                raise UserError(_("The expense total is zero. Please enter the unit prices before creating a bill."))

            # The account comes from the product. A payable account on these
            # lines would make Odoo treat them as payment terms: the invoice
            # lines come out empty, the bill totals 0 and it shows as paid.
            account = self.env['yard.expense'].company_expense_account(rec.vendor_id, rec.line_ids.product_id)
            bill = self.env['account.move'].create({
                'move_type': 'in_invoice',
                'partner_id': rec.vendor_id.id,
                'invoice_date': fields.Date.today(),
                'ref': rec.sr_no,
                'invoice_origin': rec.sr_no,
                'invoice_line_ids': [(0, 0, {
                    'product_id': line.product_id.id,
                    'name': line.product_id.name,
                    'quantity': line.qty,
                    'price_unit': line.price,
                    **({'account_id': account.id} if account else {}),
                }) for line in rec.line_ids],
            })

            rec.bill_id = bill.id
            rec.state = 'bill_created'


class QHSCExpenseType(models.Model):
    _name = "qhsc.expense.type"
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']
    _description = "Project Expense Type"

    name = fields.Char(string="Expense Type", required=True)
    product_id = fields.Many2one('product.product', string="Product", required=True)


class QHSELine(models.Model):
    _name = "qhse.line"
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']
    _description = "QHSE Line"
    # _rec_name = 'name'

    product_id = fields.Many2one('product.product', string="Product", required=True)
    vehicle_id = fields.Many2one('fleet.vehicle', string="Vehicle")
    employee_id = fields.Many2one('hr.employee', string="Employee")
    qty = fields.Float(string="Quantity", default=1.0, tracking=True)
    price = fields.Monetary(string="Unit Price", currency_field="currency_id", tracking=True, required=True)
    rate = fields.Monetary(string="Total Amount", compute="_compute_rate", store=True,
                           currency_field="currency_id", tracking=True)
    currency_id = fields.Many2one(
        'res.currency',
        string="Currency",
        default=lambda self: self.env.company.currency_id.id
    )
    qhse_id = fields.Many2one('qhsc.expense', string='Expense')

    @api.depends('qty', 'price')
    def _compute_rate(self):
        for rec in self:
            rec.rate = rec.qty * rec.price if rec.qty and rec.price else 0.0
    

