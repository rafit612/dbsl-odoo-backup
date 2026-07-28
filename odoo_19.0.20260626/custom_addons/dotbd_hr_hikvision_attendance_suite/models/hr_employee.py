# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit
################################################################################
from odoo import api, fields, models, _
from odoo.exceptions import UserError

from .hikvision_isapi import HikvisionError, HikvisionNotSupported


class HrEmployee(models.Model):
    """Inherit the model to add field"""
    _inherit = 'hr.employee'

    # NOTE: In Odoo 19, employee_type moved to 'hr.version' model.
    # DO NOT redefine it here — overriding it on hr.employee causes a field
    # type conflict that crashes the entire model registry, making ALL our
    # custom fields (device_id_num, fp_template_count, etc.) undefined.

    device_id_num = fields.Char(string='Hikvision Device User ID',
                                help="Give the biometric device id")
    dotbd_payslip_count = fields.Integer(
        string='Hikvision Payslips', compute='_compute_dotbd_payslip_count')
    late_check_in_count = fields.Integer(
        string="Late Check-In", compute="_compute_late_check_in_count",
        help="Count of employee's late checkin")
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
        'The Hikvision Device User ID must be unique per company! Duplicate IDs lead to cross-assigned attendance.'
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

    # ==================== ISAPI ENROLMENT ====================
    def _isapi_capable_device(self):
        """The one device this employee can be enrolled on over ISAPI.

        Push-only devices cannot be reached directly, so they are excluded.
        Multiple candidates need a human choice — the caller opens a wizard
        instead of guessing.
        """
        self.ensure_one()
        return self.env['biometric.device.details'].search(
            [('connection_mode', '!=', 'push')])

    def _ensure_device_user_exists(self, api):
        """Create the user on the device first if this is its first enrolment.

        Face/card/fingerprint attach to an existing ``employeeNo`` — verified
        live: uploading a face for a user that doesn't exist yet fails with
        ``employeeNoNotExist``.
        """
        if not api.user_exists(self.device_id_num):
            api.create_user(self.device_id_num, self.name)

    def action_enroll_card(self):
        """Open the card-enrolment wizard for this employee."""
        self.ensure_one()
        if not self.device_id_num:
            raise UserError(_(
                'Set Device User ID first — the card is attached to that ID '
                'on the device.'))
        devices = self._isapi_capable_device()
        if not devices:
            raise UserError(_(
                'No device configured with Direct or Hybrid connection mode. '
                'Card enrolment needs Odoo to reach the device directly.'))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Enrol Card'),
            'res_model': 'hikvision.card.enroll.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_employee_id': self.id,
                'default_device_id': devices[0].id if len(devices) == 1 else False,
            },
        }

    def action_upload_face_to_device(self):
        """Open a preview wizard before sending a photo as a face template.

        Deliberately not a one-click action: ``image_1920`` is never empty on
        a normal employee — Odoo fills it with a generated placeholder avatar
        even when no photo was ever uploaded, so a not-empty check cannot
        distinguish a real photo from that placeholder. Showing the exact
        image and asking for confirmation is what actually prevents enrolling
        a cartoon avatar as someone's biometric face.
        """
        self.ensure_one()
        if not self.device_id_num:
            raise UserError(_('Set Device User ID first.'))
        devices = self._isapi_capable_device()
        if not devices:
            raise UserError(_(
                'No device configured with Direct or Hybrid connection mode.'))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Upload Face Photo'),
            'res_model': 'hikvision.face.upload.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_employee_id': self.id,
                'default_device_id': devices[0].id if len(devices) == 1 else False,
            },
        }

    def action_capture_fingerprint_isapi(self):
        """Ask the device to capture this employee's fingerprint now.

        Interactive: the person must place their finger on the reader while
        this runs. Call with a generous timeout — the ISAPI request blocks
        until the device either captures a print or itself times out.
        """
        self.ensure_one()
        if not self.device_id_num:
            raise UserError(_('Set Device User ID first.'))
        devices = self._isapi_capable_device()
        if not devices:
            raise UserError(_(
                'No device configured with Direct or Hybrid connection mode.'))
        if len(devices) > 1:
            raise UserError(_(
                'Multiple devices are configured — walk up to the specific '
                'device and use its own form to capture a fingerprint.'))
        device = devices[0]

        try:
            with device._get_isapi(timeout=25) as api:
                self._ensure_device_user_exists(api)
                api.capture_fingerprint(finger_no=1, timeout=25)
        except HikvisionNotSupported as error:
            raise UserError(_(
                'This device does not support fingerprint capture.\n\n%s') % error)
        except HikvisionError as error:
            device._record_isapi_result(False, str(error))
            raise UserError(_(
                'Fingerprint capture failed for %(employee)s.\n\n%(error)s\n\n'
                'Make sure %(name)s pressed a finger on the reader while this '
                'was running.'
            ) % {'employee': self.name, 'error': error, 'name': self.name})
        device._record_isapi_result(True)

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Fingerprint captured'),
                'message': _('%s\'s fingerprint was enrolled on %s.')
                          % (self.name, device.name),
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
            if ICP.get_param('dotbd_hr_hikvision_attendance_suite.weekend_%s' % c, 'False')
            in ('True', '1', 'true')
        }
        weekend_configured = bool(ICP.search(
            [('key', '=', 'dotbd_hr_hikvision_attendance_suite.weekend_fri')], limit=1))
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

