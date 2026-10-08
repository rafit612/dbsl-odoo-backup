# -*- coding: utf-8 -*-
"""Payslips for the app, from whichever payroll this database has.

Odoo's own payroll (``hr.payslip``) is Enterprise only. On Community the
ZKTeco / Hikvision suites carry Dot BD payroll (``dotbd.payslip``) instead,
with its own batches, salary templates and attendance-driven deductions. Both
are read here and handed to the app in one shape, so the phone draws a single
Payroll screen and never has to know which one answered. ``kormi.config``
decides when a database happens to have both.

Scope, before any sudo read:

* Internal users read with their own rights — Odoo's record rules decide.
* Portal users need a grant with payroll access: their own payslips, or the
  grant's scoped employees when ``payroll_scope`` says so.
"""
import html

from odoo import http
from odoo.exceptions import AccessError
from odoo.http import request

from ._compat import JSON, ok, err

# Which fields each backend calls what. Only names read here; anything a
# version does not define is dropped before the read.
NATIVE = {
    'model': 'hr.payslip',
    'reference': 'number',
    'gross': 'gross_wage',
    'net': 'net_wage',
    'basic': 'basic_wage',
    'lines': 'line_ids',
}
DOTBD = {
    'model': 'dotbd.payslip',
    'reference': 'name',
    'gross': 'gross_amount',
    'net': 'net_amount',
    'basic': 'basic_wage',
    'lines': 'line_ids',
}


def backend():
    """('native'|'dotbd', field map) or (False, None)."""
    which = request.env['kormi.config'].get_singleton()._payroll_backend()
    if which == 'native':
        return 'native', NATIVE
    if which == 'dotbd':
        return 'dotbd', DOTBD
    return False, None


def _fields(model, names):
    return [name for name in names if name in model._fields]


def _scope():
    """(payslip model with the right rights, extra domain).

    Raises AccessError when this user may not see payslips at all.
    """
    env = request.env
    which, spec = backend()
    if not which:
        raise AccessError('No payroll is installed on this server.')
    model = env[spec['model']]
    if env.user._is_internal():
        # Read with the user's own rights, but say so plainly when they have
        # none: a bare AccessError reached the phone as "Odoo Server Error".
        if not model.has_access('read'):
            raise AccessError('Your Odoo account has no payroll access.')
        return model, []
    grant = env['kormi.access.grant'].sudo()._resolve_for_user(env.uid)
    if not grant or not grant.can_view_payroll:
        raise AccessError('Payroll access has not been granted.')
    ids = (grant._scoped_employee_ids() if grant.payroll_scope == 'scope'
           else grant.employee_id.ids)
    return model.sudo(), [('employee_id', 'in', ids)]


def _money(value):
    return round(value or 0.0, 2)


def _row(slip, which, spec):
    employee = slip.employee_id
    return {
        'id': slip.id,
        'reference': slip[spec['reference']] or '',
        'employee': {'id': employee.id, 'name': employee.display_name} if employee else None,
        'department': slip.department_id.display_name if 'department_id' in slip._fields and slip.department_id else None,
        'period': {
            'from': slip.date_from and str(slip.date_from) or None,
            'to': slip.date_to and str(slip.date_to) or None,
            'label': slip.month_label if 'month_label' in slip._fields else None,
        },
        'basic': _money(slip[spec['basic']] if spec['basic'] in slip._fields else 0),
        'gross': _money(slip[spec['gross']] if spec['gross'] in slip._fields else 0),
        'deductions': _money(slip.total_deductions if 'total_deductions' in slip._fields else 0),
        'net': _money(slip[spec['net']] if spec['net'] in slip._fields else 0),
        'paid': _money(slip.paid_amount if 'paid_amount' in slip._fields else 0),
        'remaining': _money(slip.remaining_amount if 'remaining_amount' in slip._fields else 0),
        'currency': slip.currency_id.name if 'currency_id' in slip._fields and slip.currency_id else None,
        'state': slip.state,
        'state_label': dict(slip._fields['state']._description_selection(slip.env)).get(slip.state, slip.state),
    }


def _lines(slip):
    """Earnings and deductions in one list, in the order the payslip keeps."""
    out = []
    for line in slip[('line_ids')] if 'line_ids' in slip._fields else []:
        if 'line_type' in line._fields:                        # dotbd
            kind = 'deduction' if line.line_type == 'deduction' else 'earning'
            amount = line.amount
        else:                                                  # native
            amount = line.total if 'total' in line._fields else 0.0
            kind = 'deduction' if amount < 0 else 'earning'
        out.append({
            'name': line.name or '',
            'code': line.code if 'code' in line._fields else '',
            # Dot BD payroll writes its calculation notes with HTML entities
            # ("13 late &divide; 3 = 4 &times; ৳300"); Odoo itself shows them
            # raw. Decoded here, the phone reads "13 late ÷ 3 = 4 × ৳300".
            'note': html.unescape((line.note if 'note' in line._fields else '') or ''),
            'amount': _money(amount),
            'type': kind,
        })
    return out


class KormiPayroll(http.Controller):

    @http.route('/kormi/api/v1/payroll/overview', type=JSON, auth='user')
    def overview(self):
        which, spec = backend()
        if not which:
            return err('module_missing', 'No payroll is installed on this server.')
        try:
            model, domain = _scope()
        except AccessError as exc:
            return err('access_denied', str(exc))
        slips = model.search(domain, order='date_from desc', limit=200)
        by_state = {}
        for slip in slips:
            by_state[slip.state] = by_state.get(slip.state, 0) + 1
        return ok({
            'backend': which,
            'counts': by_state,
            'total': model.search_count(domain),
            'net_total': _money(sum(
                slip[spec['net']] for slip in slips
                if spec['net'] in slip._fields)),
            'currency': slips[:1].currency_id.name if slips and 'currency_id' in slips._fields else None,
            'latest': [_row(slip, which, spec) for slip in slips[:5]],
        })

    @http.route('/kormi/api/v1/payroll/payslips', type=JSON, auth='user')
    def payslips(self, offset=0, limit=40, employee_id=None, state=None):
        which, spec = backend()
        if not which:
            return err('module_missing', 'No payroll is installed on this server.')
        try:
            model, domain = _scope()
        except AccessError as exc:
            return err('access_denied', str(exc))
        if employee_id:
            domain = domain + [('employee_id', '=', int(employee_id))]
        if state:
            domain = domain + [('state', '=', state)]
        try:
            slips = model.search(domain, order='date_from desc, id desc',
                                 offset=max(0, int(offset)), limit=min(80, int(limit)))
            return ok({
                'backend': which,
                'records': [_row(slip, which, spec) for slip in slips],
                'total': model.search_count(domain),
            })
        except AccessError:
            return err('access_denied', 'Odoo access rules do not allow these payslips.')

    @http.route('/kormi/api/v1/payroll/payslip', type=JSON, auth='user')
    def payslip(self, payslip_id=None):
        which, spec = backend()
        if not which:
            return err('module_missing', 'No payroll is installed on this server.')
        if not payslip_id:
            return err('bad_request', 'payslip_id is required.')
        try:
            model, domain = _scope()
        except AccessError as exc:
            return err('access_denied', str(exc))
        slip = model.search(domain + [('id', '=', int(payslip_id))], limit=1)
        if not slip:
            return err('not_found', 'That payslip is not in your access scope.')
        data = _row(slip, which, spec)
        data['lines'] = _lines(slip)
        # Dot BD payroll computes from attendance, so the numbers behind the
        # deductions are worth showing next to them.
        attendance = {}
        for name, key in (('total_working_days', 'working_days'),
                          ('attendance_days', 'present_days'),
                          ('absent_days', 'absent_days'),
                          ('late_count', 'late_count'),
                          ('total_late_minutes', 'late_minutes'),
                          ('leave_days', 'leave_days'),
                          ('time_off_days', 'time_off_days'),
                          ('public_holiday_count', 'public_holidays'),
                          ('worked_hours', 'worked_hours')):
            if name in slip._fields:
                attendance[key] = slip[name]
        data['attendance'] = attendance or None
        data['template'] = (slip.template_id.display_name
                            if 'template_id' in slip._fields and slip.template_id else None)
        data['batch'] = ({'id': slip.batch_id.id, 'name': slip.batch_id.display_name}
                         if 'batch_id' in slip._fields and slip.batch_id else None)
        return ok(data)

    @http.route('/kormi/api/v1/payroll/batches', type=JSON, auth='user')
    def batches(self, offset=0, limit=40):
        which, _spec = backend()
        if not which:
            return err('module_missing', 'No payroll is installed on this server.')
        env = request.env
        if not env.user._is_internal():
            grant = env['kormi.access.grant'].sudo()._resolve_for_user(env.uid)
            if not (grant and grant.can_view_payroll and grant.can_view_payroll_setup):
                return err('access_denied', 'Payroll batches have not been granted.')
        name = 'dotbd.payslip.batch' if which == 'dotbd' else 'hr.payslip.run'
        if name not in env:
            return ok({'backend': which, 'records': [], 'total': 0})
        model = env[name] if env.user._is_internal() else env[name].sudo()
        names = _fields(model, ['name', 'date_from', 'date_to', 'date_start', 'date_end',
                                'state', 'employee_count', 'total_gross',
                                'total_deductions', 'total_net'])
        try:
            rows = model.search_read([], names, order='id desc',
                                     offset=max(0, int(offset)), limit=min(80, int(limit)))
        except AccessError:
            return err('access_denied', 'Odoo access rules do not allow these batches.')
        return ok({'backend': which, 'records': rows, 'total': model.search_count([])})
