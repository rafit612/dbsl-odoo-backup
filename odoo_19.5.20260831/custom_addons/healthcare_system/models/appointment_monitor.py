# models/appointment_monitor.py
from odoo import models, fields, api
from datetime import datetime, date, timedelta


class AppointmentMonitor(models.TransientModel):
    _name = 'appointment.monitor'
    _description = 'Airport-Style Real-Time Appointment Display'

    display_date = fields.Date(string="Display Date", default=fields.Date.today)
    current_time = fields.Datetime(string="Current Time", compute="_compute_current_time")
    appointment_ids = fields.Many2many(
        'hospital.appointment',
        string="Live Appointments",
        compute='_compute_live_appointments'
    )

    # Monitor Settings
    hospital_name = fields.Char(string="Hospital Name", default="Avante Aesthetic Center")
    welcome_message = fields.Text(string="Welcome Message",
                                  default="Welcome! Please check your appointment status below.")
    show_queue_numbers = fields.Boolean(string="Show Queue Numbers", default=True)
    auto_refresh_seconds = fields.Integer(string="Auto Refresh (seconds)", default=15)

    @api.depends()
    def _compute_current_time(self):
        for record in self:
            record.current_time = fields.Datetime.now()

    @api.depends('display_date')
    def _compute_live_appointments(self):
        """Get only ACTIVE appointments (draft, confirmed, ongoing) - Real-time filtering"""
        for record in self:
            display_date = record.display_date or date.today()

            # Get appointments for the selected date
            date_start = datetime.combine(display_date, datetime.min.time())
            date_end = datetime.combine(display_date, datetime.max.time())

            # Only show ACTIVE appointments (done and cancelled are automatically hidden)
            domain = [
                ('appointment_date', '>=', date_start),
                ('appointment_date', '<=', date_end),
                ('state', 'in', ['draft', 'confirmed', 'ongoing'])  # Only active appointments
            ]

            appointments = self.env['hospital.appointment'].search(
                domain,
                order='appointment_date asc'
            )

            record.appointment_ids = appointments

    def action_refresh_display(self):
        """Manual refresh action for the display"""
        # Force recompute of appointments
        self._compute_live_appointments()
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }


# Extend Hospital Appointment to add queue position
class HospitalAppointment(models.Model):
    _inherit = 'hospital.appointment'

    queue_number = fields.Integer(string="Queue #", compute='_compute_queue_number', store=False)
    display_time = fields.Char(string="Time", compute='_compute_display_time', store=False)
    status_display = fields.Char(string="Display Status", compute='_compute_status_display', store=False)
    estimated_wait = fields.Char(string="Est. Wait", compute='_compute_estimated_wait', store=False)

    @api.depends('appointment_date', 'doctor_id', 'state')
    def _compute_queue_number(self):
        """Calculate queue position for active appointments only"""
        for record in self:
            if record.appointment_date and record.doctor_id and record.state in ['draft', 'confirmed', 'ongoing']:
                # Get today's active appointments for the same doctor
                today = record.appointment_date.date()
                today_start = datetime.combine(today, datetime.min.time())
                today_end = datetime.combine(today, datetime.max.time())

                active_appointments = self.env['hospital.appointment'].search([
                    ('doctor_id', '=', record.doctor_id.id),
                    ('appointment_date', '>=', today_start),
                    ('appointment_date', '<=', today_end),
                    ('state', 'in', ['draft', 'confirmed', 'ongoing'])  # Only active
                ], order='appointment_date asc')

                # Find position in queue
                for index, appointment in enumerate(active_appointments):
                    if appointment.id == record.id:
                        record.queue_number = index + 1
                        break
                else:
                    record.queue_number = 0
            else:
                record.queue_number = 0

    @api.depends('appointment_date')
    def _compute_display_time(self):
        for record in self:
            if record.appointment_date:
                record.display_time = record.appointment_date.strftime('%I:%M %p')
            else:
                record.display_time = ""

    @api.depends('state')
    def _compute_status_display(self):
        status_mapping = {
            'draft': 'WAITING',
            'confirmed': 'CONFIRMED',
            'ongoing': 'IN PROGRESS'
        }
        for record in self:
            record.status_display = status_mapping.get(record.state, record.state.upper())

    @api.depends('queue_number', 'state')
    def _compute_estimated_wait(self):
        for record in self:
            if record.state == 'ongoing':
                record.estimated_wait = "NOW"
            elif record.queue_number > 0:
                # Estimate 20 minutes per patient ahead
                wait_minutes = (record.queue_number - 1) * 20
                if wait_minutes == 0:
                    record.estimated_wait = "NEXT"
                elif wait_minutes < 60:
                    record.estimated_wait = f"~{wait_minutes}min"
                else:
                    hours = wait_minutes // 60
                    minutes = wait_minutes % 60
                    if minutes == 0:
                        record.estimated_wait = f"~{hours}h"
                    else:
                        record.estimated_wait = f"~{hours}h{minutes}m"
            else:
                record.estimated_wait = ""


class AppointmentMonitorSettings(models.Model):
    _name = 'appointment.monitor.settings'
    _description = 'Monitor Display Settings'

    name = fields.Char(string="Monitor Name", required=True, default="Main Display")
    hospital_name = fields.Char(string="Hospital Name", default="Avante Aesthetic Center")
    welcome_message = fields.Text(string="Welcome Message")
    auto_refresh_seconds = fields.Integer(string="Auto Refresh (seconds)", default=15)
    show_queue_numbers = fields.Boolean(string="Show Queue Numbers", default=True)
    show_estimated_wait = fields.Boolean(string="Show Estimated Wait Time", default=True)
    max_appointments = fields.Integer(string="Max Appointments to Display", default=50)

    # Display appearance
    background_color = fields.Char(string="Background Color", default="#f8f9fa")
    header_color = fields.Char(string="Header Color", default="#007bff")
    text_size = fields.Selection([
        ('small', 'Small'),
        ('medium', 'Medium'),
        ('large', 'Large'),
        ('extra_large', 'Extra Large')
    ], string="Text Size", default='medium')

    @api.model
    def get_default_settings(self):
        """Get or create default settings"""
        settings = self.search([], limit=1)
        if not settings:
            settings = self.create({
                'name': 'Main Display',
                'hospital_name': 'Avante Aesthetic Center',
                'welcome_message': 'Welcome! Please check your appointment status below.',
            })
        return settings