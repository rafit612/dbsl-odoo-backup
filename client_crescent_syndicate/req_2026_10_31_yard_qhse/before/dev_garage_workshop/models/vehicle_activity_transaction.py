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
from odoo.exceptions import ValidationError

class VehicleActivityTransaction(models.Model):
    _name = 'vehicle.activity.transaction'
    _description = 'Vehicle Activity Transaction'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'vehicle_no'

    date = fields.Date(string="Date", required=True)

    vehicle_no = fields.Char(string='Vehicle #', required=True)
    container_no = fields.Char(string='Container #', required=True)
    location_id = fields.Many2one('dev.city.registered', string='Location', required=True)
    job_no = fields.Char(string="Job No")
    link_job_no = fields.Char(string="Link Job No")
    rr_no = fields.Char(string="RR No")
    remarks = fields.Text(string='Remarks')

