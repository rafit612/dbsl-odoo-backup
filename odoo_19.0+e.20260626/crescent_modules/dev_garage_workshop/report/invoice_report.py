# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import api, models


class invoiceReport(models.AbstractModel):
    _name = 'report.dev_garage_workshop.invoice_template'
    _description = "Invoice Report"

    # def get_invoice_details(self, wizard_id):
    #     domain = [('start', '>=', wizard_id.start_date), ('start', '<=', wizard_id.end_date)]
    #     meeting_ids = self.env['calendar.event'].search(domain, order='id desc')
    #     if meeting_ids:
    #         return meeting_ids
    #     else:
    #         return False

    

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
