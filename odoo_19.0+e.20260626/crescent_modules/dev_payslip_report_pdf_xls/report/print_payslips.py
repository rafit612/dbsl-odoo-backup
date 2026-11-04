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


class PrintPayslipsPdf(models.AbstractModel):
    _name = 'report.dev_payslip_report_pdf_xls.print_payslips_template'
    _description = 'Payslip Report PDF Template'

    def date_conversion(self, base_date):
        final_date = base_date
        if base_date:
            final_date = datetime.strptime(str(base_date), "%Y-%m-%d").strftime('%d-%m-%Y')
        return final_date

    def get_code_list(self, payslip_ids):
        sql_query = """select psl.salary_rule_id as rule_id from hr_payslip_line as psl join hr_payslip as ps on
        ps.id = psl.slip_id join hr_salary_rule as salaryrule on psl.salary_rule_id = salaryrule.id  where ps.id in %s
        and salaryrule.appears_on_payslip = 't'"""
        params = (tuple(payslip_ids.ids),)
        self.env.cr.execute(sql_query, params)
        results = self.env.cr.dictfetchall()
        rule_lst = [line.get('rule_id') for line in results]
        rule_ids = self.env['hr.salary.rule'].search([('id','in',rule_lst)],order='sequence')
        lst = []
        for rule in rule_ids:
            lst.append(rule.code)
        return lst

    def get_line_amount(self, code, payslip_id):
        pool = self.env['hr.payslip.line']
        amount = 0
        line_id = pool.search([('code', '=', code), ('slip_id', '=', payslip_id.id)], limit=1)
        if line_id:
            amount = line_id.total
        return amount

    def _get_report_values(self, docids, data=None):
        docs = self.env['export.payslip.details.xls'].browse(docids)
        return {
            'doc_ids': docs.ids,
            'doc_model': 'export.payslip.details.xls',
            'docs': docs,
            'date_conversion': self.date_conversion,
            'get_code_list': self.get_code_list,
            'get_line_amount': self.get_line_amount,
        }

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4: