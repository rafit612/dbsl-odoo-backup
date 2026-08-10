# controllers/monitor_controller.py
from odoo import http
from odoo.http import request
import json
from datetime import datetime, date, timedelta


class AirportMonitorController(http.Controller):

    @http.route('/monitor/live', type='http', auth='public', website=True, csrf=False)
    def live_monitor_display(self, **kwargs):
        """Public live monitor page for TV displays"""
        return request.render('hospital_management_system.live_monitor_template', {
            'hospital_name': 'Avante Aesthetic Center'
        })

    @http.route('/monitor/appointments', type='jsonrpc', auth='public', csrf=False)
    def get_live_appointments(self, display_date=None):
        """Get real-time appointments data"""
        try:
            if not display_date:
                display_date = date.today()
            else:
                display_date = datetime.strptime(display_date, '%Y-%m-%d').date()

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

                # Calculate estimated wait time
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

                # Status display mapping
                status_mapping = {
                    'draft': 'WAITING',
                    'confirmed': 'CONFIRMED',
                    'ongoing': 'IN PROGRESS'
                }

                appointment_data.append({
                    'id': apt.id,
                    'queue_number': queue_number,
                    'appointment_time': apt.appointment_date.strftime('%I:%M %p'),
                    'patient_name': apt.patient_id.name,
                    'doctor_name': apt.doctor_id.name,
                    'service_name': apt.service_name or 'General',
                    'status': apt.state,
                    'status_display': status_mapping.get(apt.state, apt.state.upper()),
                    'estimated_wait': estimated_wait,
                    'is_urgent': apt.state == 'ongoing'  # For special highlighting
                })

            return {
                'success': True,
                'appointments': appointment_data,
                'total_count': len(appointment_data),
                'last_updated': datetime.now().strftime('%I:%M:%S %p')
            }

        except Exception as e:
            return {
                'success': False,
                'error': str(e),
                'appointments': []
            }

    @http.route('/monitor/settings', type='jsonrpc', auth='public', csrf=False)
    def get_monitor_settings(self):
        """Get monitor display settings"""
        try:
            settings = request.env['appointment.monitor.settings'].sudo().search([], limit=1)
            if not settings:
                # Create default settings
                settings = request.env['appointment.monitor.settings'].sudo().create({
                    'name': 'Main Display',
                    'hospital_name': 'Avante Aesthetic Center',
                    'welcome_message': 'Welcome! Please check your appointment status below.',
                })

            return {
                'success': True,
                'settings': {
                    'hospital_name': settings.hospital_name,
                    'welcome_message': settings.welcome_message,
                    'auto_refresh_seconds': settings.auto_refresh_seconds,
                    'show_queue_numbers': settings.show_queue_numbers,
                    'show_estimated_wait': settings.show_estimated_wait,
                    'max_appointments': settings.max_appointments,
                    'background_color': settings.background_color,
                    'header_color': settings.header_color,
                    'text_size': settings.text_size
                }
            }
        except Exception as e:
            return {
                'success': False,
                'error': str(e),
                'settings': {}
            }

    @http.route('/monitor/appointment/update', type='jsonrpc', auth='user', csrf=False)
    def update_appointment_status(self, appointment_id, new_state):
        """Update appointment status - called when staff changes status"""
        try:
            appointment = request.env['hospital.appointment'].browse(int(appointment_id))
            if appointment.exists():
                old_state = appointment.state
                appointment.state = new_state

                return {
                    'success': True,
                    'message': f'Appointment {appointment_id} updated from {old_state} to {new_state}',
                    'appointment_id': appointment_id,
                    'old_state': old_state,
                    'new_state': new_state
                }
            else:
                return {
                    'success': False,
                    'error': 'Appointment not found'
                }
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }

    @http.route('/monitor/stats', type='jsonrpc', auth='public', csrf=False)
    def get_monitor_stats(self):
        """Get quick stats for the monitor"""
        try:
            today = date.today()
            today_start = datetime.combine(today, datetime.min.time())
            today_end = datetime.combine(today, datetime.max.time())

            # Get counts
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
            return {
                'success': False,
                'error': str(e),
                'stats': {}
            }