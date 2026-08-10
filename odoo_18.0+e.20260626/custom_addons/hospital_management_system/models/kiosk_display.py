# models/kiosk_display.py
from odoo import models, fields, api
from datetime import datetime, date


class KioskDisplay(models.TransientModel):
    _name = 'kiosk.display'
    _description = 'Kiosk Display for Patient Appointments'

    search_mobile = fields.Char(string="Mobile Number", size=11, help="Enter your mobile number to find appointments")
    patient_name = fields.Char(string="Patient Name", readonly=True)
    appointment_ids = fields.Many2many('hospital.appointment', string="Your Appointments",
                                       compute='_compute_appointments')

    @api.depends('search_mobile')
    def _compute_appointments(self):
        for record in self:
            if record.search_mobile:
                # Find patient by mobile number
                patient = self.env['hospital.patient'].search([
                    ('contact_number', '=', record.search_mobile)
                ], limit=1)

                if patient:
                    record.patient_name = patient.name
                    # Get today's appointments and future appointments
                    today_start = datetime.combine(date.today(), datetime.min.time())
                    appointments = self.env['hospital.appointment'].search([
                        ('patient_id', '=', patient.id),
                        ('appointment_date', '>=', today_start),
                        ('state', 'in', ['draft', 'confirmed', 'ongoing'])
                    ], order='appointment_date asc')
                    record.appointment_ids = appointments
                else:
                    record.patient_name = ""
                    record.appointment_ids = [(5, 0, 0)]  # Clear the many2many field
            else:
                record.patient_name = ""
                record.appointment_ids = [(5, 0, 0)]  # Clear the many2many field


class HospitalAppointment(models.Model):
    _inherit = 'hospital.appointment'

    serial_number = fields.Integer(string="Serial Number", compute='_compute_serial_number', store=False)
    queue_position = fields.Integer(string="Queue Position", compute='_compute_queue_position', store=False)
    estimated_time = fields.Char(string="Estimated Time", compute='_compute_estimated_time', store=False)

    @api.depends('appointment_date', 'doctor_id', 'state')
    def _compute_serial_number(self):
        for record in self:
            if record.appointment_date and record.doctor_id:
                # Get appointments for the same doctor on the same date
                appointment_date = record.appointment_date.date()
                same_day_appointments = self.env['hospital.appointment'].search([
                    ('doctor_id', '=', record.doctor_id.id),
                    ('appointment_date', '>=', datetime.combine(appointment_date, datetime.min.time())),
                    ('appointment_date', '<=', datetime.combine(appointment_date, datetime.max.time())),
                    ('state', 'in', ['draft', 'confirmed', 'ongoing', 'done'])
                ], order='appointment_date asc')

                # Find the position of current appointment
                for index, appointment in enumerate(same_day_appointments):
                    if appointment.id == record.id:
                        record.serial_number = index + 1
                        break
                else:
                    record.serial_number = 0
            else:
                record.serial_number = 0

    @api.depends('appointment_date', 'doctor_id', 'state')
    def _compute_queue_position(self):
        for record in self:
            if record.appointment_date and record.doctor_id and record.state in ['draft', 'confirmed']:
                # Get pending appointments for the same doctor on the same date before this one
                appointment_date = record.appointment_date.date()
                pending_before = self.env['hospital.appointment'].search_count([
                    ('doctor_id', '=', record.doctor_id.id),
                    ('appointment_date', '>=', datetime.combine(appointment_date, datetime.min.time())),
                    ('appointment_date', '<', record.appointment_date),
                    ('state', 'in', ['confirmed', 'ongoing'])
                ])
                record.queue_position = pending_before + 1
            else:
                record.queue_position = 0

    @api.depends('queue_position')
    def _compute_estimated_time(self):
        for record in self:
            if record.queue_position > 0:
                # Estimate 15 minutes per patient
                estimated_minutes = (record.queue_position - 1) * 15
                if estimated_minutes == 0:
                    record.estimated_time = "Next in line"
                elif estimated_minutes < 60:
                    record.estimated_time = f"~{estimated_minutes} minutes"
                else:
                    hours = estimated_minutes // 60
                    minutes = estimated_minutes % 60
                    if minutes == 0:
                        record.estimated_time = f"~{hours} hour(s)"
                    else:
                        record.estimated_time = f"~{hours}h {minutes}m"
            else:
                record.estimated_time = ""


class KioskSettings(models.Model):
    _name = 'kiosk.settings'
    _description = 'Kiosk Display Settings'

    name = fields.Char(string="Hospital Name", default="Avante Aesthetic Center")
    welcome_message = fields.Text(string="Welcome Message",
                                  default="Welcome! Please enter your mobile number to check your appointment status.")
    refresh_interval = fields.Integer(string="Auto Refresh (seconds)", default=30)
    show_queue_position = fields.Boolean(string="Show Queue Position", default=True)
    show_estimated_time = fields.Boolean(string="Show Estimated Time", default=True)
    emergency_message = fields.Text(string="Emergency Message")

    @api.model
    def get_settings(self):
        settings = self.search([], limit=1)
        if not settings:
            settings = self.create({})
        return settings