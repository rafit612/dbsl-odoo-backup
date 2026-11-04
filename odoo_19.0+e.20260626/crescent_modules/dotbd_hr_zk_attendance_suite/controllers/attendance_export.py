# -*- coding: utf-8 -*-
"""Attendance exports come out sorted by employee.

Odoo's export ignores the order on screen: with "select all" it searches with the
model's own order (latest check-in first), which mixes everybody together. Resolving
the records here, in employee order, keeps each person's rows together in the file.
"""
import json

from odoo import http
from odoo.http import request
from odoo.addons.web.controllers.export import CSVExport, ExcelExport

ATTENDANCE_EXPORT_ORDER = 'employee_id, check_in desc'


def _sorted_export_data(data):
    params = json.loads(data)
    if params.get('model') != 'hr.attendance' or params.get('groupby'):
        return data
    Attendance = request.env['hr.attendance'].with_context(**params.get('context', {}))
    domain = [('id', 'in', params['ids'])] if params.get('ids') else params.get('domain', [])
    params['ids'] = Attendance.search(domain, order=ATTENDANCE_EXPORT_ORDER).ids
    return json.dumps(params)


class AttendanceExcelExport(ExcelExport):

    @http.route('/web/export/xlsx', type='http', auth='user')
    def web_export_xlsx(self, data):
        return super().web_export_xlsx(_sorted_export_data(data))


class AttendanceCSVExport(CSVExport):

    @http.route('/web/export/csv', type='http', auth='user')
    def web_export_csv(self, data):
        return super().web_export_csv(_sorted_export_data(data))
