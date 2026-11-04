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

class DevInvolvedEmp(models.Model):
    _name = 'dev.involved.emp'
    _description = 'Involved Employees (Drivers)'
    _order = 'id desc'

    internal_driver_id = fields.Many2one('hr.employee', string='Internal Driver', help='Select an internal driver (employee)')
    external_driver = fields.Char(string='External Driver', help='Name / company of external driver')
    designation_id = fields.Many2one('hr.job', string='Designation', help='Job/Designation')
    incident_id = fields.Many2one(
        'dev.incident',
        string="Incident",
        ondelete='cascade'
    )

    @api.onchange('internal_driver_id')
    def _onchange_internal_driver_id(self):
        if self.internal_driver_id and self.internal_driver_id.job_id:
            self.designation_id = self.internal_driver_id.job_id
        else:
            self.designation_id = False

            