# -*- coding: utf-8 -*-
"""The Team tab's summary: people by department, employment status, gender.

Field names drift between versions, so each figure takes whichever the
database has:

* employment status — `employee_type` (18.0, 19.0); Odoo 20 dropped it, so
  the contract type (`contract_type_id`) stands in there.
* gender — `gender` up to 18.0, `sex` from 19.0.
"""
from odoo import http
from odoo.exceptions import AccessError
from odoo.http import request

from ._compat import JSON, ok, err
from .workforce import employee_scope


def _selection_label(records, field, value):
    try:
        labels = dict(records._fields[field]._description_selection(request.env))
    except Exception:  # pragma: no cover - unusual selection definitions
        labels = {}
    return labels.get(value, value)


class KormiTeamOverview(http.Controller):

    @http.route('/kormi/api/v1/team/overview', type=JSON, auth='user')
    def overview(self, **kw):
        env = request.env
        if env.user._is_internal():
            # The same people the Team list shows: whoever this user may read
            # in Employees (not the attendance team the Overview uses). The
            # figures then read through sudo, since status and gender are not
            # public fields for users without HR rights.
            try:
                emps = env['hr.employee'].search(
                    [('company_id', 'in', env.companies.ids)]).sudo()
            except AccessError:
                return err('access_denied', 'You cannot see your team.')
        else:
            try:
                employees, _portal = employee_scope(True)
            except AccessError:
                return err('access_denied', 'You cannot see your team.')
            emps = employees.sudo()
        emps = emps.sorted('name')
        fields_ = emps._fields

        departments = {}
        for emp in emps:
            key = emp.department_id.id or 0
            dept = departments.setdefault(key, {
                'id': key,
                'name': emp.department_id.name or 'No department',
                'people': [],
            })
            dept['people'].append({'id': emp.id, 'name': emp.name,
                                   'job': emp.job_title or emp.job_id.name or ''})
        ordered = sorted(departments.values(),
                         key=lambda d: (d['id'] == 0, -len(d['people']), d['name']))
        for d in ordered:
            d['count'] = len(d['people'])

        def tally(field, many2one=False):
            counts = {}
            for emp in emps:
                value = emp[field]
                if many2one:
                    label = value.name if value else 'Not set'
                else:
                    label = _selection_label(emps, field, value) if value else 'Not set'
                counts[label] = counts.get(label, 0) + 1
            return [{'label': k, 'count': v}
                    for k, v in sorted(counts.items(), key=lambda kv: -kv[1])]

        employment = None
        if 'employee_type' in fields_:
            employment = tally('employee_type')
        elif 'contract_type_id' in fields_:
            employment = tally('contract_type_id', many2one=True)

        gender_field = next((f for f in ('sex', 'gender') if f in fields_), None)
        gender = tally(gender_field) if gender_field else None

        return ok({
            'total': len(emps),
            'departments': ordered,
            'employment': employment,
            'gender': gender,
        })
