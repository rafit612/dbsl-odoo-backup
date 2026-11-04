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


class medicleActivityReport(models.AbstractModel):
    _name = 'report.dev_garage_workshop.dev_medicle_activity_report'
    _description ="Medical Activity Report"

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['medical.activity'].browse(docids)
        return {
            'doc_ids': docs.ids,
            'doc_model': 'medical.activity',
            'docs': docs,
        }

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
