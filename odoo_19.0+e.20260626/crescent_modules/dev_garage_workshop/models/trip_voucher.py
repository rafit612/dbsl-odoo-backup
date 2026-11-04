# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import models, fields,api

class TripVoucher(models.Model):
    _name = 'trip.voucher'
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']
    _description = 'Trip Voucher'
    _rec_name = 'trip_no'

    trip_no = fields.Char(string='Trip #', required=True, copy=False, readonly=True, default='New')
    vehicle_id = fields.Many2one('fleet.vehicle', string="Vehicle", required=True)
    receipt_no = fields.Char(string='Receipt #')
    date = fields.Date(string='Date')
    driver_id = fields.Many2one('res.partner', string='Driver')
    # particular_id = fields.Many2one('product.product', string='Particular')
    type = fields.Selection([('amount', 'Amount'), ('quantity', 'Quantity')], string='Type', required=True)
    quantity = fields.Float(string='Qty')
    rate = fields.Float(string='Rate')
    amount = fields.Float(string='Amount', compute='_compute_amount', store=True)
    remarks = fields.Char(string='Remarks')


    # @api.model_create_multi
    # def create(self, vals_list):
    #     for vals in vals_list:
    #         if vals.get('trip_no', 'New') == 'New':
    #             vals['trip_no'] = self.env['ir.sequence'].next_by_code('trip.voucher') or 'New'
    #     return super(TripVoucher, self).create(vals_list)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('trip_no', 'New') == 'New':
                vals['trip_no'] = self.env['ir.sequence'].next_by_code('trip.voucher') or 'New'
        return super().create(vals_list)


    @api.depends('quantity', 'rate', 'type')
    def _compute_amount(self):
        for rec in self:
            if rec.type == 'quantity':
                rec.amount = rec.quantity * rec.rate
            else:
                rec.amount = rec.rate
