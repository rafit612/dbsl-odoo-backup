# models/reception_dashboard.py - FIXED VERSION WITH AUTO-REFRESH
from odoo import models, fields, api
from datetime import datetime, date


class ReceptionDashboard(models.TransientModel):
    _name = 'reception.dashboard'
    _description = 'Reception Dashboard'

    # Statistics fields - REMOVED compute dependency to force refresh
    total_patients = fields.Integer(string="Total Patients")
    total_appointments = fields.Integer(string="Total Appointments")
    today_appointments = fields.Integer(string="Today's Appointments")
    upcoming_appointments = fields.Integer(string="Upcoming Appointments")
    missed_cancelled_appointments = fields.Integer(string="Missed/Cancelled")

    # Add a field to track last update
    last_updated = fields.Datetime(string="Last Updated", default=fields.Datetime.now)

    @api.model
    def default_get(self, fields_list):
        """Override default_get to compute fresh statistics every time dashboard is opened"""
        result = super().default_get(fields_list)

        # Force compute fresh statistics
        stats = self._compute_fresh_statistics()
        result.update(stats)
        result['last_updated'] = fields.Datetime.now()

        return result

    def _compute_fresh_statistics(self):
        """Compute fresh statistics from database"""
        # Total patients
        total_patients = self.env['hospital.patient'].search_count([])

        # Total appointments
        total_appointments = self.env['hospital.appointment'].search_count([])

        # Today's appointments
        today_start = datetime.combine(date.today(), datetime.min.time())
        today_end = datetime.combine(date.today(), datetime.max.time())
        today_appointments = self.env['hospital.appointment'].search_count([
            ('appointment_date', '>=', today_start),
            ('appointment_date', '<=', today_end)
        ])

        # Upcoming appointments (future)
        upcoming_appointments = self.env['hospital.appointment'].search_count([
            ('appointment_date', '>', today_end),
            ('state', 'not in', ['cancelled', 'done'])
        ])

        # Missed/Cancelled appointments
        missed_cancelled_appointments = self.env['hospital.appointment'].search_count([
            '|',
            ('state', '=', 'cancelled'),
            '&',
            ('appointment_date', '<', today_start),
            ('state', 'in', ['draft', 'confirmed'])
        ])

        return {
            'total_patients': total_patients,
            'total_appointments': total_appointments,
            'today_appointments': today_appointments,
            'upcoming_appointments': upcoming_appointments,
            'missed_cancelled_appointments': missed_cancelled_appointments,
        }

    def action_refresh_dashboard(self):
        """Manual refresh action for the dashboard"""
        # Get fresh statistics
        stats = self._compute_fresh_statistics()

        # Update current record
        self.write(stats)
        self.last_updated = fields.Datetime.now()

        # Return action to reload the form
        return {
            'type': 'ir.actions.act_window',
            'name': 'Reception Dashboard',
            'res_model': 'reception.dashboard',
            'view_mode': 'form',
            'target': 'current',
            'context': {'create': False, 'edit': False},
            'res_id': self.id,
        }

    # ENHANCED BUTTON METHODS - FORCE REFRESH ON RETURN
    def open_patient_registration(self):
        """Open Patient Registration with NEW button enabled"""
        return {
            'type': 'ir.actions.act_window',
            'name': 'Patient Registration',
            'res_model': 'hospital.patient',
            'view_mode': 'list,form',
            'target': 'current',
            'context': {'create': True}  # Explicitly enable create
        }

    def open_vital_signs(self):
        """Open Vital Signs with NEW button enabled"""
        return {
            'type': 'ir.actions.act_window',
            'name': 'Vital Signs',
            'res_model': 'hospital.vital.sign',
            'view_mode': 'list,form',
            'target': 'current',
            'context': {'create': True}  # Explicitly enable create
        }

    def open_skin_vitals(self):
        """Open Aesthetic History with NEW button enabled"""
        return {
            'type': 'ir.actions.act_window',
            'name': 'Aesthetic History',
            'res_model': 'hospital.skin.vital',
            'view_mode': 'list,form',
            'target': 'current',
            'context': {'create': True}  # Explicitly enable create
        }

    def open_hair_transplant_assessment(self):
        """Open HT Consultant with NEW button enabled"""
        return {
            'type': 'ir.actions.act_window',
            'name': 'HT Consultant',
            'res_model': 'hospital.hair.transplant.vital',
            'view_mode': 'list,form',
            'target': 'current',
            'context': {'create': True}  # Explicitly enable create
        }

    def open_appointments(self):
        """Open All Appointments with NEW button enabled"""
        return {
            'type': 'ir.actions.act_window',
            'name': 'All Appointments',
            'res_model': 'hospital.appointment',
            'view_mode': 'list,form',
            'target': 'current',
            'context': {'create': True}  # Explicitly enable create
        }

    def open_today_appointments(self):
        """Open Today's Appointments with NEW button enabled"""
        today_start = datetime.combine(date.today(), datetime.min.time())
        today_end = datetime.combine(date.today(), datetime.max.time())

        return {
            'type': 'ir.actions.act_window',
            'name': "Today's Appointments",
            'res_model': 'hospital.appointment',
            'view_mode': 'list,form',
            'target': 'current',
            'domain': [
                ('appointment_date', '>=', today_start),
                ('appointment_date', '<=', today_end)
            ],
            'context': {
                'create': True,  # Explicitly enable create
                'default_appointment_date': fields.Datetime.now()
            }
        }

    def open_future_appointments(self):
        """Open Future Appointments with NEW button enabled"""
        today_end = datetime.combine(date.today(), datetime.max.time())

        return {
            'type': 'ir.actions.act_window',
            'name': 'Future Appointments',
            'res_model': 'hospital.appointment',
            'view_mode': 'list,form',
            'target': 'current',
            'domain': [
                ('appointment_date', '>', today_end),
                ('state', 'not in', ['cancelled', 'done'])
            ],
            'context': {'create': True}  # Explicitly enable create
        }

    def open_missed_appointments(self):
        """Open Missed Appointments with NEW button enabled"""
        today_start = datetime.combine(date.today(), datetime.min.time())

        return {
            'type': 'ir.actions.act_window',
            'name': 'Missed Appointments',
            'res_model': 'hospital.appointment',
            'view_mode': 'list,form',
            'target': 'current',
            'domain': [
                '|',
                ('state', '=', 'cancelled'),
                '&',
                ('appointment_date', '<', today_start),
                ('state', 'in', ['draft', 'confirmed'])
            ],
            'context': {'create': True}  # Explicitly enable create
        }