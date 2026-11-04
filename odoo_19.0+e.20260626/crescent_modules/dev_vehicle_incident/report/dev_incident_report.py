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


class dev_incident_report(models.AbstractModel):
    _name = 'report.dev_vehicle_incident.dev_incident_report'
    _description = "Incident Report"

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['dev.incident'].browse(docids)
        return {
            'doc_ids': docs.ids,
            'doc_model': 'dev.incident',
            'docs': docs,
        }

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
