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


def _expense_bill_account(env, vendor, products):
    payable = vendor.with_company(env.company).property_account_payable_id
    if not payable.active:
        raise UserError(_(
            "Vendor %(vendor)s has no active Account Payable. Set it on the contact, under Accounting.",
            vendor=vendor.display_name))
    account = env.company.expense_bill_account_id
    if account:
        return account
    for product in products:
        accounts = product.product_tmpl_id.get_product_accounts()
        for candidate in (accounts.get('expense'), accounts.get('stock_valuation')):
            if candidate and not candidate.active:
                raise UserError(_(
                    "Product %(product)s uses the archived account %(account)s. Set an Expense Account "
                    "in Yard Management > Configuration > Settings, or correct the accounts on the "
                    "product category %(category)s.",
                    product=product.display_name, account=candidate.display_name,
                    category=product.categ_id.display_name))
    return env['account.account']


class YardExpenseLine(models.Model):
    _name = "yard.expense"
    _description = "Yard Expense"
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']
    _rec_name = 'sr_no'

    sr_no = fields.Char(string="Sr No", readonly=True, copy=False, index=True)
    date = fields.Date(string="Date", default=fields.Date.today, tracking=True)
    expense_type_id = fields.Many2one(
        "yard.expense.type",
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
    job_id = fields.Many2one('dev.repair.request', string="Job")
    analytic_account_id = fields.Many2one('account.analytic.account', string="Analytic Account",
                                          compute='_compute_analytic_account_id', store=True, readonly=False,
                                          tracking=True,
                                          help="Taken from the Job. It is applied to every expense line and to the vendor bill.")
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

    yard_expense_line_ids = fields.One2many('yard.expense.line', 'expense_id', string='Expense Lines', copy=True)
    expense_type = fields.Selection([
    ('none', 'None'),
    ('purchase', 'External Part Purchase'),
    ('repair', 'External Repair')
], string="Process Type", default='none')
    
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('sr_no') or vals.get('sr_no') == 'New':
                vals['sr_no'] = self.env['ir.sequence'].next_by_code('yard.expense') or 'New'
        return super(YardExpenseLine, self).create(vals_list)


    # @api.onchange('job_id')
    # def _onchange_job_id(self):
    #     for rec in self:
    #         if rec.job_id:
    #             repair_vals = []
    #             for line in rec.job_id.external_part_purchase_ids:
    #                 repair_vals.append((0, 0, {
    #                     'product_id': line.product_id.id,
    #                     'name': line.product_id.name,
    #                     'quantity': line.qty,
    #                     'price': line.price,
    #                     'account_id': rec.account_id.id,
    #                 }))
    #             rec.yard_expense_line_ids = repair_vals
                
    
    @api.depends('job_id')
    def _compute_analytic_account_id(self):
        for rec in self:
            rec.analytic_account_id = rec.job_id.analytic_account_id or rec.analytic_account_id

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
        if self.filtered(lambda rec: not rec.analytic_account_id):
            raise UserError(_("Please choose a Job with an Analytic Account, or set the Analytic Account. "
                              "Every yard expense is linked to a cost centre."))
        self.state = "confirm"

    def action_to_approve(self):
        self.state = 'to_approve'

    # def action_approve(self):
    #     self.state = 'approved'
    #     for rec in self:
    #         if rec.job_id:
    #             for line in rec.yard_expense_line_ids:
    #                 self.env['external.part.purchase'].sudo().create({
    #                     'model_id': rec.job_id.vehicle_id.id,
    #                     'product_id': line.product_id.id,
    #                     'quantity': line.qty,
    #                     'rate': line.price,
    #                     'repair_request_id': rec.job_id.id,
    #                     'currency_id': line.currency_id.id,
    #                     # Set Unit (UOM) from product if missing or from line if available
    #                     'unit_id': line.product_id.uom_id.id,
    #                 })

    def action_approve(self):
        for rec in self:
            rec.state = 'approved'

            if rec.job_id and rec.expense_type != 'none':

                # For Purchase
                if rec.expense_type == 'purchase':
                    for line in rec.yard_expense_line_ids:
                        self.env['external.part.purchase'].sudo().create({
                            'model_id': rec.job_id.vehicle_id.id,
                            'product_id': line.product_id.id,
                            'quantity': line.qty,
                            'rate': line.price,
                            'repair_request_id': rec.job_id.id,
                            'currency_id': line.currency_id.id,
                            'unit_id': line.product_id.uom_id.id,
                            'yard_expense_id': rec.id,
                        })

                # For Repair
                elif rec.expense_type == 'repair':
                    for line in rec.yard_expense_line_ids:
                        self.env['external.repair'].sudo().create({
                            'maintenance_type': line.product_id.display_name,
                            'maintenances_type': line.product_id.id,
                            'qty': line.qty,
                            'lable_charge': line.price,
                            'repair_request_id': rec.job_id.id,
                            'yard_expense_id': rec.id,
                        })

                
                        




    @api.model
    def company_expense_account(self, vendor, products):
        """Check the bill can post, and return the account for its lines: the
        company's Expense Account when set, otherwise (empty) the product's own
        account, which must be active."""
        return _expense_bill_account(self.env, vendor, products)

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
    #                 'account_id':rec.account_id.id
    #             })]
    #         }
    #         bill = self.env['account.move'].create(bill_vals)
            
    #         rec.bill_id = bill.id
    #         rec.state = 'bill_created'

   

    def action_create_vendor_bill(self):
        for rec in self:
            if not rec.vendor_id:
                raise UserError("Please set a Vendor before creating a bill.")
            if not rec.yard_expense_line_ids:
                raise UserError(_("Please add at least one expense line before creating a bill."))
            if rec.currency_id.is_zero(sum(rec.yard_expense_line_ids.mapped('rate'))):
                raise UserError(_("The expense total is zero. Please enter the unit prices before creating a bill."))

            # The account comes from the product. A payable account on these
            # lines would make Odoo treat them as payment terms: the invoice
            # lines come out empty, the bill totals 0 and it shows as paid.
            account = rec.company_expense_account(rec.vendor_id, rec.yard_expense_line_ids.product_id)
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
                    'analytic_distribution': {str(line.analytic_account_id.id): 100} if line.analytic_account_id else False,
                }) for line in rec.yard_expense_line_ids],
            })

            rec.bill_id = bill.id
            rec.state = 'bill_created'

class YardExpenseType(models.Model):
    _name = "yard.expense.type"
    _description = "Yard Expense Type"

    name = fields.Char(string="Expense Type", required=True)
    product_id = fields.Many2one('product.product', string="Product", required=True)





class YardExpensesLine(models.Model):
    _name = "yard.expense.line"
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']
    _description = "Yard Expense Line"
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
    expense_id = fields.Many2one('yard.expense', string='Yard Expense')
    analytic_account_id = fields.Many2one('account.analytic.account', string="Analytic Account",
                                          compute='_compute_analytic_account_id', store=True, readonly=False)
    expense_type = fields.Selection(related='expense_id.expense_type', string='Process Type')

    @api.depends('expense_id.analytic_account_id')
    def _compute_analytic_account_id(self):
        for line in self:
            line.analytic_account_id = line.expense_id.analytic_account_id

    @api.depends('qty', 'price')
    def _compute_rate(self):
        for rec in self:
            rec.rate = rec.qty * rec.price if rec.qty and rec.price else 0.0

