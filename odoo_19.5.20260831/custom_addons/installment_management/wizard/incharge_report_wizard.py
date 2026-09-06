# -*- coding: utf-8 -*-

import base64
import io

from odoo import _, fields, models
from odoo.exceptions import UserError


class InchargeReportWizard(models.TransientModel):
    _name = 'incharge.report.wizard'
    _description = 'In-charge Commission Report Wizard (PDF/Excel by date range)'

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
    source_type = fields.Selection([
        ('all', 'Investment + Installment'),
        ('investment', 'Investment Only'),
        ('installment', 'Installment Only'),
    ], string='Source', default='all', required=True)
    employee_id = fields.Many2one(
        'hr.employee',
        string='In-charge Employee',
        help='Optional: limit the report to one in-charge employee.',
    )
    project_id = fields.Many2one(
        'project.project',
        string='Project',
        domain="[('is_real_estate', '=', True)]",
        help='Optional: limit the report to one project.',
    )
    report_format = fields.Selection([
        ('pdf', 'PDF'),
        ('xlsx', 'Excel'),
    ], string='Format', default='pdf', required=True)

    xlsx_file = fields.Binary(string='Excel File', readonly=True)
    xlsx_filename = fields.Char(readonly=True)

    def _get_incharge_records(self):
        self.ensure_one()
        if self.date_from > self.date_to:
            raise UserError(_('From Date cannot be after To Date.'))
        domain = [
            ('stream_type', '=', 'incharge'),
            ('date', '>=', self.date_from),
            ('date', '<=', self.date_to),
        ]
        if self.source_type == 'investment':
            domain.append(('investment_record_id', '!=', False))
        elif self.source_type == 'installment':
            domain.append(('installment_plan_id', '!=', False))
        if self.employee_id:
            domain.append(('employee_id', '=', self.employee_id.id))
        if self.project_id:
            domain.append(('project_id', '=', self.project_id.id))
        records = self.env['commission.record'].search(domain, order='date, id')
        if not records:
            raise UserError(_('No in-charge commission records found between %(date_from)s and %(date_to)s.') % {
                'date_from': self.date_from,
                'date_to': self.date_to,
            })
        return records

    def action_generate(self):
        self.ensure_one()
        records = self._get_incharge_records()
        if self.report_format == 'pdf':
            return self.env.ref(
                'installment_management.action_report_incharge_commission'
            ).report_action(records, data={
                'date_from': str(self.date_from),
                'date_to': str(self.date_to),
            })
        return self._generate_xlsx(records)

    def _generate_xlsx(self, records):
        import xlsxwriter

        buffer = io.BytesIO()
        workbook = xlsxwriter.Workbook(buffer, {'in_memory': True})
        sheet = workbook.add_worksheet('In-charge Commissions')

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

        sheet.write(0, 0, 'In-charge Commission Report', title_fmt)
        sheet.write(1, 0, 'From %s To %s' % (self.date_from, self.date_to))

        headers = [
            'Reference', 'Date', 'In-charge Employee', 'Source',
            'Customer / Investor', 'Project', 'Pool Amount', 'Share %',
            'Gross Commission', 'Deduction', 'Net Amount', 'Status',
        ]
        row = 3
        for col, header in enumerate(headers):
            sheet.write(row, col, header, header_fmt)

        for record in records:
            row += 1
            source = record.investment_record_id.display_name \
                or record.installment_plan_id.display_name or ''
            sheet.write(row, 0, record.name or '', cell_fmt)
            sheet.write_datetime(row, 1, fields.Datetime.to_datetime(record.date), date_fmt)
            sheet.write(row, 2, record.employee_id.display_name or '', cell_fmt)
            sheet.write(row, 3, source, cell_fmt)
            sheet.write(row, 4, record.partner_id.display_name or '', cell_fmt)
            sheet.write(row, 5, record.project_id.display_name or '', cell_fmt)
            sheet.write_number(row, 6, record.base_amount, money_fmt)
            sheet.write_number(row, 7, record.commission_rate, pct_fmt)
            sheet.write_number(row, 8, record.commission_amount, money_fmt)
            sheet.write_number(row, 9, record.deduction_amount, money_fmt)
            sheet.write_number(row, 10, record.net_amount, money_fmt)
            sheet.write(row, 11, record.state or '', cell_fmt)

        row += 1
        sheet.write(row, 0, 'TOTAL (%s records)' % len(records), total_fmt)
        for col in range(1, 8):
            sheet.write(row, col, '', total_fmt)
        sheet.write_number(row, 8, sum(records.mapped('commission_amount')), total_fmt)
        sheet.write_number(row, 9, sum(records.mapped('deduction_amount')), total_fmt)
        sheet.write_number(row, 10, sum(records.mapped('net_amount')), total_fmt)
        sheet.write(row, 11, '', total_fmt)

        sheet.set_column(0, 0, 16)
        sheet.set_column(1, 1, 12)
        sheet.set_column(2, 5, 22)
        sheet.set_column(6, 11, 15)
        sheet.freeze_panes(4, 0)
        workbook.close()

        filename = 'incharge_commissions_%s_%s.xlsx' % (self.date_from, self.date_to)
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
