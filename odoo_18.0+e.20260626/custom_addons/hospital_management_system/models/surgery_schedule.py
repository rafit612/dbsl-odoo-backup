from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
from datetime import datetime, timedelta


class SurgerySchedule(models.Model):
    _name = 'hospital.surgery.schedule'
    _description = 'Surgery Schedule'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'surgery_datetime desc'
    _rec_name = 'display_name'

    # Basic Information
    patient_id = fields.Many2one('hospital.patient', string='Patient', required=True, tracking=True)
    patient_name = fields.Char(string='Patient Name', related='patient_id.name', store=True)
    patient_contact = fields.Char(string='Patient Contact', related='patient_id.contact_number', store=True)
    patient_age = fields.Char(string='Patient Age', related='patient_id.age', store=True)

    # Surgery Details
    surgery_datetime = fields.Datetime(string='Surgery Date & Time', required=True, tracking=True,
                                       help="Date and time when surgery will be performed")
    doctor_id = fields.Many2one(
        'res.partner',
        string="Surgeon",
        required=True,
        tracking=True,
        domain="['&', ('is_company', '=', False), '|', ('category_id.name', 'ilike', 'doctor'), ('category_id.name', 'ilike', 'consultant')]",
        help="Select the surgeon who will perform the surgery"
    )
    ot_room = fields.Char(string='OT Room Number', required=True, tracking=True,
                          help="Operation Theatre room number")

    # Surgery Information
    surgery_type = fields.Selection([
        ('hair_transplant', 'Hair Transplant'),
        ('aesthetic', 'Aesthetic Surgery'),
        ('dermatology', 'Dermatology Surgery'),
        ('cosmetic', 'Cosmetic Surgery'),
        ('others', 'Others')
    ], string='Surgery Type', required=True, tracking=True)

    surgery_description = fields.Text(string='Surgery Description', tracking=True,
                                      help="Detailed description of the surgery to be performed")

    estimated_duration = fields.Float(string='Estimated Duration (Hours)', default=2.0, tracking=True,
                                      help="Expected duration of surgery in hours")

    # Status and Management
    state = fields.Selection([
        ('scheduled', 'Scheduled'),
        ('confirmed', 'Confirmed'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
        ('postponed', 'Postponed')
    ], string='Status', default='scheduled', tracking=True)

    notes = fields.Text(string='Additional Notes', tracking=True)

    # Computed Fields
    display_name = fields.Char(string='Display Name', compute='_compute_display_name', store=True)
    surgery_end_time = fields.Datetime(string='Expected End Time', compute='_compute_end_time', store=True)

    # Smart Button Fields
    appointment_count = fields.Integer(compute='_compute_patient_counts')
    medical_history_count = fields.Integer(compute='_compute_patient_counts')

    @api.depends('patient_id', 'surgery_datetime', 'surgery_type')
    def _compute_display_name(self):
        """Compute display name for surgery records"""
        for record in self:
            if record.patient_id and record.surgery_datetime:
                surgery_date = record.surgery_datetime.strftime('%d/%m/%Y %I:%M %p')
                surgery_type = dict(record._fields['surgery_type'].selection).get(record.surgery_type, '')
                record.display_name = f"{record.patient_id.name} - {surgery_type} ({surgery_date})"
            else:
                record.display_name = "New Surgery Schedule"

    @api.depends('surgery_datetime', 'estimated_duration')
    def _compute_end_time(self):
        """Compute expected end time based on start time and duration"""
        for record in self:
            if record.surgery_datetime and record.estimated_duration:
                end_time = record.surgery_datetime + timedelta(hours=record.estimated_duration)
                record.surgery_end_time = end_time
            else:
                record.surgery_end_time = False

    def _compute_patient_counts(self):
        """Compute counts for smart buttons"""
        for record in self:
            if record.patient_id:
                record.appointment_count = self.env['hospital.appointment'].search_count([
                    ('patient_id', '=', record.patient_id.id)
                ])
                record.medical_history_count = self.env['hospital.medical.history'].search_count([
                    ('patient_id', '=', record.patient_id.id)
                ])
            else:
                record.appointment_count = 0
                record.medical_history_count = 0

    @api.constrains('surgery_datetime', 'doctor_id', 'ot_room', 'estimated_duration')
    def _check_no_conflicts(self):
        """Prevent scheduling conflicts - same doctor/OT room at same time"""
        for record in self:
            if record.surgery_datetime and record.estimated_duration and record.doctor_id:
                # Calculate surgery time range
                start_time = record.surgery_datetime
                end_time = start_time + timedelta(hours=record.estimated_duration)

                # Check for doctor conflicts
                doctor_conflicts = self.env['hospital.surgery.schedule'].search([
                    ('id', '!=', record.id),
                    ('doctor_id', '=', record.doctor_id.id),
                    ('state', 'not in', ['cancelled', 'completed']),
                    ('surgery_datetime', '<', end_time),
                    ('surgery_end_time', '>', start_time)
                ])

                if doctor_conflicts:
                    conflict_surgeries = ', '.join([
                        f"{s.patient_name} at {s.surgery_datetime.strftime('%d/%m/%Y %I:%M %p')}"
                        for s in doctor_conflicts
                    ])
                    raise ValidationError(
                        f"Surgeon {record.doctor_id.name} is already scheduled for surgery during this time.\n"
                        f"Conflicting surgeries: {conflict_surgeries}\n\n"
                        f"Please choose a different time slot."
                    )

                # Check for OT room conflicts
                ot_conflicts = self.env['hospital.surgery.schedule'].search([
                    ('id', '!=', record.id),
                    ('ot_room', '=', record.ot_room),
                    ('state', 'not in', ['cancelled', 'completed']),
                    ('surgery_datetime', '<', end_time),
                    ('surgery_end_time', '>', start_time)
                ])

                if ot_conflicts:
                    conflict_surgeries = ', '.join([
                        f"{s.patient_name} at {s.surgery_datetime.strftime('%d/%m/%Y %I:%M %p')}"
                        for s in ot_conflicts
                    ])
                    raise ValidationError(
                        f"OT Room {record.ot_room} is already booked during this time.\n"
                        f"Conflicting surgeries: {conflict_surgeries}\n\n"
                        f"Please choose a different room or time slot."
                    )

    @api.constrains('surgery_datetime')
    def _check_future_date(self):
        """Ensure surgery is scheduled for future date"""
        for record in self:
            if record.surgery_datetime:
                now = datetime.now()
                if record.surgery_datetime <= now:
                    raise ValidationError(
                        "Surgery must be scheduled for a future date and time.\n"
                        f"Current time: {now.strftime('%d/%m/%Y %I:%M %p')}"
                    )

    @api.constrains('estimated_duration')
    def _check_duration(self):
        """Validate surgery duration"""
        for record in self:
            if record.estimated_duration:
                if record.estimated_duration <= 0:
                    raise ValidationError("Surgery duration must be greater than 0 hours.")
                if record.estimated_duration > 24:
                    raise ValidationError("Surgery duration cannot exceed 24 hours.")

    # Action Methods
    def action_confirm(self):
        """Confirm surgery schedule"""
        for record in self:
            record.state = 'confirmed'
            record.message_post(
                body=f"🏥 Surgery confirmed for {record.surgery_datetime.strftime('%d/%m/%Y at %I:%M %p')}",
                message_type='notification'
            )

    def action_start(self):
        """Start surgery"""
        for record in self:
            record.state = 'in_progress'
            record.message_post(
                body=f"⚕️ Surgery started at {datetime.now().strftime('%d/%m/%Y %I:%M %p')}",
                message_type='notification'
            )

    def action_complete(self):
        """Complete surgery"""
        for record in self:
            record.state = 'completed'
            record.message_post(
                body=f"✅ Surgery completed at {datetime.now().strftime('%d/%m/%Y %I:%M %p')}",
                message_type='notification'
            )

    def action_cancel(self):
        """Cancel surgery"""
        for record in self:
            record.state = 'cancelled'
            record.message_post(
                body=f"❌ Surgery cancelled at {datetime.now().strftime('%d/%m/%Y %I:%M %p')}",
                message_type='notification'
            )

    def action_postpone(self):
        """Postpone surgery"""
        for record in self:
            record.state = 'postponed'
            record.message_post(
                body=f"⏰ Surgery postponed at {datetime.now().strftime('%d/%m/%Y %I:%M %p')}",
                message_type='notification'
            )

    def action_reschedule(self):
        """Reschedule surgery"""
        for record in self:
            record.state = 'scheduled'

    # Smart Button Actions
    def action_view_patient_appointments(self):
        """View patient appointments"""
        return {
            'name': f'{self.patient_name} - Appointments',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.appointment',
            'view_mode': 'list,form',
            'domain': [('patient_id', '=', self.patient_id.id)],
            'context': {'default_patient_id': self.patient_id.id},
            'target': 'current',
        }

    def action_view_patient_medical_history(self):
        """View patient medical history"""
        return {
            'name': f'{self.patient_name} - Medical History',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.medical.history',
            'view_mode': 'list,form',
            'domain': [('patient_id', '=', self.patient_id.id)],
            'context': {'default_patient_id': self.patient_id.id},
            'target': 'current',
        }

    def action_view_patient_details(self):
        """View patient details"""
        return {
            'name': f'Patient: {self.patient_name}',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.patient',
            'res_id': self.patient_id.id,
            'view_mode': 'form',
            'target': 'current',
        }