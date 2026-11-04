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


class DevDrillChecklistReport(models.AbstractModel):
    _name = 'report.dev_garage_workshop.dev_drill_checklist_report'
    _description = "Dev Drill Checklist Report"

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['dev.drill'].browse(docids)
        return {
            'doc_ids': docs.ids,
            'doc_model': 'dev.drill',
            'docs': docs,
        }

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
