# controllers/kiosk_controller.py
from odoo import http
from odoo.http import request
import json
from datetime import datetime, date


class KioskController(http.Controller):

    @http.route('/kiosk', type='http', auth='public', website=True, csrf=False)
    def kiosk_display(self, **kwargs):
        """Public kiosk page that doesn't require login"""
        return request.render('hospital_management_system.kiosk_public_template', {
            'hospital_name': 'Avante Aesthetic Center'
        })

    @http.route('/kiosk/search', type='jsonrpc', auth='public', csrf=False)
    def kiosk_search_appointments(self, mobile_number):
        """Search appointments by mobile number"""
        if not mobile_number or len(mobile_number) != 11:
            return {'error': 'Please enter a valid 11-digit mobile number'}

        try:
            # Find patient by mobile number
            patient = request.env['hospital.patient'].sudo().search([
                ('contact_number', '=', mobile_number)
            ], limit=1)

            if not patient:
                return {'error': 'No patient found with this mobile number'}

            # Get today's appointments
            today_start = datetime.combine(date.today(), datetime.min.time())
            today_end = datetime.combine(date.today(), datetime.max.time())

            appointments = request.env['hospital.appointment'].sudo().search([
                ('patient_id', '=', patient.id),
                ('appointment_date', '>=', today_start),
                ('appointment_date', '<=', today_end),
                ('state', 'in', ['draft', 'confirmed', 'ongoing', 'done'])
            ], order='appointment_date asc')

            appointment_data = []
            for apt in appointments:
                # Calculate serial number
                same_day_appointments = request.env['hospital.appointment'].sudo().search([
                    ('doctor_id', '=', apt.doctor_id.id),
                    ('appointment_date', '>=', today_start),
                    ('appointment_date', '<=', today_end),
                    ('state', 'in', ['draft', 'confirmed', 'ongoing', 'done'])
                ], order='appointment_date asc')

                serial_number = 0
                for index, same_apt in enumerate(same_day_appointments):
                    if same_apt.id == apt.id:
                        serial_number = index + 1
                        break

                # Calculate queue position for pending appointments
                queue_position = 0
                estimated_time = ""
                if apt.state in ['draft', 'confirmed']:
                    pending_before = request.env['hospital.appointment'].sudo().search_count([
                        ('doctor_id', '=', apt.doctor_id.id),
                        ('appointment_date', '>=', today_start),
                        ('appointment_date', '<', apt.appointment_date),
                        ('state', 'in', ['confirmed', 'ongoing'])
                    ])
                    queue_position = pending_before + 1

                    # Estimate wait time
                    estimated_minutes = (queue_position - 1) * 15
                    if estimated_minutes == 0:
                        estimated_time = "Next in line"
                    elif estimated_minutes < 60:
                        estimated_time = f"~{estimated_minutes} minutes"
                    else:
                        hours = estimated_minutes // 60
                        minutes = estimated_minutes % 60
                        if minutes == 0:
                            estimated_time = f"~{hours} hour(s)"
                        else:
                            estimated_time = f"~{hours}h {minutes}m"

                appointment_data.append({
                    'id': apt.id,
                    'serial_number': serial_number,
                    'appointment_time': apt.appointment_date.strftime('%I:%M %p'),
                    'doctor_name': apt.doctor_id.name,
                    'service_name': apt.service_name or 'General',
                    'state': apt.state,
                    'state_display': dict(apt._fields['state'].selection)[apt.state],
                    'queue_position': queue_position,
                    'estimated_time': estimated_time
                })

            return {
                'success': True,
                'patient_name': patient.name,
                'appointments': appointment_data
            }

        except Exception as e:
            return {'error': f'An error occurred: {str(e)}'}

    @http.route('/kiosk/status/<int:appointment_id>', type='jsonrpc', auth='public', csrf=False)
    def get_appointment_status(self, appointment_id):
        """Get real-time status of a specific appointment"""
        try:
            appointment = request.env['hospital.appointment'].sudo().browse(appointment_id)
            if not appointment.exists():
                return {'error': 'Appointment not found'}

            return {
                'success': True,
                'state': appointment.state,
                'state_display': dict(appointment._fields['state'].selection)[appointment.state]
            }
        except Exception as e:
            return {'error': str(e)}

    @http.route('/kiosk/refresh', type='jsonrpc', auth='public', csrf=False)
    def refresh_kiosk_data(self):
        """Refresh kiosk display data"""
        try:
            settings = request.env['kiosk.settings'].sudo().search([], limit=1)
            if not settings:
                settings = request.env['kiosk.settings'].sudo().create({})

            return {
                'success': True,
                'hospital_name': settings.name,
                'welcome_message': settings.welcome_message,
                'refresh_interval': settings.refresh_interval,
                'emergency_message': settings.emergency_message
            }
        except Exception as e:
            return {'error': str(e)}