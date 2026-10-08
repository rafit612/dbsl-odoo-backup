# -*- coding: utf-8 -*-
"""Read-only ORM window for external (portal) managers.

The app's manager screens (attendance, time off) talk to Odoo through
call_kw. A portal user has no rights on those models, so the app's bridge
sends the same reads here. What comes back is exactly what call_kw would
return, with four locks that are the whole point of this file:

* reads only: search_read, search_count, read, read_group,
  formatted_read_group, fields_get — nothing that writes, ever;
* only the models below, and only with the grant switch that covers them;
* every query is ANDed with "the people this grant covers";
* fields, group-bys and domain leaves are limited to an allow-list, so a
  filter cannot be used to probe a field that is not shown (salary, private
  address…), and computed "can_*" permissions (true under sudo) never leak.
"""
from odoo import http
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.http import request

from ._compat import JSON, ok, err, requires_grant

READ_METHODS = {'search_read', 'search_count', 'read', 'read_group',
                'formatted_read_group', 'fields_get'}
MAX_LIMIT = 500

# model: (grant switch, how a record belongs to an employee, allowed fields)
MODELS = {
    'hr.attendance': ('can_view_attendance', 'employee_id', {
        'id', 'employee_id', 'check_in', 'check_out', 'worked_hours', 'department_id',
        'overtime_hours', 'validated_overtime_hours', 'in_mode', 'out_mode',
        'late_check_in', 'tolerance_late_time', 'early_check_out', 'display_name',
        'in_latitude', 'in_longitude', 'out_latitude', 'out_longitude', 'company_id',
        'create_date', 'write_date'}),
    'hr.leave': ('can_view_leave', 'employee_id', {
        'id', 'name', 'display_name', 'employee_id', 'department_id', 'holiday_status_id',
        'work_entry_type_id', 'request_date_from', 'request_date_to', 'date_from', 'date_to',
        'request_unit_half', 'request_unit_hours', 'request_hour_from', 'request_hour_to',
        'number_of_days', 'number_of_hours', 'duration_display', 'state', 'create_date',
        'write_date', 'user_id', 'manager_id', 'first_approver_id', 'second_approver_id',
        'company_id', 'color', 'validation_type', 'leave_type_request_unit'}),
    'hr.leave.allocation': ('can_view_leave', 'employee_id', {
        'id', 'name', 'display_name', 'employee_id', 'department_id', 'holiday_status_id',
        'work_entry_type_id', 'number_of_days', 'number_of_days_display',
        'number_of_hours_display', 'leaves_taken', 'state', 'date_from', 'date_to',
        'allocation_type', 'create_date', 'company_id', 'type_request_unit'}),
    'hr.leave.report.calendar': ('can_view_leave', 'employee_id', {
        'id', 'name', 'display_name', 'employee_id', 'department_id', 'start_datetime',
        'stop_datetime', 'duration', 'state', 'holiday_status_id', 'work_entry_type_id',
        'leave_id', 'is_hatched', 'is_striked', 'company_id', 'job_id'}),
    'hr.employee.public': ('can_view_team', 'id', {
        'id', 'name', 'display_name', 'job_title', 'job_id', 'department_id', 'parent_id',
        'coach_id', 'work_email', 'work_phone', 'mobile_phone', 'company_id',
        'resource_calendar_id', 'avatar_128', 'image_128', 'tz', 'active'}),
}
# Configuration everyone in the company may see (names for dropdowns/labels).
REFERENCE = {
    'hr.leave.type': {'id', 'name', 'display_name', 'color', 'request_unit',
                      'requires_allocation', 'leave_validation_type', 'active', 'company_id'},
    'hr.work.entry.type': {'id', 'name', 'display_name', 'color', 'request_unit',
                           'requires_allocation', 'time_off_selectable', 'active'},
    'hr.department': {'id', 'name', 'display_name', 'complete_name', 'parent_id',
                      'company_id', 'active'},
}


def _field_path_ok(Model, path, allowed):
    """`employee_id.department_id` is fine when both hops are allowed fields
    on their models; anything else is refused."""
    parts = path.split('.')
    if parts[0] not in allowed:
        return False
    current = Model
    for index, part in enumerate(parts):
        field = current._fields.get(part)
        if field is None:
            return False
        if index and part not in ('id', 'name', 'display_name', 'department_id',
                                  'parent_id', 'company_id', 'job_id', 'active', 'user_id'):
            return False
        if field.relational:
            current = current.env[field.comodel_name]
    return True


def _check_domain(Model, domain, allowed):
    for leaf in domain or []:
        if isinstance(leaf, str):
            if leaf not in ('&', '|', '!'):
                raise AccessError('Bad domain operator.')
            continue
        if not isinstance(leaf, (list, tuple)) or len(leaf) != 3:
            raise AccessError('Bad domain.')
        if leaf[0] in (0, 1) and leaf[2] in (0, 1):        # TRUE_LEAF / FALSE_LEAF
            continue
        if not isinstance(leaf[0], str) or not _field_path_ok(Model, leaf[0], allowed):
            raise AccessError('Cannot filter on %s.' % leaf[0])


def _as_grant_employee(domain, uid, employee_id):
    """The app's "mine" filters say "linked to my login"; a portal manager is
    linked to their employee through the grant instead, so say that."""
    swap = {'employee_id.user_id': 'employee_id', 'user_id': 'employee_id',
            'employee_id.parent_id.user_id': 'employee_id.parent_id'}
    out = []
    for leaf in domain or []:
        if (isinstance(leaf, (list, tuple)) and len(leaf) == 3 and leaf[0] in swap
                and leaf[1] == '=' and leaf[2] == uid):
            leaf = (swap[leaf[0]], '=', employee_id)
        out.append(leaf)
    return out


def _group_field(spec):
    return str(spec).split(':')[0]


class KormiPortalOrm(http.Controller):

    @http.route('/kormi/api/v1/portal/orm', type=JSON, auth='user')
    @requires_grant()      # each model's own switch is checked below
    def orm(self, model=None, method=None, args=None, kwargs=None, **kw):
        env = request.env
        if not env.user.share:
            return err('not_portal', 'Internal users read Odoo directly.')
        if method not in READ_METHODS:
            return err('read_only', 'This account can view this but not change it.')
        args = list(args or [])
        kwargs = dict(kwargs or {})
        kwargs.pop('context', None)

        me = None
        if model in REFERENCE:
            allowed, scope = REFERENCE[model], None
        elif model in MODELS:
            switch, link, allowed = MODELS[model]
            grant = env['kormi.access.grant'].sudo()._resolve_for_user(env.uid)
            if not grant or not grant.is_manager or not grant[switch]:
                return err('access_denied', 'This is not shared with your account.')
            scope = [(link, 'in', grant._scoped_employee_ids())]
            me = grant.employee_id.id
        else:
            return err('not_available', 'This screen is not available on this account.')
        if model not in env:
            return err('not_installed', '%s is not installed.' % model)
        Model = env[model].sudo().with_context(active_test=kwargs.pop('active_test', True))
        allowed = {f for f in allowed if f in Model._fields}

        try:
            if method == 'fields_get':
                wanted = (args[0] if args else kwargs.get('allfields')) or list(allowed)
                attributes = args[1] if len(args) > 1 else kwargs.get('attributes')
                result = Model.fields_get([f for f in wanted if f in allowed], attributes)
                return ok({'result': result})

            if method == 'read':
                ids = args[0] if args else kwargs.get('ids') or []
                fields_ = (args[1] if len(args) > 1 else kwargs.get('fields')) or list(allowed)
                records = Model.search([('id', 'in', ids)] + (scope or []))
                return ok({'result': records.read([f for f in fields_ if f in allowed])})

            domain = args[0] if args else kwargs.pop('domain', [])
            if me:
                domain = _as_grant_employee(domain, env.uid, me)
            _check_domain(Model, domain, allowed)
            domain = list(domain) + (scope or [])

            if method == 'search_count':
                return ok({'result': Model.search_count(domain)})

            if method == 'search_read':
                fields_ = (args[1] if len(args) > 1 else kwargs.get('fields')) or list(allowed)
                limit = min(int(kwargs.get('limit') or MAX_LIMIT), MAX_LIMIT)
                return ok({'result': Model.search_read(
                    domain, [f for f in fields_ if f in allowed],
                    offset=int(kwargs.get('offset') or 0), limit=limit,
                    order=kwargs.get('order'))})

            # read_group / formatted_read_group
            groupby = kwargs.get('groupby') if 'groupby' in kwargs else (args[2] if len(args) > 2 else [])
            groupby = [groupby] if isinstance(groupby, str) else list(groupby or [])
            if any(_group_field(g) not in allowed for g in groupby):
                raise AccessError('Cannot group by that.')
            if method == 'read_group':
                fields_ = kwargs.get('fields') if 'fields' in kwargs else (args[1] if len(args) > 1 else [])
                fields_ = [f for f in (fields_ or []) if _group_field(f) in allowed
                           or f.endswith(':count') or f == '__count']
                return ok({'result': Model.read_group(
                    domain, fields_, groupby, offset=int(kwargs.get('offset') or 0),
                    limit=kwargs.get('limit'), orderby=kwargs.get('orderby') or False,
                    lazy=kwargs.get('lazy', True))})
            aggregates = [a for a in (kwargs.get('aggregates') or [])
                          if a == '__count' or _group_field(a) in allowed]
            return ok({'result': Model.formatted_read_group(
                domain, groupby, aggregates, order=kwargs.get('order'),
                limit=kwargs.get('limit'), offset=int(kwargs.get('offset') or 0))})
        except (AccessError, UserError, ValidationError, ValueError, TypeError, AttributeError) as exc:
            return err('bad_request', str(exc.args[0] if exc.args else exc)[:300])
