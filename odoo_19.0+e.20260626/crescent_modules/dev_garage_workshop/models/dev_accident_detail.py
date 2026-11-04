# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################
from odoo import models, fields

class FleetDriverAccident(models.Model):
    _name = 'dev.accident.detail'
    _description = 'Driver Accident Detail'

    driver_id = fields.Many2one('res.partner', string="Driver")
    vehicle_id = fields.Many2one('fleet.vehicle', string="Fleet Vehicle")  # updated
    date = fields.Date("Date")
    ref_no = fields.Char("Ref #")
    notes = fields.Html("Notes")
    time = fields.Float("Time")

    insurance_company_id = fields.Many2one('res.partner', string="Insurance Company")
    claim_no = fields.Char("Claim #")
    policy_no = fields.Char("Policy #")
    claim_date = fields.Date("Claim Date")
    cost_center_id = fields.Many2one('account.analytic.account', string="Cost Center")
    claim_amount = fields.Float("Claim Amount", digits=(16, 2))
    status = fields.Selection([
        ('pending', 'Pending'),
        ('closed', 'Closed')
    ], string="Status", default='pending')
    workshop_id = fields.Many2one('fleet.workshop', string='Workshop')
    close_date = fields.Date("Close Date")
    remarks = fields.Text("Remarks")
    show_insurance = fields.Selection([
        ('yes', 'Yes'),
        ('no', 'No')
    ], string="Insurance Involved", default='no')

