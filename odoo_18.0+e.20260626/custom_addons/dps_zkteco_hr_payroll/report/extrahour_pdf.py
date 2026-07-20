from odoo import api, models, fields, _
from datetime import datetime, timedelta


class AttendanceReport(models.AbstractModel):
    _name = 'report.dps_zkteco_hr_payroll.overtime_pdf_template'

    def get_last_month_overtime(self):
        self.ensure_one()
        today = fields.Date.context_today(self)
        first_day_last_month = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
        last_day_last_month = today.replace(day=1) - timedelta(days=1)

        return self.env['hr.attendance'].search([
            ('employee_id', '=', self.id),
            ('check_in', '>=', first_day_last_month),
            ('check_in', '<=', last_day_last_month),
            ('overtime', '>', 0)
        ])

    def _get_report_values(self, docids, data=None):
        docs = self.env['hr.employee'].browse(docids)
        return {
            'doc_ids': docs.ids,
            'doc_model': 'hr.employee',
            'get_last_month_overtime': self.get_last_month_overtime,
            'docs': docs,
        }

