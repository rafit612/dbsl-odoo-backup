# -*- coding: utf-8 -*-
"""The permission model for portal users.

Why this exists at all
----------------------
Portal users have no ACL on hr.attendance / hr.employee / hr.leave, and the
obvious workaround does not exist: every group_attendance_* group in our
biometric suites carries implied_ids = base.group_user, so granting one silently
promotes a portal user to a billable internal user.

So access for a non-user is expressed here, as data, and enforced by the
endpoints in controllers/portal.py. Nothing in this model grants ORM rights.
"""
import logging

from odoo import api, fields, models, release
from odoo.exceptions import ValidationError

# odoo.models.Constraint is 19.0+ only. On 18.0 it does not exist at all;
# on 19+, the legacy _sql_constraints list is silently ignored (a known
# trap — see docs/kormi-hr memory). So this genuinely needs two branches,
# not a shim: a class body 'if' just conditionally defines the attribute.

_logger = logging.getLogger(__name__)


class KormiAccessGrant(models.Model):
    _name = 'kormi.access.grant'
    _description = 'kormiDotHRM Mobile Access Grant'
    _order = 'user_id, id'
    _rec_name = 'display_name'

    active = fields.Boolean(default=True)
    user_id = fields.Many2one(
        'res.users', string='Portal User', required=True, ondelete='cascade',
        index=True,
        help='The user this grant applies to. Normally a portal user — an '
             'internal user already has ordinary ORM access and does not need '
             'a grant.')
    employee_id = fields.Many2one(
        'hr.employee', string='Employee', required=True, ondelete='cascade',
        index=True,
        help="The employee record this user acts as. Their own attendance and "
             "profile resolve from here, and 'team' scope means this "
             "employee's direct reports.")
    company_id = fields.Many2one(
        'res.company', related='employee_id.company_id', store=True, index=True)

    expires_on = fields.Date(
        string='Expires On',
        help='Optional. After this date the grant stops working; the record is '
             'kept for audit.')
    is_expired = fields.Boolean(
        compute='_compute_is_expired', search='_search_is_expired')

    # ── Role ────────────────────────────────────────────────────────────────
    # A portal user can be a manager. That is the whole point of this model:
    # "manager" in Odoo normally means hr.group_hr_user, which implies
    # base.group_user and therefore a paid seat. Here it is a role on a grant
    # instead, so a team lead can approve their team's time without becoming a
    # billable internal user.
    #
    # The role is a preset, not a lock. Choosing one fills in the scope and
    # capabilities below to the sensible defaults for that role, and they stay
    # editable afterwards — real org charts always have someone who needs one
    # extra permission, and a rigid role would force them onto a fake one.
    role = fields.Selection([
        ('employee', 'Employee — own records only'),
        ('manager_read', 'Manager — read only'),
        ('manager_write', 'Manager — read and write'),
    ], string='Role', default='employee', required=True, index=True,
        help='Sets the scope and permissions below to the defaults for this '
             'role. You can still adjust any individual permission afterwards.')

    is_manager = fields.Boolean(compute='_compute_is_manager', store=True,
                                string='Manager')

    # ── Scope ───────────────────────────────────────────────────────────────
    scope_type = fields.Selection([
        ('self', 'Own records only'),
        ('team', 'Own + direct reports'),
        ('department', 'Selected departments'),
        ('company', 'Whole company'),
        ('custom', 'Selected employees'),
    ], string='Data Scope', default='self', required=True,
        help='Which employees this user may see. Enforced server-side on every '
             'call; the app is never trusted to filter.')
    department_ids = fields.Many2many(
        'hr.department', string='Departments',
        help="Used when Data Scope is 'Selected departments'.")
    employee_ids = fields.Many2many(
        'hr.employee', 'kormi_grant_employee_rel', 'grant_id', 'employee_id',
        string='Employees',
        help="Used when Data Scope is 'Selected employees'.")

    # ── Capabilities (additive; nothing implies anything else) ──────────────
    can_view_attendance = fields.Boolean('View Attendance', default=True)
    can_edit_attendance = fields.Boolean(
        'Edit Attendance',
        help='Allows a non-user to change attendance records inside their '
             'scope. Every edit is written to the audit log.')
    can_checkin_mobile = fields.Boolean('Check In / Out from Mobile', default=True)
    can_view_team = fields.Boolean('View Team')
    can_request_leave = fields.Boolean('Request Leave')
    can_approve_leave = fields.Boolean('Approve Leave')
    can_view_payroll = fields.Boolean('View Own Payroll')

    include_descendants = fields.Boolean('Include Organisation Downline',
        help='For team scope, include all levels below this employee. Disable for direct reports only.')
    can_view_leave = fields.Boolean('View Scoped Time Off')
    can_download_reports = fields.Boolean('Download Attendance Reports')
    # Attendance review (ZKTeco / Hikvision suites): punches the suite flagged
    # for HR. Viewing and fixing are separate so a manager can be trusted to
    # look before being trusted to change payroll-relevant times.
    can_view_review = fields.Boolean(
        'View Attendance Review',
        help='See flagged punches (missing check-out, duplicates…) for the '
             'people in the data scope.')
    can_fix_review = fields.Boolean(
        'Approve / Correct Attendance Review',
        help='Approve a flagged punch as recorded, or correct its times, for '
             'the people in the data scope. Every change is audited.')
    # Read-only windows on Odoo apps a portal user has no rights in. Viewing
    # never implies acting: no create, submit, approve or refuse comes with it.
    can_view_expenses = fields.Boolean(
        'View Scoped Expenses',
        help='Read the expenses of the people in the data scope (Odoo '
             'Expenses). Read only.')
    can_view_approvals = fields.Boolean(
        'View Scoped Approval Requests',
        help='Read the Odoo Approvals requests made by the people in the data '
             'scope (Enterprise). Read only.')
    can_view_payroll_setup = fields.Boolean('View Related Payroll Setup', help='Read the batches, structures and salary rules referenced by payslips inside the payroll scope. Never grants editing.')
    payroll_scope = fields.Selection([('self', 'Own payslips'), ('scope', 'Payslips in data scope')],
        default='self', required=True, string='Payroll Read Scope')

    # ── Geofence binding ────────────────────────────────────────────────────
    require_geofence = fields.Boolean(
        'Require Geofence',
        help='When set, mobile check-in for this user is refused outside the '
             'sites below. Overrides the global setting for this user only.')
    site_ids = fields.Many2many('kormi.site', string='Allowed Sites')

    device_count = fields.Integer(compute='_compute_device_count')
    display_name = fields.Char(compute='_compute_display_name', store=False)

    if release.version_info[0] < 19:
        _sql_constraints = [
            ('user_employee_uniq', 'UNIQUE (user_id, employee_id)',
             'This user already has a grant for that employee.'),
        ]
    else:
        _user_employee_uniq = models.Constraint(
            'UNIQUE (user_id, employee_id)',
            'This user already has a grant for that employee.')

    # ── Computes ────────────────────────────────────────────────────────────

    @api.depends('user_id', 'employee_id')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = '%s → %s' % (
                rec.user_id.name or '?', rec.employee_id.name or '?')

    @api.depends('role')
    def _compute_is_manager(self):
        for rec in self:
            rec.is_manager = rec.role in ('manager_read', 'manager_write')

    # The defaults each role stands for, in one place so the onchange, the
    # capabilities endpoint and the tests cannot disagree about what
    # "read-only manager" means.
    ROLE_PRESETS = {
        'employee': {
            'scope_type': 'self',
            'can_view_attendance': True,
            'can_edit_attendance': False,
            'can_checkin_mobile': True,
            'can_view_team': False,
            'can_request_leave': True,
            'can_approve_leave': False,
            'can_view_payroll': False,
        },
        'manager_read': {
            'scope_type': 'team',
            'can_view_attendance': True,
            'can_edit_attendance': False,
            'can_view_leave': True,
            'can_view_review': True,
            'can_download_reports': True,
            'can_view_expenses': True,
            'can_view_approvals': True,
            'can_checkin_mobile': True,
            'can_view_team': True,
            'can_request_leave': True,
            'can_approve_leave': False,
            'can_view_payroll': False,
        },
        'manager_write': {
            'scope_type': 'team',
            'can_view_attendance': True,
            'can_edit_attendance': True,
            'can_view_leave': True,
            'can_view_review': True,
            'can_download_reports': True,
            'can_view_expenses': True,
            'can_view_approvals': True,
            'can_checkin_mobile': True,
            'can_view_team': True,
            'can_request_leave': True,
            'can_approve_leave': True,
            'can_view_payroll': False,
        },
    }

    @api.onchange('role')
    def _onchange_role(self):
        """Apply the role's preset. Only ever called from the form, so a
        script or an import that sets capabilities explicitly is left alone."""
        for rec in self:
            preset = self.ROLE_PRESETS.get(rec.role)
            if preset:
                rec.update(preset)

    @api.depends('expires_on')
    def _compute_is_expired(self):
        today = fields.Date.context_today(self)
        for rec in self:
            rec.is_expired = bool(rec.expires_on and rec.expires_on < today)

    def _search_is_expired(self, operator, value):
        """Make the computed flag filterable from the search view.

        Odoo 19 normalises `('is_expired', '=', True)` into an `in` operator
        with an OrderedSet value, so this must not assume the raw operator or a
        list/tuple value — that mistake returns zero rows silently.
        """
        truthy = {True, 'True', 1}
        if operator in ('in', 'not in'):
            wanted = any(v in truthy for v in value)
            negate = operator == 'not in'
        elif operator in ('=', '!='):
            wanted = value in truthy
            negate = operator == '!='
        else:
            raise NotImplementedError(
                'is_expired supports =, !=, in and not in, not %r' % operator)
        if negate:
            wanted = not wanted

        today = fields.Date.context_today(self)
        expired = [('expires_on', '!=', False), ('expires_on', '<', today)]
        if wanted:
            return expired
        return ['|', ('expires_on', '=', False), ('expires_on', '>=', today)]

    def _compute_device_count(self):
        if not self.ids:
            for rec in self:
                rec.device_count = 0
            return
        groups = self.env['kormi.device'].sudo()._read_group(
            [('user_id', 'in', self.mapped('user_id').ids),
             ('revoked', '=', False)],
            groupby=['user_id'], aggregates=['__count'])
        counts = {u.id: c for u, c in groups}
        for rec in self:
            rec.device_count = counts.get(rec.user_id.id, 0)

    # ── Validation ──────────────────────────────────────────────────────────

    @api.constrains('scope_type', 'department_ids', 'employee_ids')
    def _check_scope_targets(self):
        for rec in self:
            if rec.scope_type == 'department' and not rec.department_ids:
                raise ValidationError(
                    "Pick at least one department, or change the Data Scope.")
            if rec.scope_type == 'custom' and not rec.employee_ids:
                raise ValidationError(
                    "Pick at least one employee, or change the Data Scope.")

    @api.constrains('require_geofence', 'site_ids')
    def _check_geofence_sites(self):
        for rec in self:
            if rec.require_geofence and not rec.site_ids:
                raise ValidationError(
                    "Requiring a geofence with no allowed sites would block "
                    "every check-in. Add a site, or clear Require Geofence.")

    @api.onchange('user_id')
    def _onchange_user_id(self):
        """Warn rather than block — an internal user with a grant is unusual
        but not wrong (it is how you test one)."""
        if self.user_id and self.user_id._is_internal():
            return {'warning': {
                'title': "Internal user",
                'message': (
                    "%s is an internal user and already has ordinary access. "
                    "A grant can additionally scope mobile workday reads; native Odoo editing still uses this user's own access rights."
                ) % self.user_id.name}}

    # ── Resolution (the only entry point the controllers use) ───────────────

    @api.model
    def _resolve_for_user(self, uid):
        """Return the single active, unexpired grant for `uid`, or empty.

        Deliberately returns one record, not a set: two grants for one user
        would make 'which capabilities apply' ambiguous, and ambiguity in a
        permission check resolves to a bug. The unique constraint is per
        (user, employee), so a user with two employees must be handled
        explicitly rather than by silently picking the first.
        """
        today = fields.Date.context_today(self)
        grants = self.sudo().search([
            ('user_id', '=', uid),
            ('active', '=', True),
            '|', ('expires_on', '=', False), ('expires_on', '>=', today),
        ])
        if len(grants) > 1:
            _logger.warning(
                'kormi: uid %s has %s active grants; refusing to guess. '
                'Grant ids: %s', uid, len(grants), grants.ids)
            return self.browse()
        return grants

    def _employee_domain(self):
        """Translate this grant's scope into an hr.employee domain."""
        self.ensure_one()
        emp = self.employee_id
        if self.scope_type == 'self':
            return [('id', '=', emp.id)]
        if self.scope_type == 'team':
            reports = self.env['hr.employee'].sudo().search(
                ([('id', 'child_of', emp.id)] if self.include_descendants else [('parent_id', '=', emp.id)]))
            return [('id', 'in', [emp.id] + reports.ids)]
        if self.scope_type == 'department':
            return [('department_id', 'in', self.department_ids.ids)]
        if self.scope_type == 'company':
            return [('company_id', '=', emp.company_id.id)]
        if self.scope_type == 'custom':
            return [('id', 'in', list(set(self.employee_ids.ids + [emp.id])))]
        # Unknown scope must fail closed, never open.
        _logger.error('kormi: unknown scope_type %r on grant %s',
                      self.scope_type, self.id)
        return [('id', '=', 0)]

    def _scoped_employee_ids(self):
        self.ensure_one()
        return self.env['hr.employee'].sudo().search(
            self._employee_domain()).ids

    def _may_touch_employee(self, employee_id):
        """True when `employee_id` falls inside this grant's scope."""
        self.ensure_one()
        return int(employee_id) in self._scoped_employee_ids()

    # ── Actions ─────────────────────────────────────────────────────────────

    def action_view_devices(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Enrolled Devices',
            'res_model': 'kormi.device',
            'view_mode': 'list,form',
            'domain': [('user_id', '=', self.user_id.id)],
            'context': {'default_user_id': self.user_id.id},
        }

    def action_generate_token(self):
        """Mint a mobile token for this grant's user and show it once."""
        self.ensure_one()
        device, key = self.env['kormi.device']._enrol(
            self.user_id, label='Manual (from grant)')
        return {
            'type': 'ir.actions.act_window',
            'name': 'Mobile Token',
            'res_model': 'kormi.device',
            'res_id': device.id,
            'view_mode': 'form',
            'target': 'new',
            'context': {'kormi_plaintext_key': key},
        }
