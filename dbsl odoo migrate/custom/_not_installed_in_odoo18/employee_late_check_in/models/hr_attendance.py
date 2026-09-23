# -*- coding: utf-8 -*-
import pytz
from datetime import datetime, timedelta
from odoo import fields, models, api


class HrAttendance(models.Model):
    """Inherit the module to add fields and methods"""
    _inherit = 'hr.attendance'

    late_check_in = fields.Integer(
        string="Actual Late Time (Minutes)",
        compute="_compute_late_check_in",
        help="This shows the actual duration of the employee's tardiness (without tolerance).",
        store=True,
        optional="hide")  # Hidden by default - for detailed analysis

    tolerance_late_time = fields.Integer(
        string="Tolerance Late Time (Minutes)",
        compute="_compute_tolerance_late_time",
        help="Late time after applying tolerance settings. 0 means within tolerance limit.",
        store=True,
        optional="show")  # Visible by default - main business field

    is_within_tolerance = fields.Boolean(
        string="Within Tolerance",
        compute="_compute_tolerance_late_time",
        help="True if the employee is within the late tolerance limit.",
        store=True,
        optional="show")  # Visible by default - shows compliance status

    # ADD THIS MISSING FIELD
    is_automatic_checkout = fields.Boolean(
        string="Auto Checkout by Odoo Bot",
        default=False,
        help="True if this checkout was automatically performed by Odoo system.",
        optional="show")  # Visible by default - shows if checkout was automatic

    @api.depends('check_in', 'employee_id.contract_id.resource_calendar_id.attendance_ids')
    def _compute_late_check_in(self):
        """Calculate actual late check-in minutes without applying tolerance."""
        for rec in self:
            rec.late_check_in = 0
            if rec.employee_id.contract_id and rec.check_in:
                for schedule in rec.sudo().employee_id.contract_id.resource_calendar_id.sudo().attendance_ids:
                    if (schedule.dayofweek == str(rec.sudo().check_in.weekday()) and
                            schedule.day_period == 'morning'):
                        dt = rec.check_in
                        # Use employee's timezone
                        employee_tz = rec.employee_id.tz or rec.employee_id.company_id.partner_id.tz or 'UTC'
                        if employee_tz in pytz.all_timezones:
                            old_tz = pytz.timezone('UTC')
                            new_tz = pytz.timezone(employee_tz)
                            dt = old_tz.localize(dt).astimezone(new_tz)

                        str_time = dt.strftime("%H:%M")
                        check_in_date = datetime.strptime(str_time, "%H:%M").time()
                        start_date = datetime.strptime(
                            '{0:02.0f}:{1:02.0f}'.format(*divmod(
                                schedule.hour_from * 60, 60)), "%H:%M").time()

                        check_in = timedelta(hours=check_in_date.hour, minutes=check_in_date.minute)
                        start_date = timedelta(hours=start_date.hour, minutes=start_date.minute)

                        if check_in > start_date:
                            final = check_in - start_date
                            rec.late_check_in = final.total_seconds() / 60

    @api.depends('late_check_in')
    def _compute_tolerance_late_time(self):
        """Calculate late time after applying tolerance settings."""
        for rec in self:
            # Get tolerance parameter from system configuration
            minutes_after = int(self.env['ir.config_parameter'].sudo().get_param(
                'late_check_in_after', default=0))

            if rec.late_check_in > minutes_after:
                rec.tolerance_late_time = rec.late_check_in - minutes_after
                rec.is_within_tolerance = False
            else:
                rec.tolerance_late_time = 0
                rec.is_within_tolerance = True

    def late_check_in_records(self):
        """Function creates records in late.check.in model for employees who were late
        (now simplified since tolerance is already calculated)"""
        max_limit = int(self.env['ir.config_parameter'].sudo().get_param(
            'maximum_minutes', default=0))

        # Get existing late check-in records
        existing_late_records = self.env['late.check.in'].sudo().search([])
        existing_attendance_ids = set(existing_late_records.mapped('attendance_id.id'))

        for rec in self.sudo():
            # Skip if within tolerance or exceeds max limit
            if rec.is_within_tolerance or (max_limit > 0 and rec.late_check_in > max_limit):
                continue

            record_data = {
                'employee_id': rec.employee_id.id,
                'late_minutes': rec.tolerance_late_time,  # Use tolerance-adjusted time
                'date': rec.check_in.date(),
                'attendance_id': rec.id,
            }

            if rec.id not in existing_attendance_ids:
                # Create new late check-in record
                self.env['late.check.in'].sudo().create(record_data)
            else:
                # Update existing record
                existing_record = existing_late_records.filtered(
                    lambda x: x.attendance_id.id == rec.id
                )
                if existing_record:
                    existing_record.write(record_data)

    @api.model
    def automatic_checkout_employees(self):
        """Automatically checkout employees who forgot to checkout.
        This method can be called by a scheduled action (cron job)."""
        # Find employees who are currently checked in but should be checked out
        open_attendances = self.search([
            ('check_out', '=', False),  # No checkout time
            ('check_in', '<=', fields.Datetime.now() - timedelta(hours=12))  # Checked in more than 12 hours ago
        ])

        for attendance in open_attendances:
            # Calculate automatic checkout time based on work schedule
            checkout_time = self._calculate_automatic_checkout_time(attendance)
            if checkout_time:
                attendance.write({
                    'check_out': checkout_time,
                    'is_automatic_checkout': True
                })
                # Log the automatic checkout
                attendance.message_post(
                    body=f"Automatic checkout performed by system at {checkout_time}"
                )

    def _calculate_automatic_checkout_time(self, attendance):
        """Calculate the automatic checkout time based on employee's work schedule."""
        if not attendance.employee_id.contract_id:
            return False

        # Get work schedule for the day
        resource_calendar = attendance.employee_id.contract_id.resource_calendar_id
        if not resource_calendar:
            return False

        # Find evening schedule for the checkout day
        for schedule in resource_calendar.attendance_ids:
            if (schedule.dayofweek == str(attendance.check_in.weekday()) and
                    schedule.day_period == 'afternoon'):

                # Convert schedule end time to actual datetime
                checkout_date = attendance.check_in.date()
                end_time = '{0:02.0f}:{1:02.0f}'.format(*divmod(schedule.hour_to * 60, 60))
                checkout_datetime = datetime.strptime(
                    f"{checkout_date} {end_time}", "%Y-%m-%d %H:%M"
                )

                # Convert to UTC (assuming schedule is in employee timezone)
                employee_tz = attendance.employee_id.tz or 'UTC'
                if employee_tz in pytz.all_timezones:
                    local_tz = pytz.timezone(employee_tz)
                    utc_tz = pytz.timezone('UTC')
                    checkout_datetime = local_tz.localize(checkout_datetime).astimezone(utc_tz)

                return checkout_datetime.replace(tzinfo=None)

        return False

    def unlink(self):
        """Override the unlink method to delete corresponding records in late.check.in model"""
        late_records_to_delete = self.env['late.check.in'].sudo().search([
            ('attendance_id', 'in', self.ids)
        ])
        late_records_to_delete.unlink()
        return super(HrAttendance, self).unlink()

    @api.model_create_multi
    def create(self, vals_list):
        """Override create to automatically generate late check-in records"""
        records = super(HrAttendance, self).create(vals_list)
        # Trigger late check-in record creation for new attendance records
        records.create_late_check_in_records()
        return records

    def write(self, vals):
        """Override write to update late check-in records when attendance is modified"""
        result = super(HrAttendance, self).write(vals)
        # If check_in or check_out is updated, refresh late check-in records
        if 'check_in' in vals or 'check_out' in vals:
            self.create_late_check_in_records()
        return result

    def create_late_check_in_records(self):
        """Create/update late check-in records for current attendance records"""
        minutes_after = int(self.env['ir.config_parameter'].sudo().get_param(
            'late_check_in_after', default=0))
        max_limit = int(self.env['ir.config_parameter'].sudo().get_param(
            'maximum_minutes', default=0))

        for rec in self:
            # Skip if no late check-in or within tolerance
            if not rec.tolerance_late_time or rec.is_within_tolerance:
                # Delete existing record if employee is now on time
                existing_record = self.env['late.check.in'].search([
                    ('attendance_id', '=', rec.id)
                ])
                if existing_record:
                    existing_record.unlink()
                continue

            # Skip if exceeds maximum limit
            if max_limit > 0 and rec.late_check_in > max_limit:
                continue

            # Check if record already exists
            existing_record = self.env['late.check.in'].search([
                ('attendance_id', '=', rec.id)
            ])

            record_data = {
                'employee_id': rec.employee_id.id,
                'late_minutes': rec.tolerance_late_time,
                'date': rec.check_in.date() if rec.check_in else fields.Date.today(),
                'attendance_id': rec.id,
            }

            if existing_record:
                # Update existing record
                existing_record.write(record_data)
            else:
                # Create new record
                self.env['late.check.in'].create(record_data)