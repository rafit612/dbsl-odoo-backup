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

class FleetVehicleAdvanceRecovery(models.Model):
    _name = 'fleet.vehicle.advance.recovery'
    _description = 'Fleet Vehicle Advance Recovery'
    _rec_name = 'driver_id'

    driver_id = fields.Many2one('res.partner', string='Driver')
    date = fields.Date(string='Date', required=True)
    pr_number = fields.Char(string='PR #')
    type = fields.Selection([('type1', 'Type 1'), ('type2', 'Type 2')], string='Type')
    mode = fields.Selection([('cash', 'Cash'), ('bank', 'Bank')], string='Mode')
    no = fields.Char(string='No')
    qty = fields.Float(string='Qty', default=0.0)
    rate = fields.Float(string='Rate', default=0.0)
    amount = fields.Monetary(string='Amount', store=True)
    currency_id = fields.Many2one('res.currency', default=lambda self: self.env.company.currency_id.id)

    received_from_id = fields.Many2one('res.partner', string='Received From')
    office_id = fields.Many2one('res.company', string='Office')
    client_id = fields.Many2one('res.partner', string='Client')
    sr_number = fields.Char(string='Sr #')
    remarks = fields.Text(string='Remarks')

    contract_id = fields.Many2one('fleet.vehicle.log.contract', string='Fleet Contract')
    employee_id = fields.Many2one(
        'hr.employee',
        string="Employee",
        related='contract_id.employee_id',
        store=True,
        readonly=False
    )


    @api.onchange('qty', 'rate')
    def _onchange_amount(self):
        for rec in self:
            if rec.qty or rec.rate:
                rec.amount = rec.qty * rec.rate