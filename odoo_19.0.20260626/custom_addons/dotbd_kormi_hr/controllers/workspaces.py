"""Installed application workspaces. Internal actions keep native Odoo security.

Portal reads use a small explicit field allowlist and employee scope; there is
no general-purpose sudo model/field/action proxy.
"""
from odoo import http, fields
from odoo.http import request
from odoo.exceptions import AccessError, UserError
from ._compat import JSON, ok, err
from .auth import SUITE_PREFIXES
from .review import review_available
from .recruitment import recruitment_access

WORKSPACES = {
    'leave': ('Time off', 'hr.leave', ['display_name', 'employee_id', 'holiday_status_id', 'work_entry_type_id', 'date_from', 'date_to', 'number_of_days', 'state', 'first_approver_id', 'second_approver_id']),
    'allocations': ('Allocations & accrual plans', 'hr.leave.allocation', ['display_name', 'employee_id', 'holiday_status_id', 'work_entry_type_id', 'number_of_days', 'state', 'allocation_type', 'accrual_plan_id', 'date_from', 'date_to']),
    'public_days': ('Public holidays', 'resource.calendar.leaves', ['name', 'date_from', 'date_to', 'calendar_id']),
    'mandatory_days': ('Mandatory working days', 'hr.leave.mandatory.day', ['name', 'start_date', 'end_date']),
    'payslips': ('Payslips', 'hr.payslip', ['name', 'employee_id', 'date_from', 'date_to', 'state', 'struct_id', 'net_wage', 'basic_wage', 'gross_wage']),
    'batches': ('Payslip batches', 'hr.payslip.run', ['name', 'date_start', 'date_end', 'state']),
    'structures': ('Salary structures', 'hr.payroll.structure', ['name', 'code', 'type_id']),
    'rules': ('Salary rules & deductions', 'hr.salary.rule', ['name', 'code', 'category_id', 'sequence']),
    'contracts': ('Contracts', 'hr.contract', ['name', 'employee_id', 'date_start', 'date_end', 'wage', 'state']),
    'versions': ('Employee contracts', 'hr.version', ['display_name', 'employee_id', 'date_version', 'wage']),
    # Dot BD payroll — the Community answer to Odoo's Enterprise payroll.
    'dotbd_payslips': ('Payslips (Dot BD)', 'dotbd.payslip', ['name', 'employee_id', 'date_from', 'date_to', 'state', 'basic_wage', 'gross_amount', 'total_deductions', 'net_amount', 'paid_amount', 'remaining_amount']),
    'dotbd_batches': ('Payslip batches (Dot BD)', 'dotbd.payslip.batch', ['name', 'date_from', 'date_to', 'state', 'employee_count', 'total_gross', 'total_deductions', 'total_net']),
    'dotbd_templates': ('Salary templates', 'dotbd.salary.template', ['name', 'template_type', 'wage_type', 'currency_id']),
    'timesheets': ('Timesheets', 'account.analytic.line', ['date', 'name', 'unit_amount', 'project_id', 'task_id', 'employee_id']),
    'devices': ('Attendance devices', 'biometric.device.details', ['name']),
    'device_logs': ('Device logs', 'biometric.device.log', ['display_name']),
    # These punch models have no name field, so display_name reads back as
    # "zk.machine.attendance,12052" — the list has to ask for the punch itself.
    'zk_logs': ('ZKTeco attendance logs', 'zk.machine.attendance', ['display_name', 'employee_id', 'punching_time', 'punch_type', 'attendance_type', 'device_id', 'device_id_num', 'processed']),
    'hikvision_logs': ('Hikvision attendance logs', 'hikvision.machine.attendance', ['display_name', 'employee_id', 'punching_time', 'punch_type', 'attendance_type', 'device_id', 'device_id_num', 'processed']),
}
PAYROLL = {'payslips', 'batches', 'structures', 'rules', 'contracts', 'versions'}
DOTBD_PAYROLL = {'dotbd_payslips', 'dotbd_batches', 'dotbd_templates'}
DEVICES = {'devices', 'device_logs', 'zk_logs', 'hikvision_logs'}
PORTAL = ({'leave', 'allocations', 'public_days', 'mandatory_days', 'timesheets'}
          | PAYROLL | DOTBD_PAYROLL)


def installed():
    return set(request.env['ir.module.module'].sudo().search([
        ('name', 'in', list(SUITE_PREFIXES) + ['hr_payroll', 'hr_timesheet']),
        ('state', '=', 'installed')]).mapped('name'))


def permitted(key, modules, grant):
    env = request.env
    if key not in WORKSPACES:
        return False
    model = WORKSPACES[key][1]
    if model not in env:
        return False
    cfg = env['kormi.config'].get_singleton()
    if key in PAYROLL and 'hr_payroll' not in modules:
        return False
    # Payroll is one screen in the app: whichever backend the settings pick.
    if key in PAYROLL and cfg._payroll_backend() != 'native':
        return False
    if key in DOTBD_PAYROLL and cfg._payroll_backend() != 'dotbd':
        return False
    if key == 'timesheets' and not cfg._timesheets_enabled():
        return False
    if key in DEVICES and not modules.intersection(SUITE_PREFIXES):
        return False
    if env.user._is_internal():
        return env[model].has_access('read')
    if key in ({'batches', 'structures', 'rules'} | {'dotbd_batches', 'dotbd_templates'}) \
            and not (grant and grant.can_view_payroll_setup):
        return False
    payroll_keys = PAYROLL | DOTBD_PAYROLL
    return bool(grant and key in PORTAL
                and (key not in payroll_keys or grant.can_view_payroll))


def portal_domain(key, grant):
    if key == 'timesheets':
        # Own entries only: a portal grant is about attendance and payroll,
        # never someone else's logged time.
        return [('employee_id', '=', grant.employee_id.id)]
    if key in DOTBD_PAYROLL:
        ids = (grant._scoped_employee_ids() if grant.payroll_scope == 'scope'
               else grant.employee_id.ids)
        if key == 'dotbd_payslips':
            return [('employee_id', 'in', ids)]
        slips = request.env['dotbd.payslip'].sudo().search([('employee_id', 'in', ids)])
        if key == 'dotbd_batches':
            return [('id', 'in', slips.mapped('batch_id').ids)]
        return [('id', 'in', slips.mapped('template_id').ids)]
    if key in PAYROLL:
        ids = grant._scoped_employee_ids() if grant.payroll_scope == 'scope' else grant.employee_id.ids
    else:
        ids = grant._scoped_employee_ids() if grant.can_view_leave else grant.employee_id.ids
    if key in {'batches', 'structures', 'rules'}:
        slips = request.env['hr.payslip'].sudo().search([('employee_id', 'in', ids)])
        if key == 'batches':
            return [('id', 'in', slips.mapped('payslip_run_id').ids if 'payslip_run_id' in slips._fields else [])]
        structures = slips.mapped('struct_id')
        if key == 'structures':
            return [('id', 'in', structures.ids)]
        return [('id', 'in', structures.mapped('rule_ids').ids if 'rule_ids' in structures._fields else [])]
    if key == 'public_days':
        calendars = request.env['hr.employee'].sudo().browse(ids).mapped('resource_calendar_id').ids
        return [('resource_id', '=', False), '|', ('calendar_id', '=', False), ('calendar_id', 'in', calendars),
                '|', ('company_id', '=', False), ('company_id', '=', grant.company_id.id)]
    if key == 'mandatory_days':
        employees = request.env['hr.employee'].sudo().browse(ids)
        model = request.env['hr.leave.mandatory.day']
        domain = [('company_id', '=', grant.company_id.id)]
        for field, relation in [('department_ids', 'department_id'), ('resource_calendar_id', 'resource_calendar_id'), ('job_ids', 'job_id')]:
            if field in model._fields:
                domain += ['|', (field, '=', False), (field, 'in', employees.mapped(relation).ids)]
        return domain
    return [('employee_id', 'in', ids)]


def _action_allowed(env, action):
    """An action with group restrictions is for members of those groups only."""
    field = 'group_ids' if 'group_ids' in action._fields else 'groups_id'
    groups = action[field]
    if not groups:
        return True
    mine = env.user.all_group_ids if 'all_group_ids' in env.user._fields else env.user.groups_id
    return bool(groups & mine)


def _visible_action(env, model):
    """First window action for [model] this user may open. Discovered with
    sudo because Odoo 19 refuses non-admins a direct ir.actions.act_window
    read (the web client itself loads actions the same way)."""
    for action in env['ir.actions.act_window'].sudo().search([('res_model', '=', model)], limit=10):
        if _action_allowed(env, action):
            return action
    return None


class KormiWorkspaces(http.Controller):
    @http.route('/kormi/api/v1/workspaces/catalog', type=JSON, auth='user')
    def catalog(self):
        env = request.env
        modules = installed()
        grant = env['kormi.access.grant'].sudo()._resolve_for_user(env.uid)
        internal = env.user._is_internal()
        entries = []
        for key, (label, model, _) in WORKSPACES.items():
            if not permitted(key, modules, grant):
                continue
            action = _visible_action(env, model) if internal else None
            entries.append({'key': key, 'label': label, 'model': model,
                'action_id': action.id if action else None, 'internal': internal,
                'can_create': internal and env[model].has_access('create'),
                'can_edit': internal and env[model].has_access('write')})
        report_allowed = bool(modules.intersection(SUITE_PREFIXES)) and 'attendance.report.wizard' in env and (
            env['attendance.report.wizard'].has_access('create') if internal else bool(grant and grant.can_download_reports))
        if report_allowed:
            entries.append({'key': 'suite_download', 'label': 'Download attendance report', 'internal': False})
        # The suite's own attendance dashboard (KPIs, roster, month grid). The
        # suite shows everyone only to its officers/managers/admins and locks a
        # plain employee to themselves, so only those groups get the entry.
        suites = modules.intersection(SUITE_PREFIXES)
        if internal and suites and any(
                env.ref('%s.%s' % (prefix, name), raise_if_not_found=False)
                and env.user.has_group('%s.%s' % (prefix, name))
                for prefix in suites
                for name in ('group_attendance_officer', 'group_attendance_manager',
                             'group_attendance_admin')):
            entries.append({'key': 'suite_dashboard', 'label': 'Attendance dashboard',
                            'internal': True})
        # One Payroll screen, drawn from whichever backend answers, plus
        # Timesheets when that app is installed. The app reads
        # capabilities.features to know which.
        cfg = env['kormi.config'].get_singleton()
        payroll_backend = cfg._payroll_backend()
        payroll_model = {'native': 'hr.payslip', 'dotbd': 'dotbd.payslip'}.get(payroll_backend)
        payroll_allowed = (
            bool(payroll_model and payroll_model in env
                 and env[payroll_model].has_access('read'))
            if internal else bool(grant and grant.can_view_payroll))
        if payroll_backend and payroll_allowed:
            entries.append({'key': 'payroll', 'label': 'Payroll',
                            'backend': payroll_backend, 'internal': internal})
        if cfg._timesheets_enabled():
            entries.append({'key': 'my_timesheets', 'label': 'My timesheets',
                            'internal': internal})
        if review_available(env):
            if internal:
                # Officers (write access) review others; plain employees are
                # not shown a review queue.
                review_allowed = env['hr.attendance'].has_access('write')
            else:
                review_allowed = bool(grant and (grant.can_view_review or grant.can_fix_review))
            if review_allowed:
                entries.append({'key': 'review', 'label': 'Attendance review',
                                'internal': internal,
                                'can_edit': internal or bool(grant and grant.can_fix_review)})
        if internal and 'hr.applicant' in env and recruitment_access(env.user)['can_view_recruitment']:
            entries.append({'key': 'recruitment', 'label': 'Recruitment', 'internal': True})
        if internal and modules.intersection(SUITE_PREFIXES):
            # Only installed-suite actions; their wizard/model ACLs still apply.
            data = env['ir.model.data'].sudo().search([('module', 'in', list(modules.intersection(SUITE_PREFIXES))), ('model', '=', 'ir.actions.act_window')])
            # sudo only to DISCOVER the actions (Odoo 19 lets only admins read
            # ir.actions.act_window directly); each is offered only if the
            # user is in its groups, and its model's ACLs still apply.
            actions = env['ir.actions.act_window'].sudo().browse(data.mapped('res_id')).exists()
            for action in actions.filtered(lambda a: _action_allowed(env, a)):
                model = action.res_model
                if model in env and ('report' in model or 'statement' in model) and env[model].has_access('read'):
                    entries.append({'key': 'report_%s' % action.id, 'label': action.name, 'model': model,
                        'action_id': action.id, 'internal': True, 'can_edit': env[model].has_access('write'),
                        'can_create': env[model].has_access('create')})
        return ok({'entries': entries, 'suite_installed': bool(modules.intersection(SUITE_PREFIXES)),
                   'payroll_installed': 'hr_payroll' in modules})

    @http.route('/kormi/api/v1/workspaces/records', type=JSON, auth='user')
    def records(self, key=None, record_id=None, offset=0):
        env = request.env
        grant = env['kormi.access.grant'].sudo()._resolve_for_user(env.uid)
        if not permitted(key, installed(), grant):
            return err('access_denied', 'This feature is unavailable or not permitted.')
        label, model_name, allowed_fields = WORKSPACES[key]
        model = env[model_name]
        # resource.calendar.leaves also holds every employee's time off
        # (resource_id set); only rows without a resource are holidays.
        domain = [('resource_id', '=', False)] if key == 'public_days' else []
        delegated_read = grant and ((key in {'leave', 'allocations', 'public_days', 'mandatory_days'} and grant.can_view_leave) or (key in PAYROLL and grant.can_view_payroll))
        if not env.user._is_internal() or delegated_read:
            model = model.sudo()
            domain = portal_domain(key, grant)
        if record_id:
            domain += [('id', '=', int(record_id))]
        names = [f for f in allowed_fields if f in model._fields]
        try:
            rows = model.search_read(domain, names, limit=80, offset=max(0, int(offset)), order='id desc')
            # Salary computation lines are read-only and only for an already
            # scoped payslip, never accepting a line ID independently.
            if key == 'payslips' and record_id and rows:
                slip = model.browse(rows[0]['id'])
                if 'line_ids' in slip._fields:
                    rows[0]['computation'] = [{'name': line.name, 'code': line.code, 'total': line.total} for line in slip.line_ids]
            if key == 'allocations' and record_id and rows:
                allocation = model.browse(rows[0]['id'])
                if 'accrual_plan_id' in allocation._fields and allocation.accrual_plan_id:
                    plan = allocation.accrual_plan_id
                    rows[0]['accrual_plan'] = {'name': plan.name}
                    if 'level_ids' in plan._fields:
                        rows[0]['accrual_plan']['levels'] = plan.level_ids.read([f for f in ['start_count', 'start_type', 'added_value', 'added_value_type', 'frequency', 'maximum_leave', 'accrual_validity', 'accrual_validity_type'] if f in plan.level_ids._fields])
            fields_meta = model.fields_get(names, attributes=['string', 'type'])
            return ok({'label': label, 'records': rows, 'fields': fields_meta, 'total': model.search_count(domain)})
        except AccessError:
            return err('access_denied', 'Odoo access rules do not allow these records.')


    @http.route('/kormi/api/v1/workspaces/report/download', type=JSON, auth='user', methods=['POST'])
    def report_download(self, date_from=None, date_to=None, report_type='summary'):
        env = request.env
        if not installed().intersection(SUITE_PREFIXES) or 'attendance.report.wizard' not in env:
            return err('module_missing', 'Install an attendance suite to download reports.')
        if report_type not in ('summary', 'detailed', 'anomaly', 'late_checkin'):
            return err('invalid_report')
        try:
            start, end = fields.Date.to_date(date_from), fields.Date.to_date(date_to)
            if not start or not end or start > end or (end - start).days > 366:
                return err('invalid_dates', 'Choose a date range of at most one year.')
        except (ValueError, TypeError):
            return err('invalid_dates')
        wizard_model = env['attendance.report.wizard']
        if env.user._is_internal():
            if not wizard_model.has_access('create'):
                return err('access_denied')
            try:
                employees = env['hr.employee'].search([('company_id', 'in', env.companies.ids)])
            except AccessError:
                return err('access_denied')
        else:
            grant = env['kormi.access.grant'].sudo()._resolve_for_user(env.uid)
            if not grant or not grant.can_download_reports:
                return err('access_denied')
            employees = env['hr.employee'].sudo().browse(grant._scoped_employee_ids())
            wizard_model = wizard_model.sudo()
        if not employees:
            return err('empty_scope')
        if len(employees) > 500:
            return err('scope_too_large', 'Use a scope of up to 500 employees for mobile exports.')
        try:
            wizard = wizard_model.create({'start_date': start, 'end_date': end,
                'employee_ids': [(6, 0, employees.ids)], 'report_type': report_type})
            wizard.action_generate_report()
            content = wizard.report_file
            if not content:
                return err('empty_report')
            env['kormi.audit.log']._record('report.download', note='%s: %s to %s' % (report_type, start, end), ip=request.httprequest.remote_addr)
            return ok({'filename': wizard.report_filename or 'attendance.xlsx', 'content': content.decode() if isinstance(content, bytes) else content})
        except (AccessError, UserError) as exc:
            return err('report_unavailable', str(exc))
