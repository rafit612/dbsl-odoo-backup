# -*- coding: utf-8 -*-

import base64
import io

from odoo import _, fields, models
from odoo.exceptions import UserError


class InvestmentSplitReportWizard(models.TransientModel):
    _name = 'investment.split.report.wizard'
    _description = 'Amount Split Report Wizard (PDF/Excel by date range)'

    date_from = fields.Date(
        string='From Date',
        required=True,
        default=lambda self: fields.Date.context_today(self).replace(day=1),
    )
    date_to = fields.Date(
        string='To Date',
        required=True,
        default=fields.Date.context_today,
    )
    project_id = fields.Many2one(
        'project.project',
        string='Project',
        domain="[('is_real_estate', '=', True)]",
        help='Optional: limit the report to one project.',
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Investor',
        help='Optional: limit the report to one investor.',
    )
    referrer_employee_id = fields.Many2one(
        'hr.employee',
        string='Referred By',
        help='Optional: limit the report to investments referred by this employee.',
    )
    report_format = fields.Selection([
        ('pdf', 'PDF'),
        ('xlsx', 'Excel'),
    ], string='Format', default='pdf', required=True)

    xlsx_file = fields.Binary(string='Excel File', readonly=True)
    xlsx_filename = fields.Char(readonly=True)

    def _get_split_records(self):
        self.ensure_one()
        if self.date_from > self.date_to:
            raise UserError(_('From Date cannot be after To Date.'))
        domain = [
            ('date', '>=', self.date_from),
            ('date', '<=', self.date_to),
        ]
        if self.project_id:
            domain.append(('project_id', '=', self.project_id.id))
        if self.partner_id:
            domain.append(('partner_id', '=', self.partner_id.id))
        if self.referrer_employee_id:
            domain.append(('referrer_employee_id', '=', self.referrer_employee_id.id))
        records = self.env['investment.amount.split'].search(domain, order='date, id')
        if not records:
            raise UserError(_('No amount split records found between %(date_from)s and %(date_to)s.') % {
                'date_from': self.date_from,
                'date_to': self.date_to,
            })
        return records

    def action_generate(self):
        self.ensure_one()
        records = self._get_split_records()
        if self.report_format == 'pdf':
            return self.env.ref(
                'installment_management.action_report_investment_amount_split'
            ).report_action(records, data={
                'date_from': str(self.date_from),
                'date_to': str(self.date_to),
            })
        return self._generate_xlsx(records)

    def _generate_xlsx(self, records):
        import xlsxwriter

        buffer = io.BytesIO()
        workbook = xlsxwriter.Workbook(buffer, {'in_memory': True})
        sheet = workbook.add_worksheet('Amount Splits')

        title_fmt = workbook.add_format({'bold': True, 'font_size': 14})
        header_fmt = workbook.add_format({
            'bold': True, 'bg_color': '#1F4E79', 'font_color': 'white', 'border': 1,
        })
        money_fmt = workbook.add_format({'num_format': '#,##0.00', 'border': 1})
        pct_fmt = workbook.add_format({'num_format': '0.00"%"', 'border': 1})
        cell_fmt = workbook.add_format({'border': 1})
        date_fmt = workbook.add_format({'num_format': 'yyyy-mm-dd', 'border': 1})
        total_fmt = workbook.add_format({
            'bold': True, 'num_format': '#,##0.00', 'border': 1, 'bg_color': '#DDEBF7',
        })

        sheet.write(0, 0, 'Investment Amount Split Report', title_fmt)
        sheet.write(1, 0, 'From %s To %s' % (self.date_from, self.date_to))

        headers = [
            'Reference', 'Date', 'Type', 'Year', 'Investment', 'Investor',
            'Project', 'Product', 'Referred By', 'Source', 'Total Amount',
            'Company %', 'Company Amount', 'Agency %', 'Agency Amount',
            'Commission %', 'Year-1 Commission Pool', 'In-charge %',
            'Year-1 In-charge Pool', 'Renewal Designation Paid',
            'Renewal In-charge Paid', 'Designation Retained',
            'In-charge Retained', 'Note',
        ]
        row = 3
        for col, header in enumerate(headers):
            sheet.write(row, col, header, header_fmt)

        split_type_labels = dict(records._fields['split_type'].selection)
        for record in records:
            row += 1
            sheet.write(row, 0, record.name or '', cell_fmt)
            sheet.write_datetime(row, 1, fields.Datetime.to_datetime(record.date), date_fmt)
            sheet.write(row, 2, split_type_labels.get(record.split_type, ''), cell_fmt)
            sheet.write_number(row, 3, record.year_number or 0, cell_fmt)
            sheet.write(row, 4, record.investment_record_id.display_name or '', cell_fmt)
            sheet.write(row, 5, record.partner_id.display_name or '', cell_fmt)
            sheet.write(row, 6, record.project_id.display_name or '', cell_fmt)
            sheet.write(row, 7, record.product_tmpl_id.display_name or '', cell_fmt)
            sheet.write(row, 8, record.referrer_employee_id.display_name or '', cell_fmt)
            sheet.write(row, 9, record.percent_source or '', cell_fmt)
            sheet.write_number(row, 10, record.total_amount, money_fmt)
            sheet.write_number(row, 11, record.company_percent, pct_fmt)
            sheet.write_number(row, 12, record.company_amount, money_fmt)
            sheet.write_number(row, 13, record.agency_percent, pct_fmt)
            sheet.write_number(row, 14, record.agency_amount, money_fmt)
            sheet.write_number(row, 15, record.commission_percent, pct_fmt)
            sheet.write_number(row, 16, record.commission_amount, money_fmt)
            sheet.write_number(row, 17, record.incharge_percent, pct_fmt)
            sheet.write_number(row, 18, record.incharge_amount, money_fmt)
            sheet.write_number(row, 19, record.renewal_designation_paid, money_fmt)
            sheet.write_number(row, 20, record.renewal_incharge_paid, money_fmt)
            sheet.write_number(row, 21, record.renewal_designation_saved, money_fmt)
            sheet.write_number(row, 22, record.renewal_incharge_saved, money_fmt)
            sheet.write(row, 23, record.note or '', cell_fmt)

        row += 1
        sheet.write(row, 0, 'TOTAL (%s records)' % len(records), total_fmt)
        for col in range(1, 10):
            sheet.write(row, col, '', total_fmt)
        sheet.write_number(row, 10, sum(records.mapped('total_amount')), total_fmt)
        sheet.write(row, 11, '', total_fmt)
        sheet.write_number(row, 12, sum(records.mapped('company_amount')), total_fmt)
        sheet.write(row, 13, '', total_fmt)
        sheet.write_number(row, 14, sum(records.mapped('agency_amount')), total_fmt)
        sheet.write(row, 15, '', total_fmt)
        sheet.write_number(row, 16, sum(records.mapped('commission_amount')), total_fmt)
        sheet.write(row, 17, '', total_fmt)
        sheet.write_number(row, 18, sum(records.mapped('incharge_amount')), total_fmt)
        sheet.write_number(row, 19, sum(records.mapped('renewal_designation_paid')), total_fmt)
        sheet.write_number(row, 20, sum(records.mapped('renewal_incharge_paid')), total_fmt)
        sheet.write_number(row, 21, sum(records.mapped('renewal_designation_saved')), total_fmt)
        sheet.write_number(row, 22, sum(records.mapped('renewal_incharge_saved')), total_fmt)
        sheet.write(row, 23, '', total_fmt)

        sheet.set_column(0, 0, 16)
        sheet.set_column(1, 3, 12)
        sheet.set_column(4, 9, 22)
        sheet.set_column(10, 22, 17)
        sheet.set_column(23, 23, 60)
        sheet.freeze_panes(4, 0)
        workbook.close()

        filename = 'amount_splits_%s_%s.xlsx' % (self.date_from, self.date_to)
        self.write({
            'xlsx_file': base64.b64encode(buffer.getvalue()),
            'xlsx_filename': filename,
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s/%s/xlsx_file/%s?download=true' % (
                self._name, self.id, filename,
            ),
            'target': 'self',
        }
