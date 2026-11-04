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

class FleetDirectIncome(models.Model):
    _name = 'fleet.direct.income'
    _description = 'Fleet Direct Income'

    sr_no = fields.Char(string="Sr No", readonly=True, copy=False, index=True)
    name = fields.Char(string="Trans #")
    cost_center_id = fields.Many2one('account.analytic.account', string='Cost Center')
    vendor_id = fields.Many2one('res.partner', string='Vendor')
    iou_account_id = fields.Many2one('account.account', string='IOU Account')
    date = fields.Date(string='Date')
    mode = fields.Selection([
        ('cash', 'Cash'),
        ('bank', 'Bank'),
        ('payroll', 'Payroll'),
    ], string='Mode')


    income_line_ids = fields.One2many('fleet.direct.income.line', 'income_id', string='Expense Lines')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('sr_no') or vals.get('sr_no') == 'New':
                vals['sr_no'] = self.env['ir.sequence'].next_by_code('fleet.direct.income') or 'New'
        return super(FleetDirectIncome, self).create(vals_list)


class FleetDirectIncomeLine(models.Model):
    _name = 'fleet.direct.income.line'
    _description = 'Fleet Direct Income Line'

    income_id = fields.Many2one('fleet.direct.income', string='Income Ref')
    serial_no = fields.Integer(string='S.No')
    vehicle_no = fields.Char(string='Vehicle #')
    cost_code = fields.Char(string='Cost Code')
    amount = fields.Float(string='Amount')
    remarks = fields.Char(string='Remarks')


