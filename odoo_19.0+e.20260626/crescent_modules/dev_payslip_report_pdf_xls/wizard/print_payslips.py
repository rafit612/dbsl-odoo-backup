# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import  fields, models, _
from io import BytesIO
import xlwt
from xlwt import easyxf
import base64
from datetime import datetime


class PrintPayslips(models.TransientModel):
    _name = 'export.payslip.details.xls'
    _description = 'Export Payslip'

    def print_pdf(self):
        report_menu = 'dev_payslip_report_pdf_xls.action_print_payslips_template'
        return self.env.ref(report_menu).report_action(self)

    def get_code_list(self, payslip_ids):
        sql_query = """select psl.salary_rule_id as rule_id from hr_payslip_line as psl join hr_payslip as ps on
        ps.id = psl.slip_id join hr_salary_rule as salaryrule on psl.salary_rule_id = salaryrule.id  where ps.id in %s
        and salaryrule.appears_on_payslip = 't'"""
        params = (tuple(payslip_ids),)
        self.env.cr.execute(sql_query, params)
        results = self.env.cr.dictfetchall()
        rule_lst = [line.get('rule_id') for line in results]
        rule_ids = self.env['hr.salary.rule'].search([('id','in',rule_lst)],order='sequence')
        lst = []
        for rule in rule_ids:
            lst.append(rule.code)
        return lst

    def print_excel(self):
        filename = 'Payslip Details.xls'
        workbook = xlwt.Workbook()
        worksheet = workbook.add_sheet('Payslip Details')

        # defining various font styles
        header_style = easyxf('font:height 375;align: horiz center;font:bold True;')
        label_style2 = easyxf('font:bold True;pattern: pattern solid, fore_color gray25;')
        label_style2_center = easyxf('font:bold True;pattern: pattern solid, fore_color gray25;align: horiz right;align: horiz center;')
        text_right = easyxf('align: horiz right;')
        text_center = easyxf('align: horiz center;')

        # setting with of the column
        worksheet.col(0).width = 2500
        worksheet.col(1).width = 7000
        worksheet.col(2).width = 4000
        worksheet.col(3).width = 4000
        worksheet.col(4).width = 6000

        worksheet.write_merge(0, 1, 2, 6, 'Payslip Details', header_style)

        # writing (Labels)
        row_counter = 3
        code_list = self.get_code_list(self.payslip_ids.ids)
        worksheet.write(row_counter, 0, 'Sr.No', label_style2_center)
        worksheet.write(row_counter, 1, 'Employee Name', label_style2)
        worksheet.write(row_counter, 2, 'From Date', label_style2)
        worksheet.write(row_counter, 3, 'To Date', label_style2)
        column_counter = 4
        if code_list:
            for code_line in code_list:
                worksheet.col(column_counter).width = 4000
                worksheet.write(row_counter, column_counter, code_line, label_style2)
                column_counter += 1
        sr_no = 1
        if self.payslip_ids:
            row_counter += 1
            for payslip_id in self.payslip_ids:
                worksheet.write(row_counter, 0, sr_no, text_center)
                sr_no += 1
                worksheet.write(row_counter, 1, payslip_id.employee_id and payslip_id.employee_id.name or '')
                date_from = ''
                if payslip_id.date_from:
                    date_from = datetime.strptime(str(payslip_id.date_from), "%Y-%m-%d").strftime('%d-%m-%Y')
                date_to = ''
                if payslip_id.date_to:
                    date_to = datetime.strptime(str(payslip_id.date_to), "%Y-%m-%d").strftime('%d-%m-%Y')
                worksheet.write(row_counter, 2, date_from)
                worksheet.write(row_counter, 3, date_to)
          #      worksheet.write(row_counter, 4, payslip_id.contract_id and payslip_id.contract_id.name or '')
                column_counter = 4
                if payslip_id.line_ids:
                    pool = self.env['hr.payslip.line']
                    for code_line in code_list:
                        amount = 0
                        line_id = pool.search([('code', '=', code_line), ('slip_id', '=', payslip_id.id)], limit=1)
                        if line_id:
                            amount = line_id.total
                        worksheet.write(row_counter, column_counter, "{0:.2f}".format(amount), text_right)
                        column_counter += 1
                row_counter += 1
                
        fp = BytesIO()
        workbook.save(fp)
        fp.seek(0)
        excel_file = base64.encodebytes(fp.read())
        fp.close()
        self.write({'excel_file': excel_file})
        active_id = self.ids[0]
        url = ('web/content/?model=export.payslip.details.xls&download=true&field=excel_file&id=%s&filename=%s' % (active_id, filename))
        if self.excel_file:
            return {'type': 'ir.actions.act_url',
                    'url': url,
                    'target': 'new'}

    excel_file = fields.Binary(string='Excel File')
    payslip_ids = fields.Many2many('hr.payslip', string='Payslips')

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
