# -*- coding: utf-8 -*-
"""The manager Overview's numbers, for managers who cannot read Odoo directly.

Internal managers' phones count these themselves through the ORM. A portal
(external) manager has no rights on hr.employee, hr.attendance or hr.leave,
so the same dashboard asks here instead: the same figures, counted over the
people their grant covers, read only.
"""
from datetime import datetime, time, timedelta

import pytz

from odoo import fields, http
from odoo.exceptions import AccessError
from odoo.http import request

from ._compat import JSON, ok, err
from .workforce import employee_scope

WAITING = ('confirm', 'validate1')


class KormiDashboard(http.Controller):

    @http.route('/kormi/api/v1/dashboard/summary', type=JSON, auth='user')
    def summary(self, **kw):
        env = request.env
        try:
            employees, _portal = employee_scope(True)
        except AccessError:
            return err('access_denied', 'You cannot see your team.')
        emps = employees.sudo()
        user = env.user.sudo()
        grant = env['kormi.access.grant'].sudo()._resolve_for_user(env.uid)
        me = grant.employee_id if grant else user.employee_id

        # "Today" in the manager's own time zone, like the rest of the app.
        zone = pytz.timezone(me.tz or user.tz or env.company.partner_id.tz or 'UTC')
        local_day = datetime.now(pytz.UTC).astimezone(zone).date()
        start = zone.localize(datetime.combine(local_day, time.min)).astimezone(pytz.UTC)
        start = start.replace(tzinfo=None)
        end = start + timedelta(days=1)

        present = 0
        if 'hr.attendance' in env and emps:
            present = len(set(env['hr.attendance'].sudo().search([
                ('employee_id', 'in', emps.ids),
                ('check_in', '>=', start), ('check_in', '<', end),
            ]).mapped('employee_id').ids))

        on_leave = pending = new_today = 0
        if 'hr.leave' in env and emps:
            Leave = env['hr.leave'].sudo()
            scope = [('employee_id', 'in', emps.ids)]
            on_leave = len(set(Leave.search(scope + [
                ('state', '=', 'validate'),
                ('date_from', '<', end), ('date_to', '>=', start),
            ]).mapped('employee_id').ids))
            pending = Leave.search_count(scope + [('state', 'in', WAITING)])
            new_today = Leave.search_count(scope + [('create_date', '>=', start),
                                                    ('create_date', '<', end)])

        return ok({
            'user': {'name': user.name, 'employee_id': me.id or None},
            'date': fields.Date.to_string(local_day),
            'employees': len(emps),
            'present': present,
            'on_leave': on_leave,
            'pending_requests': pending,
            'new_requests_today': new_today,
            'read_only': bool(_portal),
        })
