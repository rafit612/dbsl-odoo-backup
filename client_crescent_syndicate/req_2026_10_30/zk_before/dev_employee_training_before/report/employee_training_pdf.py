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
from datetime import datetime


class EmployeeTrainingPDF(models.AbstractModel):
    _name = 'report.dev_employee_training.employee_training_pdf_template'
    _description = "Employee Training PDF Report"

    def format_training_dates(self, base_date):
        final_date = base_date
        if base_date:
            final_date = datetime.strptime(str(base_date), "%Y-%m-%d").strftime('%d-%m-%Y')
        return final_date

    def _get_report_values(self, docids, data=None):
        docs = self.env['dev.employee.training'].browse(docids)
        return {
            'doc_ids': docs.ids,
            'doc_model': 'dev.employee.training',
            'docs': docs,
            'format_training_dates': self.format_training_dates
        }

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
