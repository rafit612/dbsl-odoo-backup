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


class counsellingWarnReport(models.AbstractModel):
    _name = 'report.dev_garage_workshop.counselling_warn_report_template'
    _description = "Counselling Warning Report"

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['dev.counseling.form'].browse(docids)
        return {
            'doc_ids': docs.ids,
            'doc_model': 'dev.counseling.form',
            'docs': docs,
        }

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
