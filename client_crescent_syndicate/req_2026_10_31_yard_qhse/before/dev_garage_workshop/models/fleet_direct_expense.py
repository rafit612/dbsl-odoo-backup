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
from odoo.exceptions import UserError

class FleetDirectExpense(models.Model):
    _name = 'fleet.direct.expense'
    _description = 'Fleet Direct Expense'
    _inherit = ['portal.mixin', 'product.catalog.mixin', 'mail.thread', 'mail.activity.mixin', 'utm.mixin']

    
    sr_no = fields.Char(string="Sr No", readonly=True, copy=False, index=True)
    # name = fields.Char(string="Trans #" , required=True , tracking=1)
    cost_center_id = fields.Many2one('account.analytic.account', string='Cost Center')
    vendor_id = fields.Many2one('res.partner', string='Vendor')
    iou_account_id = fields.Many2one('account.account', string='IOU Account')
    date = fields.Date(string='Date',required=True)
    mode = fields.Selection([
        ('cash', 'Cash'),
        ('bank', 'Bank'),
        ('payroll', 'Payroll'),
    ], string='Mode' , required=True)


    expense_line_ids = fields.One2many('fleet.direct.expense.line', 'expense_id', string='Expense Lines')
    bill_id = fields.Many2one('account.move', string='Vendor Bill', readonly=True, copy=False)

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
            if not rec.iou_account_id:
                raise UserError("Please set an IOU Account before creating a bill.")
            if not rec.expense_line_ids:
                raise UserError("Please add at least one expense line before creating a bill.")
            invoice_lines = []
            for line in rec.expense_line_ids:
                vals = {
                    'name': line.remarks or line.cost_code or '/',
                    'quantity': line.quantity,
                    'price_unit': line.unit_price,
                    'account_id': rec.iou_account_id.id,
                }
                if rec.cost_center_id:
                    vals['analytic_distribution'] = {str(rec.cost_center_id.id): 100}

                invoice_lines.append((0, 0, vals))

            bill_vals = {
                'move_type': 'in_invoice',
                'partner_id': rec.vendor_id.id,
                'invoice_date': fields.Date.today(),
                'invoice_line_ids': invoice_lines,
            }
            bill = self.env['account.move'].create(bill_vals)
            
            rec.bill_id = bill.id
            rec.state = 'bill_created'

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('sr_no') or vals.get('sr_no') == 'New':
                vals['sr_no'] = self.env['ir.sequence'].next_by_code('fleet.direct.expense') or 'New'
        return super(FleetDirectExpense, self).create(vals_list)


class FleetDirectExpenseLine(models.Model):
    _name = 'fleet.direct.expense.line'
    _description = 'Fleet Direct Expense Line'

    expense_id = fields.Many2one('fleet.direct.expense', string='Expense Ref')
    serial_no = fields.Integer(string='S.No')
    vehicle_no = fields.Char(string='Vehicle #')
    cost_code = fields.Char(string='Description')
    quantity = fields.Float(string='Quantity')
    unit_price = fields.Float(string='Unit Price')
    amount = fields.Float(string='Total Amount', compute='_compute_amount', store=True)
    remarks = fields.Char(string='Remarks')         

    @api.depends('quantity', 'unit_price')
    def _compute_amount(self):
        for rec in self:
            rec.amount = rec.quantity * rec.unit_price


