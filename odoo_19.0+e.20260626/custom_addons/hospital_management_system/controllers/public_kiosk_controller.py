# controllers/public_kiosk_controller.py - IMPROVED VERSION
from odoo import http
from odoo.http import request
import json
from datetime import datetime, date


class PublicKioskController(http.Controller):

    @http.route('/kiosk', type='http', auth='public', website=True, csrf=False)
    def public_kiosk_display(self, **kwargs):
        """Public kiosk page that doesn't require login - Main URL"""
        # Create response with proper template
        response = request.render('hospital_management_system.kiosk_public_template', {
            'hospital_name': 'Avante Aesthetic Center',
            'page_name': 'kiosk',
            'body_classname': 'kiosk-page',  # This adds the CSS scope class
        })

        # Set headers for proper public access
        response.headers['X-Frame-Options'] = 'ALLOWALL'
        response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'

        return response

    @http.route(['/patient-kiosk', '/appointment-kiosk'], type='http', auth='public', website=True, csrf=False)
    def alternative_kiosk_urls(self, **kwargs):
        """Alternative URLs for patient kiosk"""
        return self.public_kiosk_display(**kwargs)

    @http.route('/monitor/live', type='http', auth='public', website=True, csrf=False)
    def live_monitor_display(self, **kwargs):
        """Public live monitor page for TV displays"""
        response = request.render('hospital_management_system.live_monitor_template', {
            'hospital_name': 'Avante Aesthetic Center',
            'page_name': 'monitor',
            'body_classname': 'monitor-page',  # This adds the CSS scope class
        })

        # Set headers for proper public access
        response.headers['X-Frame-Options'] = 'ALLOWALL'
        response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'

        return response

    @http.route('/kiosk/search', type='jsonrpc', auth='public', csrf=False, methods=['POST'])
    def kiosk_search_appointments(self, mobile_number):
        """Search appointments by mobile number - No login required"""
        try:
            # Validate input
            if not mobile_number:
                return {
                    'success': False,
                    'error': 'Please enter a mobile number'
                }

            mobile_number = str(mobile_number).strip()

            if len(mobile_number) != 11 or not mobile_number.isdigit():
                return {
                    'success': False,
                    'error': 'Please enter a valid 11-digit mobile number'
                }

            # Find patient by mobile number using sudo() for public access
            patient = request.env['hospital.patient'].sudo().search([
                ('contact_number', '=', mobile_number)
            ], limit=1)

            if not patient:
                return {
                    'success': False,
                    'error': 'No patient found with this mobile number. Please check your number or contact reception.'
                }

            # Get today's appointments
            today = date.today()
            today_start = datetime.combine(today, datetime.min.time())
            today_end = datetime.combine(today, datetime.max.time())

            appointments = request.env['hospital.appointment'].sudo().search([
                ('patient_id', '=', patient.id),
                ('appointment_date', '>=', today_start),
                ('appointment_date', '<=', today_end),
                ('state', 'in', ['draft', 'confirmed', 'ongoing', 'done'])
            ], order='appointment_date asc')

            appointment_data = []
            for apt in appointments:
                # Calculate serial number for the doctor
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

                    # Estimate wait time (15 minutes per patient)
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

                # Map state to display text
                state_display_map = {
                    'draft': 'Scheduled',
                    'confirmed': 'Confirmed',
                    'ongoing': 'In Progress',
                    'done': 'Completed',
                    'cancelled': 'Cancelled'
                }

                appointment_data.append({
                    'id': apt.id,
                    'serial_number': serial_number,
                    'appointment_time': apt.appointment_date.strftime('%I:%M %p'),
                    'doctor_name': apt.doctor_id.name or 'N/A',
                    'service_name': apt.service_name or 'General Consultation',
                    'state': apt.state,
                    'state_display': state_display_map.get(apt.state, apt.state.title()),
                    'queue_position': queue_position,
                    'estimated_time': estimated_time
                })

            return {
                'success': True,
                'patient_name': patient.name,
                'appointments': appointment_data,
                'total_appointments': len(appointment_data)
            }

        except Exception as e:
            # Log the error for debugging
            import logging
            _logger = logging.getLogger(__name__)
            _logger.error(f"Kiosk search error: {str(e)}")

            return {
                'success': False,
                'error': 'An error occurred while searching. Please try again or contact reception.'
            }

    @http.route('/monitor/appointments', type='jsonrpc', auth='public', csrf=False, methods=['POST'])
    def get_live_appointments(self, display_date=None):
        """Get real-time appointments data for monitor display"""
        try:
            if not display_date:
                display_date = date.today()
            else:
                try:
                    display_date = datetime.strptime(display_date, '%Y-%m-%d').date()
                except ValueError:
                    display_date = date.today()

            # Get start and end of the display date
            date_start = datetime.combine(display_date, datetime.min.time())
            date_end = datetime.combine(display_date, datetime.max.time())

            # Only get ACTIVE appointments (auto-filters out done/cancelled)
            appointments = request.env['hospital.appointment'].sudo().search([
                ('appointment_date', '>=', date_start),
                ('appointment_date', '<=', date_end),
                ('state', 'in', ['draft', 'confirmed', 'ongoing'])  # Real-time filtering
            ], order='appointment_date asc')

            appointment_data = []
            for apt in appointments:
                # Calculate queue position for each doctor
                doctor_appointments = request.env['hospital.appointment'].sudo().search([
                    ('doctor_id', '=', apt.doctor_id.id),
                    ('appointment_date', '>=', date_start),
                    ('appointment_date', '<=', date_end),
                    ('state', 'in', ['draft', 'confirmed', 'ongoing'])
                ], order='appointment_date asc')

                queue_number = 0
                for index, doc_apt in enumerate(doctor_appointments):
                    if doc_apt.id == apt.id:
                        queue_number = index + 1
                        break

                # Calculate estimated wait time (20 minutes per patient for monitor)
                estimated_wait = ""
                if apt.state == 'ongoing':
                    estimated_wait = "NOW"
                elif queue_number > 0:
                    wait_minutes = (queue_number - 1) * 20
                    if wait_minutes == 0:
                        estimated_wait = "NEXT"
                    elif wait_minutes < 60:
                        estimated_wait = f"~{wait_minutes}min"
                    else:
                        hours = wait_minutes // 60
                        minutes = wait_minutes % 60
                        if minutes == 0:
                            estimated_wait = f"~{hours}h"
                        else:
                            estimated_wait = f"~{hours}h{minutes}m"

                # Status mapping for monitor display
                status_mapping = {
                    'draft': 'waiting',
                    'confirmed': 'confirmed',
                    'ongoing': 'ongoing'
                }

                status_display_mapping = {
                    'draft': 'WAITING',
                    'confirmed': 'CONFIRMED',
                    'ongoing': 'IN PROGRESS'
                }

                appointment_data.append({
                    'id': apt.id,
                    'queue_number': queue_number,
                    'appointment_time': apt.appointment_date.strftime('%I:%M %p'),
                    'patient_name': apt.patient_id.name or 'N/A',
                    'doctor_name': apt.doctor_id.name or 'N/A',
                    'service_name': apt.service_name or 'General',
                    'status': status_mapping.get(apt.state, 'waiting'),
                    'status_display': status_display_mapping.get(apt.state, 'WAITING'),
                    'estimated_wait': estimated_wait,
                    'is_urgent': apt.state == 'ongoing'
                })

            return {
                'success': True,
                'appointments': appointment_data,
                'total_count': len(appointment_data),
                'display_date': display_date.strftime('%Y-%m-%d'),
                'last_updated': datetime.now().strftime('%I:%M:%S %p')
            }

        except Exception as e:
            import logging
            _logger = logging.getLogger(__name__)
            _logger.error(f"Monitor appointments error: {str(e)}")

            return {
                'success': False,
                'error': 'Failed to load appointments data',
                'appointments': []
            }

    @http.route('/monitor/stats', type='jsonrpc', auth='public', csrf=False, methods=['POST'])
    def get_monitor_stats(self):
        """Get quick stats for the monitor"""
        try:
            today = date.today()
            today_start = datetime.combine(today, datetime.min.time())
            today_end = datetime.combine(today, datetime.max.time())

            # Get appointment counts
            total_today = request.env['hospital.appointment'].sudo().search_count([
                ('appointment_date', '>=', today_start),
                ('appointment_date', '<=', today_end)
            ])

            active_now = request.env['hospital.appointment'].sudo().search_count([
                ('appointment_date', '>=', today_start),
                ('appointment_date', '<=', today_end),
                ('state', 'in', ['draft', 'confirmed', 'ongoing'])
            ])

            ongoing_now = request.env['hospital.appointment'].sudo().search_count([
                ('appointment_date', '>=', today_start),
                ('appointment_date', '<=', today_end),
                ('state', '=', 'ongoing')
            ])

            completed_today = request.env['hospital.appointment'].sudo().search_count([
                ('appointment_date', '>=', today_start),
                ('appointment_date', '<=', today_end),
                ('state', '=', 'done')
            ])

            return {
                'success': True,
                'stats': {
                    'total_today': total_today,
                    'active_now': active_now,
                    'ongoing_now': ongoing_now,
                    'completed_today': completed_today,
                    'date': today.strftime('%Y-%m-%d')
                }
            }
        except Exception as e:
            import logging
            _logger = logging.getLogger(__name__)
            _logger.error(f"Monitor stats error: {str(e)}")

            return {
                'success': False,
                'error': 'Failed to load statistics',
                'stats': {}
            }

    @http.route('/kiosk/status/<int:appointment_id>', type='jsonrpc', auth='public', csrf=False, methods=['POST'])
    def get_appointment_status(self, appointment_id):
        """Get real-time status of a specific appointment"""
        try:
            appointment = request.env['hospital.appointment'].sudo().browse(appointment_id)
            if not appointment.exists():
                return {
                    'success': False,
                    'error': 'Appointment not found'
                }

            state_display_map = {
                'draft': 'Scheduled',
                'confirmed': 'Confirmed',
                'ongoing': 'In Progress',
                'done': 'Completed',
                'cancelled': 'Cancelled'
            }

            return {
                'success': True,
                'appointment_id': appointment_id,
                'state': appointment.state,
                'state_display': state_display_map.get(appointment.state, appointment.state.title()),
                'patient_name': appointment.patient_id.name,
                'doctor_name': appointment.doctor_id.name,
                'appointment_time': appointment.appointment_date.strftime(
                    '%I:%M %p') if appointment.appointment_date else 'N/A'
            }
        except Exception as e:
            import logging
            _logger = logging.getLogger(__name__)
            _logger.error(f"Appointment status error: {str(e)}")

            return {
                'success': False,
                'error': 'Failed to get appointment status'
            }