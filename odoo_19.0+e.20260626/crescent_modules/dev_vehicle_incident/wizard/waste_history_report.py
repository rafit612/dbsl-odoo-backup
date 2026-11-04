# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##########################################################################

from odoo import fields, models, api
from datetime import date


class wasteDisposalWizard(models.TransientModel):
    _name = 'waste.disposal.wizard'
    _description = 'Waste Disposal Wizard Report'

    def print_pdf(self):
        return self.env.ref('dev_vehicle_incident.menu_waste_disposal_history_template').report_action(self)

    start_date = fields.Date(string='Start Date', required=True, default=date.today())
    end_date = fields.Date(string='End Date', required=True, default=date.today())

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
