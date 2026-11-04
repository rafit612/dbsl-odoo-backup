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


class trainingHistoryReport(models.AbstractModel):
    _name = 'report.dev_garage_workshop.training_plan_history_template'
    _description = "Training History Report"

    def get_training_details(self, wizard_id):
        domain = [('plan_date', '>=', wizard_id.start_date), ('plan_date', '<=', wizard_id.end_date)]
        training_ids = self.env['fleet.training'].search(domain, order='id desc')
        if training_ids:
            return training_ids
        else:
            return False

    def _get_report_values(self, docids, data=None):
        docs = self.env['training.plan.wizard'].browse(docids)
        return {
            'doc_ids': docs.ids,
            'doc_model': 'training.plan.wizard',
            'get_training_details': self.get_training_details,
            'docs': docs,
        }

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
