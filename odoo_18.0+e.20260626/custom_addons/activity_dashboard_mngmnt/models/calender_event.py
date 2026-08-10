# -*- coding: utf-8 -*-
################################################################################
#
#    Modified by: Dot BD Solutions (<https://www.dotbdsolutions.com>)
#    Modifications by: Mehedy Hasan Ador (info@dotbdsolutions.com)
#
################################################################################

from odoo import models, fields, api


class CalendarEvent(models.Model):
    _inherit = 'calendar.event'

    # Appointment-specific fields for calendar events
    x_patient_name = fields.Char(
        string="Patient Name",
        help="Name of the patient for appointment"
    )

    x_patient_mobile = fields.Char(
        string="Patient Mobile",
        help="Mobile number of the patient"
    )

    x_doctor_name = fields.Char(
        string="Doctor Name",
        help="Name of the doctor for appointment"
    )

    x_service_package = fields.Char(
        string="Service Package",
        help="Service package for the appointment"
    )

    x_service_type = fields.Selection([
        ('skin', 'Skin'),
        ('ht', 'HT'),
    ], string="Service Type", help="Type of service")

    x_location = fields.Selection([
        ('dhaka', 'Dhaka'),
        ('chittagong', 'Chittagong'),
    ], string="Location", help="Location of the appointment")

    x_appointment_notes = fields.Text(
        string="Appointment Notes",
        help="Additional notes for the appointment"
    )

    x_appointment_duration = fields.Float(
        string="Appointment Duration",
        help="Duration of appointment in hours",
        default=1.0
    )

    # Helper field to identify appointment events
    x_is_appointment = fields.Boolean(
        string="Is Appointment",
        compute="_compute_is_appointment",
        store=True
    )

    @api.depends('name')
    def _compute_is_appointment(self):
        """Automatically mark events as appointments based on name"""
        for record in self:
            record.x_is_appointment = record.name and 'appointment' in record.name.lower()

    def create_appointment_from_activity(self, activity):
        """Create calendar event from mail activity"""
        if not activity.is_appointment:
            return

        event_vals = {
            'name': f"Appointment: {activity.patient_name}",
            'start': activity.date_deadline,
            'stop': activity.date_deadline,
            'user_id': activity.user_id.id,
            'partner_ids': [(4, activity.res_id)] if activity.res_model == 'res.partner' else [],
            'x_patient_name': activity.patient_name,
            'x_patient_mobile': activity.patient_mobile,
            'x_doctor_name': activity.doctor_name,
            'x_service_package': activity.service_package,
            'x_service_type': activity.service_type,
            'x_location': activity.location,
            'x_appointment_notes': activity.appointment_notes,
            'x_appointment_duration': activity.appointment_duration,
            'description': f"""
Appointment Details:
Patient: {activity.patient_name}
Mobile: {activity.patient_mobile}
Doctor: {activity.doctor_name}
Service: {activity.service_package}
Location: {activity.location}
Notes: {activity.appointment_notes}
            """.strip()
        }

        return self.create(event_vals)