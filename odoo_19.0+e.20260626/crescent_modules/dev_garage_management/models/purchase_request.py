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
from odoo.exceptions import ValidationError


class purchase_request(models.Model):
    _inherit = "purchase.request"
    
    repair_request_id = fields.Many2one('dev.repair.request', string='Repair Request')
    job_analytic_account_id = fields.Many2one(related='repair_request_id.analytic_account_id',
                                              string='Job Card Analytic Account')
    # vehicle_id = fields.Many2one('fleet.vehicle', string='Vehicle')
# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
