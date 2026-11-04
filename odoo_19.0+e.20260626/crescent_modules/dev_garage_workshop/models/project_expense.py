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


class ProjectExpenseLine(models.Model):
    _name = "project.expense"
    _description = "Project Expense"
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']
    _rec_name = 'project_id'

    project_id = fields.Many2one(
        "project.project",
        string="Project",
        ondelete="cascade",
        tracking=True
    )
    sr_no = fields.Char(string="Sr No", readonly=True, copy=False, index=True)
    date = fields.Date(string="Date", default=fields.Date.today, tracking=True)
    expense_type_id = fields.Many2one(
        "project.expense.type",
        string="Expense Type",
        tracking=True, required=True
    )
    trip_id = fields.Many2one(
        "fleet.vehicle.log.contract",
        string="Trip",
        ondelete="cascade",
        tracking=True
    )
    vendor_id = fields.Many2one(
        "res.partner",
        string="Vendor",
        tracking=True, required=True
    )

    quantity = fields.Float(string="Quantity", default=1.0, tracking=True)
    price = fields.Monetary(string="Unit Price", currency_field="currency_id", tracking=True, required=True)
    rate = fields.Monetary(string="Total Amount", store=True, compute="_compute_rate",
                           currency_field="currency_id", tracking=True)

    project_line_ids = fields.One2many('project.line', 'project_id', string='Project Lines')
    pass_vehicle_id = fields.Many2one('fleet.vehicle', string="Pass Vehicle")
    pass_employee_id = fields.Many2one('hr.employee', string="Pass Employee")

    @api.onchange('trip_id')
    def _onchange_trip(self):
        if self.trip_id:
            if self.trip_id.vehicle_id:
                self.pass_vehicle_id = self.trip_id.vehicle_id.id
            if self.trip_id.employee_id:
                self.pass_employee_id = self.trip_id.employee_id.id

    @api.onchange('pass_vehicle_id', 'pass_employee_id')
    def _onchange_pass_vehicle_employee(self):
        for line in self.project_line_ids:
            if self.pass_vehicle_id:
                line.vehicle_id = self.pass_vehicle_id
            if self.pass_employee_id:
                line.employee_id = self.pass_employee_id

    # @api.onchange('pass_employee_id')
    # def _onchange_pass_employee_id(self):
    #     if self.pass_employee_id and self.pass_employee_id.vehicle_id:
    #         self.pass_vehicle_id = self.pass_employee_id.vehicle_id.id
    
    @api.depends('quantity', 'price', 'project_line_ids.rate')
    def _compute_rate(self):
        for line in self:
            if line.project_line_ids:
                line.rate = sum(line.project_line_ids.mapped('rate'))
            else:
                line.rate = (line.quantity or 0.0) * (line.price or 0.0)
            
            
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
    bill_attachment = fields.Binary("Bill PDF")
    expense_for = fields.Selection([
        ('project', 'Project'),
        ('trip', 'Trip'),
    ], string="Expense For")

    account_id = fields.Many2one('account.account',string='Account')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:

            # Auto set expense_for
            if vals.get("project_id"):
                vals["expense_for"] = "project"
            elif vals.get("trip_id"):
                vals["expense_for"] = "trip"

            # Dynamic Sequence
            if not vals.get('sr_no'):
                if vals.get("expense_for") == "trip":
                    vals['sr_no'] = self.env['ir.sequence'].next_by_code(
                        'trip.expense'
                    ) or _('New')

                elif vals.get("expense_for") == "project":
                    vals['sr_no'] = self.env['ir.sequence'].next_by_code(
                        'project.expense'
                    ) or _('New')

                else:
                    vals['sr_no'] = _('New')

        return super(ProjectExpenseLine, self).create(vals_list)


    # @api.constrains('price')
    # def _check_price_positive(self):
    #     for rec in self:
    #         if rec.price <= 0:
    #             raise ValidationError("Price value must be greater than zero.")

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

    # def action_create_vendor_bill(self):
    #     for rec in self:
    #         if not rec.vendor_id:
    #             raise UserError("Please set a Vendor before creating a bill.")
    #         if not rec.expense_type_id or not rec.expense_type_id.product_id:
    #             raise UserError("Please set a Product in Expense Type before creating a bill.")

    #         bill_vals = {
    #             'move_type': 'in_invoice',
    #             'partner_id': rec.vendor_id.id,
    #             'invoice_date': fields.Date.today(),
    #             'invoice_line_ids': [(0, 0, {
    #                 'product_id': rec.expense_type_id.product_id.id,
    #                 'name': rec.expense_type_id.name,
    #                 'quantity': rec.quantity,
    #                 'price_unit': rec.price,
    #                 'account_id':rec.account_id.id,
    #             })]
    #         }
    #         bill = self.env['account.move'].create(bill_vals)
    #        # bill.action_post()
    #         rec.bill_id = bill.id
    #         rec.state = 'bill_created'

    def action_create_vendor_bill(self):
        for rec in self:
            if not rec.vendor_id:
                raise UserError("Please set a Vendor before creating a bill.")
            
            invoice_lines = []
            if rec.project_line_ids:
                for line in rec.project_line_ids:
                    invoice_lines.append((0, 0, {
                        'product_id': line.product_id.id,
                        'name': line.product_id.name,
                        'quantity': line.qty,
                        'price_unit': line.price,
                        'account_id': rec.account_id.id,
                        'project_id': line.project_project_id.id,
                    }))
            else:
                if not rec.expense_type_id or not rec.expense_type_id.product_id:
                    raise UserError("Please set a Product in Expense Type before creating a bill.")
                invoice_lines.append((0, 0, {
                    'product_id': rec.expense_type_id.product_id.id,
                    'name': rec.expense_type_id.name,
                    'quantity': rec.quantity,
                    'price_unit': rec.price,
                    'account_id': rec.account_id.id,
                    'project_id': rec.project_id.id,
                }))

            bill_vals = {
                'move_type': 'in_invoice',
                'partner_id': rec.vendor_id.id,
                'invoice_date': fields.Date.today(),
                'invoice_line_ids': invoice_lines,
            }
            bill = self.env['account.move'].create(bill_vals)
            
            rec.bill_id = bill.id
            rec.state = 'bill_created'


class ProjectExpenseType(models.Model):
    _name = "project.expense.type"
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']
    _description = "Project Expense Type"

    name = fields.Char(string="Expense Type", required=True)
    product_id = fields.Many2one('product.product', string="Product", required=True)


class ProjectLine(models.Model):
    _name = "project.line"
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']
    _description = "Project Line"
    # _rec_name = 'name'

    product_id = fields.Many2one('product.product', string="Product", required=True)
    project_project_id = fields.Many2one('project.project', string="Project")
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
    project_id = fields.Many2one('project.expense', string='Project Expense')

    # @api.onchange('employee_id')
    # def _onchange_employee_id(self):
    #     if self.employee_id and self.employee_id.vehicle_id:
    #         self.vehicle_id = self.employee_id.vehicle_id.id

    @api.depends('qty', 'price')
    def _compute_rate(self):
        for rec in self:
            rec.rate = rec.qty * rec.price if rec.qty and rec.price else 0.0



