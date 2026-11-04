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


class driverTestingReport(models.AbstractModel):
    _name = 'report.dev_garage_workshop.dev_driver_testing_report'
    _description ="Driver Testing Report"

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['dev.driver.testing'].browse(docids)
        return {
            'doc_ids': docs.ids,
            'doc_model': 'dev.driver.testing',
            'docs': docs,
        }

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
