# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit
################################################################################
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class HrEmployee(models.Model):
    """Inherit the model to add field"""
    _inherit = 'hr.employee'

    # NOTE: In Odoo 19, employee_type moved to 'hr.version' model.
    # DO NOT redefine it here — overriding it on hr.employee causes a field
    # type conflict that crashes the entire model registry, making ALL our
    # custom fields (device_id_num, fp_template_count, etc.) undefined.

    device_id_num = fields.Char(string='ZK Device User ID',
                                help="Give the biometric device id")
    dotbd_payslip_count = fields.Integer(
        string='ZK Payslips', compute='_compute_dotbd_payslip_count')
    late_check_in_count = fields.Integer(
        string="Late Check-In", compute="_compute_late_check_in_count",
        help="Count of employee's late checkin")
    fp_template_count = fields.Integer(
        string='Biometrics', compute='_compute_fp_template_count',
        help='Number of biometric templates stored for this employee')
    dotbd_roster_count = fields.Integer(
        string='Roster Shifts', compute='_compute_dotbd_roster_count')
    dotbd_shift_template_id = fields.Many2one(
        'dotbd.shift.template', string='Current Shift',
        compute='_compute_dotbd_shift_template', store=False,
        help='The shift template this employee is currently assigned to. '
             'Managed from the shift template (Attendance → Roster → Shift Templates).')

    def _compute_dotbd_roster_count(self):
        Roster = self.env['dotbd.roster.line']
        for rec in self:
            rec.dotbd_roster_count = Roster.search_count([('employee_id', '=', rec.id)])

    def _compute_dotbd_shift_template(self):
        Assign = self.env['dotbd.shift.assignment']
        for rec in self:
            a = Assign.search([('employee_id', '=', rec.id)], limit=1)
            rec.dotbd_shift_template_id = a.template_id

    def action_view_dotbd_roster(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Roster'),
            'res_model': 'dotbd.roster.line',
            'view_mode': 'list,calendar,form',
            'domain': [('employee_id', '=', self.id)],
            'context': {'default_employee_id': self.id},
        }

    # ── Salary / Payroll link ─────────────────────────────────────────────
    dotbd_salary_assignment_id = fields.Many2one(
        'dotbd.employee.salary', string='Active Salary Assignment',
        compute='_compute_salary_info', store=False)
    dotbd_salary_template_id = fields.Many2one(
        'dotbd.salary.template', string='Salary Template',
        compute='_compute_salary_info', store=False)
    dotbd_basic_wage = fields.Monetary(
        string='Basic Wage (Template)',
        compute='_compute_salary_info', store=False,
        currency_field='dotbd_currency_id')
    dotbd_currency_id = fields.Many2one(
        'res.currency', compute='_compute_salary_info', store=False)

    def _compute_salary_info(self):
        """Fetch salary info from the active dotbd assignment,
        but wage is pulled from the contract/version (source of truth)."""
        Salary = self.env['dotbd.employee.salary']
        has_contract = ('hr.contract' in self.env and
                        hasattr(self.env['hr.contract'], 'wage'))
        has_version = ('hr.version' in self.env and
                       hasattr(self.env['hr.version'], 'wage'))
        for emp in self:
            assignment = Salary.search([
                ('employee_id', '=', emp.id),
                ('state', '=', 'active'),
            ], limit=1)
            emp.dotbd_salary_assignment_id = assignment
            emp.dotbd_salary_template_id = assignment.template_id if assignment else False
            emp.dotbd_currency_id = (
                assignment.currency_id if assignment
                else self.env.company.currency_id)

            # Wage: contract/version is the source of truth
            wage = 0.0
            if has_contract:
                contract = self.env['hr.contract'].search([
                    ('employee_id', '=', emp.id),
                    ('state', '=', 'open'),
                ], limit=1)
                if contract:
                    wage = contract.wage
            elif has_version:
                version = getattr(emp, 'version_id', False)
                if not version:
                    version = self.env['hr.version'].search([
                        ('employee_id', '=', emp.id),
                        ('active', '=', True),
                    ], limit=1, order='date_version desc')
                if version:
                    wage = version.wage
            # Fallback to assignment basic_wage if no contract
            if not wage and assignment:
                wage = assignment.basic_wage
            emp.dotbd_basic_wage = wage

    _device_id_num_unique = models.Constraint(
        'UNIQUE(device_id_num, company_id)',
        'The ZK Device User ID must be unique per company! Duplicate IDs lead to cross-assigned attendance.'
    )

    def _compute_dotbd_payslip_count(self):
        for rec in self:
            rec.dotbd_payslip_count = self.env['dotbd.payslip'].search_count([
                ('employee_id', '=', rec.id),
            ])

    def action_view_dotbd_payslips(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Payslips'),
            'res_model': 'dotbd.payslip',
            'view_mode': 'list,form',
            'domain': [('employee_id', '=', self.id)],
            'context': {'default_employee_id': self.id},
        }

    def _compute_fp_template_count(self):
        """Compute fingerprint template count"""
        for rec in self:
            rec.fp_template_count = self.env['biometric.fp.template'].search_count(
                [('employee_id', '=', rec.id)])

    def action_to_open_late_check_in_records(self):
        """
            :return: dictionary defining the action to open the late check-in
            records window.
            :rtype: dict
        """
        return {
            'name': _('Employee Late Check-in'),
            'domain': [('employee_id', '=', self.id)],
            'res_model': 'late.check.in',
            'type': 'ir.actions.act_window',
            'view_mode': 'list,form',
            'limit': 80}

    def _compute_late_check_in_count(self):
        """Compute the late check-in count"""
        for rec in self:
            rec.late_check_in_count = self.env['late.check.in'].search_count(
                [('employee_id', '=', rec.id)])

    def action_view_fp_templates(self):
        """View fingerprint templates for this employee."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Fingerprint Templates'),
            'res_model': 'biometric.fp.template',
            'view_mode': 'list,form',
            'domain': [('employee_id', '=', self.id)],
            'context': {'default_employee_id': self.id},
        }

    def _adms_capable_devices(self):
        """This employee's company's devices reachable over ADMS.

        Company-scoped: without this filter, an employee in one company
        could be offered — and default onto — a device that belongs to a
        different company, queuing a command that either targets hardware
        nobody in their company can even see in Odoo, or (once
        sync_user/enroll_fp reach it) writes this employee's PIN onto the
        wrong company's device.
        """
        self.ensure_one()
        return self.env['biometric.device.details'].search([
            ('connection_mode', 'in', ['adms', 'hybrid']),
            ('company_id', '=', self.company_id.id),
        ])

    def action_enroll_fingerprint(self):
        """Trigger fingerprint enrollment on an ADMS device.
        User selects which device and finger to enroll on."""
        self.ensure_one()
        if not self.device_id_num:
            raise UserError(_(
                'Please set the ZK Device User ID first before enrolling fingerprint.'))

        # Find ADMS/hybrid devices
        adms_devices = self._adms_capable_devices()
        if not adms_devices:
            raise UserError(_(
                'No ADMS or Hybrid devices configured. '
                'Fingerprint enrollment from Odoo requires a device in Cloud (ADMS) or Hybrid mode.'))

        # Open enrollment wizard
        return {
            'type': 'ir.actions.act_window',
            'name': _('Enroll Fingerprint'),
            'res_model': 'adms.device.command',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_command_type': 'enroll_fp',
                'default_employee_id': self.id,
                'default_device_id': adms_devices[0].id if len(adms_devices) == 1 else False,
            },
        }

    def action_sync_to_zk_device(self):
        """Create/update this employee's user record on their company's
        ZKTeco ADMS device(s) — 'DATA UPDATE USERINFO', the same command
        the device-level "Sync All Employees" button queues in bulk, but
        for one employee instead of the whole roster.

        Queues one command per ADMS/hybrid device: ADMS has no concept of
        "all devices" — each terminal has its own independent user table, so
        an employee who badges at two doors needs the command queued to
        both. Fingerprint templates are a separate step
        (:meth:`action_enroll_fingerprint`) — this only creates the PIN/name
        entry a template then attaches to; enrolling a template for a PIN
        the device has never heard of is what the device rejects with a
        non-zero Return code.
        """
        self.ensure_one()
        if not self.device_id_num:
            raise UserError(_(
                'Set ZK Device User ID first — ADMS needs a PIN to create '
                'the user under.'))
        devices = self._adms_capable_devices()
        if not devices:
            raise UserError(_(
                'No ADMS or Hybrid devices configured for this company.'))
        self.env['adms.device.command'].create([{
            'device_id': device.id,
            'command_type': 'sync_user',
            'employee_id': self.id,
        } for device in devices])
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Queued'),
                'message': _('User sync queued for %s on %s device(s). It '
                            'will be created/updated on the device\'s next '
                            'poll.') % (self.name, len(devices)),
                'type': 'success',
                'sticky': False,
            }
        }

    def _dotbd_mandatory_dates(self, date_from, date_to):
        """Return the set of dates in [date_from, date_to] on which THIS employee
        must work per Odoo's Mandatory Days (``hr.leave.mandatory.day``), scoped
        by company -> department -> working schedule.

        A mandatory day overrides a normal off-day / weekend: on such a date the
        employee is expected to work, so reports treat it as a working day
        (absence counts as Absent and it is excluded from the weekend tally).
        Public holidays still take precedence and are handled separately.
        Returns an empty set when hr_holidays is not installed.
        """
        from datetime import timedelta
        self.ensure_one()
        if 'hr.leave.mandatory.day' not in self.env:
            return set()
        md_recs = self.env['hr.leave.mandatory.day'].sudo().search([
            ('start_date', '<=', date_to),
            ('end_date', '>=', date_from),
        ])
        if not md_recs:
            return set()
        cal = (getattr(self, 'resource_calendar_id', None)
               or getattr(self.company_id, 'resource_calendar_id', None))
        cal_id = cal.id if cal else False
        dept_id = self.department_id.id
        company_id = self.company_id.id
        result = set()
        for md in md_recs:
            if md.company_id.id and md.company_id.id != company_id:
                continue
            if md.department_ids and dept_id not in md.department_ids.ids:
                continue
            if md.resource_calendar_id and md.resource_calendar_id.id != cal_id:
                continue
            dd = md.start_date if md.start_date >= date_from else date_from
            end = md.end_date if md.end_date <= date_to else date_to
            while dd <= end:
                result.add(dd)
                dd += timedelta(days=1)
        return result

    def _dotbd_employee_code(self):
        """The employee's own code (e.g. CSM-18) for reports.

        Many databases add an ``employee_code`` field through another module;
        this suite does not depend on it, so it is read only when present,
        falling back to Odoo's Badge ID and Identification No.
        """
        self.ensure_one()
        code = self['employee_code'] if 'employee_code' in self._fields else False
        if code in (False, None, '', 'New'):
            code = False
        return code or self.barcode or self.identification_id or ''

    @api.model
    def _dotbd_company_weekend_config(self):
        """Read the module Weekend Days settings once.

        Returns ``(weekend_days, weekend_configured)`` where ``weekend_days`` is
        the set of weekday ints (0=Mon … 6=Sun) ticked as weekend, and
        ``weekend_configured`` is True once the settings have been saved at least
        once (so an all-unchecked save means a real 7-day work week).
        """
        ICP = self.env['ir.config_parameter'].sudo()
        codes = {0: 'mon', 1: 'tue', 2: 'wed', 3: 'thu', 4: 'fri', 5: 'sat', 6: 'sun'}
        weekend_days = {
            n for n, c in codes.items()
            if ICP.get_param('dotbd_hr_zk_attendance_suite.weekend_%s' % c, 'False')
            in ('True', '1', 'true')
        }
        weekend_configured = bool(ICP.search(
            [('key', '=', 'dotbd_hr_zk_attendance_suite.weekend_fri')], limit=1))
        return weekend_days, weekend_configured

    def _dotbd_weekend_weekdays(self, weekend_days=None, weekend_configured=None):
        """Return the set of weekday integers (0=Mon … 6=Sun) that are OFF
        (non-working) for THIS employee. Single source of truth for weekend /
        off-day detection across the dashboard, statements, payslip and exports.

        Precedence (company policy with per-employee override):
          1. The employee's OWN working schedule — a ``resource_calendar_id`` that
             is set AND differs from the company's default calendar. Off-days are
             the weekdays with no attendance line. This lets employees in the same
             company have different days off.
          2. The company weekend policy (module Settings → Weekend Days). Once it
             has been saved (``weekend_configured``) it is authoritative — an empty
             set means a 7-day work week (no weekend at all). This takes priority
             over the default company calendar so unchecking every box really does
             give a 7-day week.
          3. Fallback: Friday + Saturday when nothing has ever been configured.

        Pass ``weekend_days`` / ``weekend_configured`` (from
        ``_dotbd_company_weekend_config``) to avoid re-reading the config for
        every employee; when omitted they are read on demand.
        """
        self.ensure_one()
        if weekend_days is None or weekend_configured is None:
            weekend_days, weekend_configured = self._dotbd_company_weekend_config()
        emp_cal = getattr(self, 'resource_calendar_id', None)
        company_cal = getattr(self.company_id, 'resource_calendar_id', None)
        if emp_cal and emp_cal != company_cal and emp_cal.attendance_ids:
            working = {int(line.dayofweek) for line in emp_cal.attendance_ids}
            return set(range(7)) - working
        if weekend_configured:
            return set(weekend_days)
        return set(weekend_days) if weekend_days else {4, 5}

