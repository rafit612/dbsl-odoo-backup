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
from datetime import datetime
from odoo.exceptions import ValidationError
from bs4 import BeautifulSoup
from dateutil.relativedelta import relativedelta


class part_issue(models.Model):
    _name = "part.issue"
    _inherit = ['portal.mixin', 'mail.thread.cc', 'mail.activity.mixin', 'utm.mixin']
    _order = 'id desc'
    _description = "Part Issue"
    
    
    name = fields.Char('Name', copy=False)
    mode_type = fields.Selection([('issue','Issue')], default="issue", string='Mode')
    item_type = fields.Selection([('parts','parts')], default="parts", string='Item Type')
    workshop = fields.Char(string='WorkShop')
    date = fields.Date(string='Date')
    remark = fields.Text(string='Remark')
    job_card_id = fields.Many2one('dev.repair.request', string='Job', tracking=2)
    vehicle_id = fields.Many2one('fleet.vehicle.model', string='Vehicle old', tracking=2, )
    active_vehicle_ids = fields.Many2many('fleet.vehicle.model', string='Active Vehicles old')
    
    new_vehicle_id = fields.Many2one('fleet.vehicle', string='Vehicle', tracking=2)
    domain_vehicle_ids = fields.Many2many('fleet.vehicle', string='Active Vehicles', compute='_compute_active_vehicles')
    slip = fields.Char(string='Slip')
    part_issue_ids = fields.One2many('part.issue.line','part_issue_id', string='Part Issue Line')
    state = fields.Selection([('draft','Draft'),('done','Done')], default="draft", string='State')
    move_ids = fields.Many2many('stock.move', string='Moves', copy=False)
    is_internal_transfer_created = fields.Boolean(
        string="Internal Transfer Created",
        default=False,
        copy=False
    )
    user_id = fields.Many2one('res.users', string='Responsible', default=lambda self: self.env.user)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)
    total_part_cost = fields.Float(string='Total Part Cost', compute='_compute_total_part_cost')
    journal_entry_count = fields.Integer(string="Journal Entry Count", compute='_compute_journal_entry_count')
    invoice_count = fields.Integer(string="Invoice Count", compute='_compute_invoice_count')

    @api.depends()
    def _compute_active_vehicles(self):
        active_jobs = self.env['dev.repair.request'].search(
            [('state', 'not in', ['done', 'cancel'])]
        )
        vehicles = active_jobs.mapped('vehicle_id')

        for rec in self:
            rec.domain_vehicle_ids = vehicles

    @api.depends('part_issue_ids.amount')
    def _compute_total_part_cost(self):
        for rec in self:
            rec.total_part_cost = sum(rec.part_issue_ids.mapped('amount'))
            
    entry_ids = fields.Many2many('account.move', 'part_issue_entry_rel', 'part_issue_id', 'move_id', string='Journal Entries', copy=False)

    def _compute_journal_entry_count(self):
        for rec in self:
            rec.journal_entry_count = len(rec.entry_ids)

    def action_view_journal_entries(self):
        self.ensure_one()
        account_moves = self.entry_ids
        action = self.env.ref('account.action_move_journal_line').read()[0]
        if len(account_moves) > 1:
            action['domain'] = [('id', 'in', account_moves.ids)]
        elif len(account_moves) == 1:
            action['views'] = [(self.env.ref('account.view_move_form').id, 'form')]
            action['res_id'] = account_moves.id
        else:
            action = {'type': 'ir.actions.act_window_close'}
        return action

    invoice_ids = fields.Many2many('account.move', 'part_issue_invoice_rel', 'part_issue_id', 'move_id', string='Invoices', copy=False)

    def _compute_invoice_count(self):
        for rec in self:
            rec.invoice_count = len(rec.invoice_ids)

    def action_view_invoices(self):
        """ Open the invoices related to this Part Issue. """
        self.ensure_one()
        invoices = self.invoice_ids
        
        action = self.env.ref('account.action_move_out_invoice_type').read()[0]
        if len(invoices) > 1:
            action['domain'] = [('id', 'in', invoices.ids)]
        elif len(invoices) == 1:
            action['views'] = [(self.env.ref('account.view_move_form').id, 'form')]
            action['res_id'] = invoices.id
        else:
            action = {'type': 'ir.actions.act_window_close'}
        return action
    

    def action_internal_transfer_view(self):
        move_ids = self.mapped('move_ids')
        action = self.env.ref('stock.stock_move_action').read()[0]
        if len(move_ids) >= 1:
            action['views'] = [(self.env.ref('stock.view_move_tree').id,'list')]
            action['domain'] = [('id', 'in', move_ids.ids)]
            action['context'] = {'group_by':'product_id'}
        else:
            action = {'type': 'ir.actions.act_window_close'}
        return action

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'part.issue'
                ) or '/'

        requests = super(part_issue, self).create(vals_list)
#        for request in requests:
#            if request.customer_id and request.customer_id not in request.message_partner_ids:
#                request.message_subscribe([request.customer_id.id])

        return requests
#    
        
    
    @api.onchange('new_vehicle_id')
    def onchange_vehicle_id(self):
        if self.new_vehicle_id:
            self.vehicle_id = self.new_vehicle_id.model_id and self.new_vehicle_id.model_id.id or False
            job_card = self.env['dev.repair.request'].search([
                ('vehicle_id', '=', self.new_vehicle_id.id),
                ('state', 'not in', ['done', 'cancel'])
            ], limit=1)
            # The job card is optional: without one, the parts typed in stay.
            self.job_card_id = job_card.id if job_card else False

    @api.onchange('job_card_id')
    def onchange_job_card_id(self):
        """ When a job card is selected, auto-populate the related vehicle and parts. """
        if self.job_card_id:
            self.new_vehicle_id = self.job_card_id.vehicle_id and self.job_card_id.vehicle_id.id or False
            self.vehicle_id = self.job_card_id.product_id and self.job_card_id.product_id.id or False
            self.part_issue_ids = [(5, 0, 0)]
            line_vals = []
            if self.job_card_id.product_lines:
                for line in self.job_card_id.product_lines:
                    price_unit = line.product_id and line.product_id.standard_price or 0
                    amount = line.quantity * price_unit
                    line_vals.append((0, 0, {
                        'part_code': line.product_id.default_code,
                        'product_id': line.product_id.id,
                        'quantity': line.quantity,
                        'unit_id': line.uom_id.id,
                        'unit_price': price_unit,
                        'amount': amount,
                    }))
                self.part_issue_ids = line_vals
        else:
            self.part_issue_ids = [(5, 0, 0)]

                
            
        
    def action_done(self):
        """ Finalize stock moves and create Invoice OR Account Category based on Category. """
        print("DEBUG: action_done triggered for Part Issue:", self.name)
        self.action_create_internal_transfer()
        self.state = 'done'

        # DYNAMIC FLOW: Distinguish between Customer Billable vs Internal Expense
        # Billable parts have an Income Account set on the Product or its Category.
        
        billable_lines = self.env['part.issue.line']
        entry_lines = self.env['part.issue.line']
        
        for line in self.part_issue_ids:
            # Check if this category/product is set up for Sales (has an Income Account)
            # We use Income account to decide if it's Billable vs Internal
            is_billable = line.product_id.property_account_income_id or \
                         line.product_id.categ_id.property_account_income_categ_id
            
            # Only a job card has a customer to bill.
            if is_billable and self.job_card_id:
                billable_lines |= line
            else:
                entry_lines |= line

        analytic = self.job_card_id.analytic_account_id
        distribution = {str(analytic.id): 100} if analytic else False

        # 1. Create Invoice for billable items
        if billable_lines:
            customer = self.job_card_id.customer_id
            if not customer:
                print("DEBUG: No customer found on Job Card. Skipping Invoice.")
            else:
                try:
                    invoice_vals = {
                        'move_type': 'out_invoice',
                        'partner_id': customer.id,
                        'ref': f"Job Card: {self.job_card_id.name} / Issue: {self.name}",
                        'invoice_date': fields.Date.today(),
                        'invoice_line_ids': [(0, 0, {
                            'product_id': line.product_id.id,
                            'quantity': line.quantity,
                            'price_unit': line.unit_price,
                            'account_id': line.product_id.property_account_expense_id.id or \
                                         line.product_id.categ_id.property_account_expense_categ_id.id,
                            'name': f"[{line.product_id.categ_id.name}] Part: {line.product_id.name} for Job {self.job_card_id.name}",
                            'analytic_distribution': distribution,
                        }) for line in billable_lines],
                    }
                    invoice = self.env['account.move'].create(invoice_vals)
                    if invoice:
                        invoice.action_post()
                        self.invoice_ids = [(4, invoice.id)]
                        print(f"DEBUG: Created Billable Invoice: {invoice.name}")
                except Exception as e:
                    print(f"DEBUG: Invoice Creation Failed: {str(e)}")

        # 2. Create Internal Journal Entry for expense items
        if entry_lines:
            try:
                entry = self.env['account.move'].create({
                    'move_type': 'entry',
                    'date': fields.Date.today(),
                    'journal_id': self.env['account.journal'].search([('type', '=', 'general')], limit=1).id,
                    'ref': f"Internal Part Cost: {self.name}" + (f" / Job: {self.job_card_id.name}" if self.job_card_id else ''),
                    'line_ids': [
                        # Debit Expense Account
                        (0, 0, {
                            'name': f"Expense: {line.product_id.name}",
                            'account_id': line.product_id.property_account_expense_id.id or \
                                         line.product_id.categ_id.property_account_expense_categ_id.id,
                            'debit': line.amount,
                            'credit': 0.0,
                            'analytic_distribution': distribution,
                        }) for line in entry_lines
                    ] + [
                        # Credit Inventory / Stock Output Account
                        (0, 0, {
                            'name': f"Inventory: {line.product_id.name}",
                            'account_id': line.product_id.categ_id.property_stock_valuation_account_id.id or \
                                         line.product_id.categ_id.property_stock_account_output_categ_id.id,
                            'debit': 0.0,
                            'credit': line.amount,
                        }) for line in entry_lines
                    ]
                })
                if entry:
                    entry.action_post()
                    self.entry_ids = [(4, entry.id)]
                    print(f"DEBUG: Created Journal Entry: {entry.name}")
            except Exception as e:
                print(f"DEBUG: Journal Entry Creation Failed: {str(e)}")

        return True

    def action_create_internal_transfer(self):
#        or self.internla_transfer_location.usage != 'internal'
        # if not self.internla_transfer_location :
        #     raise ValidationError(_('Please select a location'))
        # else:

        picking_type = self.env['stock.picking.type'].search([
            ('code', '=', 'outgoing')
        ], limit=1)
        
        # Use Warehouse/Stock as source if available, or the default source of the picking type
        source_location_id = picking_type.default_location_src_id.id
        dest_location_id = picking_type.default_location_dest_id.id
        
        print(f"DEBUG: Picking Locations - Source: {source_location_id}, Dest: {dest_location_id}")

        picking = self.env['stock.picking'].create({
            'picking_type_id': picking_type.id,
            'location_id': source_location_id,
            'location_dest_id': dest_location_id,
            'origin': self.name or 'Part Issue',
        })
        print(f"DEBUG: Created Picking {picking.id} {picking.name}")
        
        for product in self.part_issue_ids:
            move = self.env['stock.move'].create({
                'product_id': product.product_id.id,
                'product_uom_qty': product.quantity,
                'description_picking': product.product_id.name,
                'product_uom': product.unit_id and product.unit_id.id or False,
                'picking_id': picking.id,
                'location_id': source_location_id,
                'location_dest_id': dest_location_id,
            })
            print(f"DEBUG: Created Move {move.id} for Product {product.product_id.name}")
        picking.action_confirm()
        picking.action_assign()
        # Set quantity_done for validation
        for move in picking.move_ids:
            for move_line in move.move_line_ids:
                move_line.quantity = move_line.quantity_product_uom  
        picking.button_validate()
        
        self.move_ids = picking.move_ids
        self.is_internal_transfer_created = True
        
        # Open the moves view
        action = self.env.ref('stock.stock_move_action').read()[0]
        action['domain'] = [('id', 'in', self.move_ids.ids)]
        action['context'] = {'group_by':'product_id'}
        return action    



class part_issue_line(models.Model):
    _name ='part.issue.line'
    _description = 'Part Issue Line'
    
    
    part_issue_id = fields.Many2one('part.issue', string='Part Issue')
    product_id = fields.Many2one('product.product', string='Product')
    part_code = fields.Char( string='Part Code')
    mark = fields.Char( string='Mark')
    description = fields.Char( string='Description')
    quantity = fields.Float(string='Quantity', default=1.0)
    unit_price = fields.Float(string='Unit Price')
    unit_id = fields.Many2one('uom.uom',string='Unit')
    amount = fields.Float(string='Amount', compute='_compute_amount', store=True)
    remark = fields.Char(string='Remark')

    def _is_billable(self):
        """A part with an income account is billed to the customer; otherwise it is an internal cost."""
        self.ensure_one()
        return bool(self.product_id.property_account_income_id
                    or self.product_id.categ_id.property_account_income_categ_id)

    @api.depends('quantity', 'unit_price')
    def _compute_amount(self):
        for line in self:
            line.amount = line.quantity * line.unit_price
    
    
    
# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
