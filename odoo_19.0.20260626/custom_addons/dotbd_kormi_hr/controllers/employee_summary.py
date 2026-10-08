# -*- coding: utf-8 -*-
"""The employee form's smart buttons and Print menu, for the app.

Odoo's employee form carries a row of counters — attendance hours, time off,
payslips, contracts, timesheets, expenses, equipment, skills — and a Print
menu (the badge, among others). Which of those exist depends on the modules
installed, so the server works out the set for this database and the app
draws whatever comes back, the same way Odoo only shows a smart button when
its module is there.

Everything is read with the caller's own rights: a manager who cannot see
someone's payslips in Odoo does not get a payslip counter here either — the
counter is simply left out.
"""
import base64
import logging
from datetime import datetime, time, timedelta

import pytz

from odoo import http
from odoo.exceptions import AccessError, UserError
from odoo.http import request

from ._compat import JSON, ok, err
from ._lateness import installed_suite

_logger = logging.getLogger(__name__)


class KormiEmployeeSummary(http.Controller):

    def _employee(self, employee_id):
        """The employee, readable by the caller, or None."""
        if request.env.user.share:
            return None
        try:
            emp = request.env['hr.employee'].browse(int(employee_id))
            if not emp.exists():
                return None
            emp.read(['name'])
            return emp
        except (AccessError, TypeError, ValueError):
            return None

    def _count(self, model, domain):
        """search_count with the caller's rights; None when the model is not
        installed or the caller may not read it."""
        if model not in request.env:
            return None
        try:
            return request.env[model].search_count(domain)
        except AccessError:
            return None

    def _sum(self, model, domain, field):
        if model not in request.env:
            return None
        try:
            records = request.env[model].search(domain)
            return sum(records.mapped(field) or [0.0])
        except AccessError:
            return None

    @http.route('/kormi/api/v1/employee/summary', type=JSON, auth='user')
    def summary(self, employee_id=None, **kw):
        emp = self._employee(employee_id)
        if not emp:
            return err('access_denied', 'You cannot see this employee.')

        tz = request.env['kormi.notification'].sudo()._employee_tz(emp.sudo())
        today = datetime.now(tz).date()
        month_start = tz.localize(datetime.combine(today.replace(day=1), time.min))
        month_start_utc = month_start.astimezone(pytz.utc).replace(tzinfo=None)
        month_domain = [('employee_id', '=', emp.id),
                        ('check_in', '>=', month_start_utc)]
        emp_fields = request.env['hr.employee']._fields
        buttons = []

        def add(key, label, value, caption, icon, action=None):
            if value is None:
                return
            # Every button opens something: attendance and late the
            # attendance list, payslips the payroll list, the rest the
            # generic /employee/records list below.
            buttons.append({'key': key, 'label': label, 'value': value,
                            'caption': caption, 'icon': icon,
                            'action': action or key})

        hours = self._sum('hr.attendance', month_domain, 'worked_hours')
        if hours is not None:
            add('attendance', 'Attendance', '%.1f h' % hours, 'This month',
                'attendance', 'attendance')

        if (installed_suite(request.env)
                and 'tolerance_late_time' in request.env['hr.attendance']._fields):
            late = self._count('hr.attendance',
                               month_domain + [('tolerance_late_time', '>', 0)])
            add('late', 'Late', late, 'This month', 'late', 'late')

        if 'allocation_remaining_display' in emp_fields:
            try:
                left = emp.allocation_remaining_display
                add('time_off', 'Time off', '%s days' % (left or '0'),
                    'Left to take', 'time_off')
            except AccessError:
                pass

        backend = request.env['kormi.config'].sudo().get_singleton()._payroll_backend()
        payslip_model = {'native': 'hr.payslip', 'dotbd': 'dotbd.payslip'}.get(backend)
        if payslip_model:
            add('payslips', 'Payslips',
                self._count(payslip_model, [('employee_id', '=', emp.id)]),
                'Issued', 'payslips')

        contract_model = next((m for m in ('hr.contract', 'hr.version')
                               if m in request.env), None)
        if contract_model:
            add('contracts', 'Contracts',
                self._count(contract_model, [('employee_id', '=', emp.id)]),
                'On file', 'contracts')

        Line = request.env.get('account.analytic.line')
        if Line is not None and 'project_id' in Line._fields and 'employee_id' in Line._fields:
            spent = self._sum('account.analytic.line', [
                ('employee_id', '=', emp.id), ('project_id', '!=', False),
                ('date', '>=', today.replace(day=1)),
            ], 'unit_amount')
            if spent is not None:
                add('timesheets', 'Timesheets', '%.1f h' % spent, 'This month',
                    'timesheets')

        add('expenses', 'Expenses',
            self._count('hr.expense', [('employee_id', '=', emp.id)]),
            'Claimed', 'expenses')

        Equipment = request.env.get('maintenance.equipment')
        if Equipment is not None and 'employee_id' in Equipment._fields:
            add('equipment', 'Equipment',
                self._count('maintenance.equipment', [('employee_id', '=', emp.id)]),
                'Assigned', 'equipment')

        add('appraisals', 'Appraisals',
            self._count('hr.appraisal', [('employee_id', '=', emp.id)]),
            'Reviews', 'appraisals')

        if 'employee_skill_ids' in emp_fields:
            try:
                add('skills', 'Skills', len(emp.employee_skill_ids), 'Recorded',
                    'skills')
            except AccessError:
                pass

        try:
            reports = len(emp.child_ids)
            if reports:
                add('team', 'Team', reports, 'Direct reports', 'team')
        except AccessError:
            pass

        return ok({'buttons': buttons, 'reports': self._reports()})

    # ── Print ───────────────────────────────────────────────────────────────

    def _reports(self):
        """The PDF reports Odoo lists under Print on the employee form, that
        this user's groups allow."""
        Report = request.env['ir.actions.report'].sudo()
        user_groups = request.env.user.sudo()[
            'group_ids' if 'group_ids' in request.env['res.users']._fields
            else 'groups_id']
        groups_field = 'group_ids' if 'group_ids' in Report._fields else 'groups_id'
        out = []
        for report in Report.search([('model', '=', 'hr.employee'),
                                     ('report_type', '=', 'qweb-pdf')]):
            allowed = report[groups_field]
            if allowed and not (allowed & user_groups):
                continue
            out.append({'id': report.id, 'name': report.name})
        return out

    @http.route('/kormi/api/v1/employee/report', type=JSON, auth='user')
    def report(self, employee_id=None, report_id=None, **kw):
        emp = self._employee(employee_id)
        if not emp:
            return err('access_denied', 'You cannot see this employee.')
        allowed = {r['id'] for r in self._reports()}
        try:
            report_id = int(report_id)
        except (TypeError, ValueError):
            return err('bad_request', 'Which report?')
        if report_id not in allowed:
            return err('access_denied', 'You cannot print this report.')
        report = request.env['ir.actions.report'].browse(report_id)
        try:
            pdf, _ = request.env['ir.actions.report']._render_qweb_pdf(
                report.report_name, [emp.id])
        except (AccessError, UserError) as exc:
            return err('report_unavailable', str(exc))
        name = '%s - %s.pdf' % (report.name, emp.name)
        return ok({'filename': name.replace('/', '-'),
                   'content': base64.b64encode(pdf).decode()})

    # ── What a button opens ─────────────────────────────────────────────────

    def _state_label(self, record, field='state'):
        if field not in record._fields or not record[field]:
            return ''
        try:
            labels = dict(record._fields[field]._description_selection(request.env))
        except Exception:  # pragma: no cover - odd selection definitions
            labels = {}
        return labels.get(record[field], record[field])

    def _dates(self, start, end=None):
        if not start:
            return ''
        fmt = lambda d: d.strftime('%d %b %Y')
        if not end or end == start:
            return fmt(start)
        return '%s – %s' % (fmt(start), fmt(end))

    def _kind(self, kind, emp):
        """(model, domain, order, row builder) for one kind of list, or None
        when this database does not have it."""
        env = request.env
        if kind == 'time_off' and 'hr.leave' in env:
            Leave = env['hr.leave']
            type_field = ('work_entry_type_id' if 'work_entry_type_id' in Leave._fields
                          else 'holiday_status_id')

            def row(r):
                return {'title': r[type_field].name or 'Time off',
                        'subtitle': ' · '.join(filter(None, [
                            self._dates(r.request_date_from, r.request_date_to),
                            r.duration_display if 'duration_display' in r._fields else ''])),
                        'status': self._state_label(r)}
            return 'hr.leave', [('employee_id', '=', emp.id)], 'request_date_from desc', row

        if kind == 'contracts':
            model = next((m for m in ('hr.contract', 'hr.version') if m in env), None)
            if not model:
                return None
            Model = env[model]
            # The contract's own dates first: on Odoo 19+ a version's
            # date_version is when that version took effect, not the contract.
            start = next((f for f in ('contract_date_start', 'date_start', 'date_version')
                          if f in Model._fields), None)
            end = next((f for f in ('contract_date_end', 'date_end') if f in Model._fields), None)
            # Sorting needs a stored column; Odoo 19's hr.version computes
            # date_start, so order by the first stored date there is.
            sort = next((f for f in ('date_start', 'contract_date_start', 'date_version')
                         if f in Model._fields and Model._fields[f].store), None)

            def title(r):
                # hr.version's own name is just its date; say what it is.
                for field in ('contract_type_id', 'structure_type_id', 'job_id'):
                    if field in r._fields and r[field]:
                        return r[field].display_name
                return r.display_name if model == 'hr.contract' else 'Contract'

            def row(r):
                wage = r.wage if 'wage' in r._fields else None
                # The first date this record actually has filled in.
                begin = next((r[f] for f in ('contract_date_start', 'date_start',
                                             'date_version')
                              if f in r._fields and r[f]), None)
                finish = r[end] if end else None
                span = self._dates(begin, finish)
                if span and not finish:
                    span = 'From %s' % span
                return {'title': title(r),
                        'subtitle': span or 'No dates set',
                        'status': self._state_label(r),
                        'trailing': ('%s' % wage) if wage else ''}
            return model, [('employee_id', '=', emp.id)], ('%s desc, id desc' % sort if sort else 'id desc'), row

        if kind == 'skills' and 'hr.employee.skill' in env:
            def row(r):
                return {'title': r.skill_id.name,
                        'subtitle': r.skill_type_id.name,
                        'status': r.skill_level_id.name or ''}
            return 'hr.employee.skill', [('employee_id', '=', emp.id)], 'skill_type_id, skill_id', row

        if kind == 'expenses' and 'hr.expense' in env:
            Expense = env['hr.expense']
            amount = next((f for f in ('total_amount', 'total_amount_currency')
                           if f in Expense._fields), None)

            def row(r):
                return {'title': r.name,
                        'subtitle': self._dates(r.date) if 'date' in r._fields else '',
                        'status': self._state_label(r),
                        'trailing': ('%.2f' % r[amount]) if amount else ''}
            return 'hr.expense', [('employee_id', '=', emp.id)], 'date desc, id desc', row

        if kind == 'equipment' and 'maintenance.equipment' in env:
            def row(r):
                return {'title': r.name,
                        'subtitle': r.category_id.name or '',
                        'status': r.serial_no or ''}
            return 'maintenance.equipment', [('employee_id', '=', emp.id)], 'name', row

        if kind == 'appraisals' and 'hr.appraisal' in env:
            def row(r):
                return {'title': r.display_name,
                        'subtitle': self._dates(r.date_close) if 'date_close' in r._fields else '',
                        'status': self._state_label(r)}
            return 'hr.appraisal', [('employee_id', '=', emp.id)], 'id desc', row

        if kind == 'timesheets' and 'account.analytic.line' in env:
            def row(r):
                return {'title': r.name or r.project_id.name,
                        'subtitle': ' · '.join(filter(None, [
                            r.project_id.name, self._dates(r.date)])),
                        'trailing': '%.2f h' % r.unit_amount}
            return ('account.analytic.line',
                    [('employee_id', '=', emp.id), ('project_id', '!=', False)],
                    'date desc, id desc', row)

        if kind == 'team':
            def row(r):
                return {'title': r.name, 'subtitle': r.job_title or '',
                        'status': r.department_id.name or ''}
            return 'hr.employee', [('parent_id', '=', emp.id)], 'name', row
        return None

    @http.route('/kormi/api/v1/employee/records', type=JSON, auth='user')
    def records(self, employee_id=None, kind=None, offset=0, limit=20, **kw):
        """One smart button's records, a page at a time, read with the
        caller's own rights."""
        emp = self._employee(employee_id)
        if not emp:
            return err('access_denied', 'You cannot see this employee.')
        spec = self._kind(kind, emp)
        if not spec:
            return err('not_available', 'This is not available on this server.')
        model, domain, order, row = spec
        try:
            limit = max(1, min(int(limit or 20), 100))
            offset = max(0, int(offset or 0))
            Model = request.env[model]
            records = Model.search(domain, order=order, limit=limit, offset=offset)
            total = Model.search_count(domain)
            rows = []
            for record in records:
                item = {'id': record.id, 'title': '', 'subtitle': '',
                        'status': '', 'trailing': ''}
                item.update({k: v or '' for k, v in row(record).items()})
                rows.append(item)
        except AccessError:
            return err('access_denied', 'You cannot see these records.')
        except Exception:  # pragma: no cover - a version quirk, not the user
            _logger.exception('kormi: employee records (%s) failed', kind)
            return err('server_error', 'These records could not be loaded.')
        return ok({'records': rows, 'total': total, 'offset': offset})
