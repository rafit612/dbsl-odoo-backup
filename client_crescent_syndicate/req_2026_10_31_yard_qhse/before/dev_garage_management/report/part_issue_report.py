# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import models


class part_issue_report(models.AbstractModel):
    _name = 'report.dev_garage_management.part_issue_report'
    _description='Part Issue Report'

    def _get_report_values(self, docids, data=None):
        docs = self.env['part.issue'].browse(docids)
        return {
            'doc_ids': docs.ids,
            'doc_model': 'part.issue',
            'docs': docs,
        }



# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
