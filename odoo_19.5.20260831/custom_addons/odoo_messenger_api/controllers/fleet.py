# -*- coding: utf-8 -*-
"""
Fleet API Controller — OdooHub Mobile App
Covers: vehicles, contracts, services, odometer, driver history,
        trips, GPS segments, speed violation logs, inspection,
        expenses, calendar, SOS, PDF report, real-estate features.
"""
import json
import math
import base64
import logging
from datetime import date
from odoo import http, fields
from odoo.http import request

_logger = logging.getLogger(__name__)

_PRE_TRIP_DEFAULTS = [
    'Fuel level OK', 'Tyre pressure OK', 'Lights & indicators OK',
    'Brakes functional', 'No visible exterior damage', 'Documents in vehicle',
]
_POST_TRIP_DEFAULTS = [
    'Fuel level noted', 'New damage reported (if any)',
    'Vehicle returned clean', 'Odometer reading recorded',
]


# ── Helpers ──────────────────────────────────────────────────────────────────
def _ok(data):
    return {'success': True, 'data': data}


def _err(msg, code=400):
    return {'success': False, 'error': msg, 'code': code}


def _vehicle_dict(v, full=False):
    d = {
        'id': v.id,
        'name': v.display_name,
        'license_plate': v.license_plate or '',
        'vin_sn': v.vin_sn or '',
        'model': v.model_id.name if v.model_id else '',
        'brand': v.model_id.brand_id.name if v.model_id and v.model_id.brand_id else '',
        'category': v.category_id.name if v.category_id else '',
        'vehicle_type': v.vehicle_type or 'car',
        'color': v.color or '',
        'fuel_type': v.fuel_type or '',
        'transmission': v.transmission or '',
        'seats': v.seats or 0,
        'doors': v.doors or 0,
        'model_year': str(v.model_year) if v.model_year else '',
        'power': v.power or 0,
        'horsepower': v.horsepower or 0,
        'co2': v.co2 or 0.0,
        'vehicle_range': v.vehicle_range or 0,
        'electric_assistance': v.electric_assistance,
        'state': v.state_id.name if v.state_id else '',
        'state_id': v.state_id.id if v.state_id else False,
        'location': v.location or '',
        'driver_name': v.driver_id.name if v.driver_id else '',
        'driver_id': v.driver_id.id if v.driver_id else False,
        'future_driver_name': v.future_driver_id.name if v.future_driver_id else '',
        'manager_name': v.manager_id.name if v.manager_id else '',
        'manager_id': v.manager_id.id if v.manager_id else False,
        'odometer': v.odometer or 0.0,
        'odometer_unit': v.odometer_unit or 'kilometers',
        'acquisition_date': v.acquisition_date.isoformat() if v.acquisition_date else '',
        'tag_names': [t.name for t in v.tag_ids],
        'service_activity': v.service_activity or 'none',
        'contract_renewal_due_soon': v.contract_renewal_due_soon,
        'contract_renewal_overdue': v.contract_renewal_overdue,
        'contract_state': v.contract_state or '',
        'image_url': f'/web/image/fleet.vehicle/{v.id}/image_128',
    }
    if full:
        d.update({
            'car_value': v.car_value or 0.0,
            'net_car_value': v.net_car_value or 0.0,
            'residual_value': v.residual_value or 0.0,
            'trailer_hook': v.trailer_hook,
            'write_off_date': v.write_off_date.isoformat() if v.write_off_date else '',
            'order_date': v.order_date.isoformat() if v.order_date else '',
            'next_assignation_date': v.next_assignation_date.isoformat() if v.next_assignation_date else '',
            'description': v.description or '',
            'contract_count': v.contract_count,
            'service_count': v.service_count,
            'odometer_count': v.odometer_count,
            'history_count': v.history_count,
        })
    return d


def _trip_dict(t):
    return {
        'id': t.id,
        'name': t.name,
        'state': t.state,
        'trip_category': t.trip_category or 'other',
        'project_site': t.project_site or '',
        'client_name': t.client_name or '',
        'plot_ref': t.plot_ref or '',
        'vehicle_id': t.vehicle_id.id,
        'vehicle_name': t.vehicle_id.display_name if t.vehicle_id else '',
        'license_plate': t.vehicle_id.license_plate if t.vehicle_id else '',
        'driver_id': t.driver_id.id if t.driver_id else False,
        'driver_name': t.driver_id.name if t.driver_id else '',
        'employee_id': t.employee_id.id if t.employee_id else False,
        'employee_name': t.employee_id.name if t.employee_id else '',
        'date_start': t.date_start.isoformat() if t.date_start else '',
        'date_end': t.date_end.isoformat() if t.date_end else '',
        'actual_start': t.actual_start.isoformat() if t.actual_start else '',
        'actual_end': t.actual_end.isoformat() if t.actual_end else '',
        'origin': t.origin or '',
        'destination': t.destination or '',
        'purpose': t.purpose or '',
        'odometer_start': t.odometer_start or 0.0,
        'odometer_end': t.odometer_end or 0.0,
        'distance_km': t.distance_km or 0.0,
        'gps_distance_km': t.gps_distance_km or 0.0,
        'duration_hours': t.duration_hours or 0.0,
        'approved_by': t.approved_by.name if t.approved_by else '',
        'rejection_reason': t.rejection_reason or '',
        'cancel_reason': t.cancel_reason or '',
        'speed_alert': t.speed_alert,
        'speed_violation_count': t.speed_violation_count,
        'total_expense': t.total_expense or 0.0,
        'segments': [_segment_dict(s) for s in t.segment_ids],
        'expenses': [_expense_dict(e) for e in t.expense_ids],
    }


def _segment_dict(s):
    return {
        'id': s.id, 'sequence': s.sequence, 'name': s.name,
        'start_lat': s.start_lat, 'start_lon': s.start_lon,
        'start_address': s.start_address or '',
        'start_time': s.start_time.isoformat() if s.start_time else '',
        'end_lat': s.end_lat, 'end_lon': s.end_lon,
        'end_address': s.end_address or '',
        'end_time': s.end_time.isoformat() if s.end_time else '',
        'distance_km': s.distance_km or 0.0,
        'max_speed_kmh': s.max_speed_kmh or 0.0,
        'avg_speed_kmh': s.avg_speed_kmh or 0.0,
        'speed_exceeded': s.speed_exceeded,
        'notes': s.notes or '',
        'gps_trace': s.gps_trace or '',
    }


def _speed_log_dict(sl):
    return {
        'id': sl.id,
        'timestamp': sl.timestamp.isoformat() if sl.timestamp else '',
        'speed_kmh': sl.speed_kmh,
        'limit_kmh': sl.limit_kmh,
        'excess_kmh': sl.excess_kmh,
        'severity': sl.severity or 'low',
        'lat': sl.lat,
        'lon': sl.lon,
        'address': sl.address or '',
        'driver_name': sl.driver_id.name or sl.employee_id.name or '',
        'vehicle_name': sl.vehicle_id.display_name if sl.vehicle_id else '',
        'trip_name': sl.trip_id.name if sl.trip_id else '',
    }


def _contract_dict(c):
    return {
        'id': c.id,
        'name': c.name or '',
        'state': c.state,
        'vehicle_id': c.vehicle_id.id,
        'vehicle_name': c.vehicle_id.display_name if c.vehicle_id else '',
        'contract_type': c.cost_subtype_id.name if c.cost_subtype_id else '',
        'insurer': c.insurer_id.name if c.insurer_id else '',
        'ins_ref': c.ins_ref or '',
        'amount': c.amount or 0.0,
        'cost_generated': c.cost_generated or 0.0,
        'cost_frequency': c.cost_frequency or '',
        'start_date': c.start_date.isoformat() if c.start_date else '',
        'expiration_date': c.expiration_date.isoformat() if c.expiration_date else '',
        'days_left': c.days_left,
        'expires_today': c.expires_today,
        'responsible': c.user_id.name if c.user_id else '',
    }


def _service_dict(s):
    return {
        'id': s.id,
        'vehicle_id': s.vehicle_id.id,
        'vehicle_name': s.vehicle_id.display_name if s.vehicle_id else '',
        'service_type': s.service_type_id.name if s.service_type_id else '',
        'state': s.state or 'new',
        'amount': s.amount or 0.0,
        'date': s.date.isoformat() if s.date else '',
        'description': s.description or '',
        'vendor': s.vendor_id.name if s.vendor_id else '',
        'inv_ref': s.inv_ref or '',
        'notes': s.notes or '',
        'odometer': s.odometer or 0.0,
    }


def _inspection_dict(i):
    return {
        'id': i.id, 'inspection_type': i.inspection_type,
        'sequence': i.sequence, 'item': i.item, 'ok': i.ok,
        'notes': i.notes or '',
        'checked_by': i.checked_by.name if i.checked_by else '',
        'checked_at': i.checked_at.isoformat() if i.checked_at else '',
    }


def _expense_dict(e):
    return {
        'id': e.id, 'date': e.date.isoformat() if e.date else '',
        'category': e.category, 'amount': e.amount, 'note': e.note or '',
        'logged_by': e.logged_by.name if e.logged_by else '',
        'has_receipt': bool(e.receipt_image),
    }


def _odometer_dict(o):
    return {
        'id': o.id, 'date': o.date.isoformat() if o.date else '',
        'value': o.value, 'unit': o.unit or 'kilometers',
    }


def _driver_history_dict(h):
    return {
        'id': h.id,
        'driver_name': h.driver_id.name if h.driver_id else '',
        'date_start': h.date_start.isoformat() if h.date_start else '',
        'date_end': h.date_end.isoformat() if h.date_end else '',
    }


# ─────────────────────────────────────────────────────────────────────────────
class FleetController(http.Controller):

    def _fleet_available(self):
        return 'fleet.vehicle' in request.env

    def _is_manager(self):
        return request.env.user.has_group('base.group_system')

    # ═════════════════════════════════════════════════════════════
    # DASHBOARD
    # ═════════════════════════════════════════════════════════════
    @http.route('/messenger/api/v1/fleet/dashboard', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_dashboard(self):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            env = request.env
            employee = env['hr.employee'].search([('user_id', '=', env.uid)], limit=1)
            is_driver = bool(employee and env['fleet.vehicle'].search(
                [('driver_id', '=', employee.address_id.id)], limit=1))
            is_manager = self._is_manager()

            my_trips = env['fleet.vehicle.trip'].search(
                [('employee_id', '=', employee.id)] if employee else [('user_id', '=', env.uid)],
                limit=5, order='date_start desc')
            driver_trips = env['fleet.vehicle.trip'].search([
                ('driver_id', '=', employee.id),
                ('state', 'in', ('approved', 'in_progress')),
            ], limit=5, order='date_start asc') if employee else []

            stats = {}
            utilization = []
            expiring_contracts = []
            speed_violations = []

            if is_manager:
                today = date.today()
                month_start = today.replace(day=1)
                stats = {
                    'total_vehicles': env['fleet.vehicle'].search_count([]),
                    'available_vehicles': env['fleet.vehicle'].search_count([
                        ('state_id.name', 'not in', ['Archived', 'In Progress']),
                    ]),
                    'pending_approvals': env['fleet.vehicle.trip'].search_count(
                        [('state', '=', 'confirmed')]),
                    'speed_alerts': env['fleet.vehicle.trip'].search_count(
                        [('speed_alert', '=', True), ('state', 'not in', ('cancelled', 'rejected'))]),
                    'contracts_expiring': env['fleet.vehicle.log.contract'].search_count(
                        [('state', '=', 'open'),
                         ('expiration_date', '<=',
                          fields.Date.to_string(date.fromordinal(today.toordinal() + 30)))]
                    ) if 'fleet.vehicle.log.contract' in env else 0,
                    'services_overdue': env['fleet.vehicle'].search_count(
                        [('service_activity', '=', 'overdue')]),
                }
                # Vehicle utilization this month
                for v in env['fleet.vehicle'].search([], limit=15):
                    count = env['fleet.vehicle.trip'].search_count([
                        ('vehicle_id', '=', v.id),
                        ('date_start', '>=', month_start.isoformat()),
                        ('state', 'not in', ('cancelled', 'rejected')),
                    ])
                    total_km = sum(env['fleet.vehicle.trip'].search([
                        ('vehicle_id', '=', v.id),
                        ('state', '=', 'completed'),
                        ('date_start', '>=', month_start.isoformat()),
                    ]).mapped('distance_km'))
                    if count:
                        utilization.append({
                            'vehicle_id': v.id, 'vehicle_name': v.display_name,
                            'license_plate': v.license_plate or '',
                            'trip_count': count, 'total_km': round(total_km, 1),
                        })
                # Expiring contracts
                if 'fleet.vehicle.log.contract' in env:
                    for c in env['fleet.vehicle.log.contract'].search([
                        ('state', '=', 'open'), ('days_left', '<=', 30),
                    ], limit=5, order='expiration_date asc'):
                        expiring_contracts.append({
                            'id': c.id, 'name': c.name,
                            'vehicle': c.vehicle_id.display_name if c.vehicle_id else '',
                            'expiration_date': c.expiration_date.isoformat() if c.expiration_date else '',
                            'days_left': c.days_left,
                        })
                # Recent speed violations
                speed_violations = [_speed_log_dict(sl) for sl in
                    env['fleet.vehicle.speed.log'].search([], limit=10, order='timestamp desc')]
            else:
                stats = {
                    'total_vehicles': 0, 'available_vehicles': 0,
                    'pending_approvals': 0, 'speed_alerts': 0,
                    'contracts_expiring': 0, 'services_overdue': 0,
                }

            return _ok({
                'employee_id': employee.id if employee else False,
                'employee_name': employee.name if employee else '',
                'is_driver': is_driver, 'is_manager': is_manager,
                'stats': stats,
                'my_recent_trips': [_trip_dict(t) for t in my_trips],
                'driver_active_trips': [_trip_dict(t) for t in driver_trips],
                'vehicle_utilization': utilization,
                'expiring_contracts': expiring_contracts,
                'speed_violations': speed_violations,
            })
        except Exception as e:
            _logger.exception('fleet_dashboard error')
            return _err(str(e), 500)

    # ═════════════════════════════════════════════════════════════
    # VEHICLES
    # ═════════════════════════════════════════════════════════════
    @http.route('/messenger/api/v1/fleet/vehicles', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_vehicles(self, **kw):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            available_only = kw.get('available_only', False)
            vehicle_type = kw.get('vehicle_type')  # car | bike
            tag = kw.get('tag')
            domain = []
            if available_only:
                busy_ids = request.env['fleet.vehicle.trip'].search(
                    [('state', '=', 'in_progress')]).mapped('vehicle_id').ids
                domain.append(('id', 'not in', busy_ids))
            if vehicle_type:
                domain.append(('vehicle_type', '=', vehicle_type))
            if tag:
                domain.append(('tag_ids.name', 'ilike', tag))
            vehicles = request.env['fleet.vehicle'].search(domain, limit=100)
            return _ok([_vehicle_dict(v) for v in vehicles])
        except Exception as e:
            _logger.exception('fleet_vehicles error')
            return _err(str(e), 500)

    @http.route('/messenger/api/v1/fleet/vehicle/<int:vehicle_id>', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_vehicle_detail(self, vehicle_id):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            v = request.env['fleet.vehicle'].browse(vehicle_id)
            if not v.exists():
                return _err('vehicle_not_found', 404)
            odometer_logs = request.env['fleet.vehicle.odometer'].search(
                [('vehicle_id', '=', vehicle_id)], order='date desc', limit=20)
            service_logs = request.env['fleet.vehicle.log.services'].search(
                [('vehicle_id', '=', vehicle_id)], order='date desc', limit=20)
            driver_history = request.env['fleet.vehicle.assignation.log'].search(
                [('vehicle_id', '=', vehicle_id)], order='date_start desc', limit=20)
            contracts = []
            if 'fleet.vehicle.log.contract' in request.env:
                contracts = request.env['fleet.vehicle.log.contract'].search(
                    [('vehicle_id', '=', vehicle_id)], order='expiration_date desc', limit=10)
            return _ok({
                'vehicle': _vehicle_dict(v, full=True),
                'odometer_logs': [_odometer_dict(o) for o in odometer_logs],
                'service_logs': [_service_dict(s) for s in service_logs],
                'driver_history': [_driver_history_dict(h) for h in driver_history],
                'contracts': [_contract_dict(c) for c in contracts],
            })
        except Exception as e:
            _logger.exception('fleet_vehicle_detail error')
            return _err(str(e), 500)

    @http.route('/messenger/api/v1/fleet/vehicle/<int:vehicle_id>/state', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_vehicle_state_change(self, vehicle_id, **kw):
        """Manager changes vehicle state (e.g. Available → Damaged → In Maintenance)."""
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        if not self._is_manager():
            return _err('permission_denied', 403)
        try:
            v = request.env['fleet.vehicle'].browse(vehicle_id)
            if not v.exists():
                return _err('vehicle_not_found', 404)
            state_id = kw.get('state_id')
            state_name = kw.get('state_name')
            if state_id:
                v.state_id = int(state_id)
            elif state_name:
                state = request.env['fleet.vehicle.state'].search([('name', 'ilike', state_name)], limit=1)
                if not state:
                    return _err(f'State "{state_name}" not found')
                v.state_id = state.id
            else:
                return _err('state_id or state_name required')
            return _ok(_vehicle_dict(v, full=True))
        except Exception as e:
            _logger.exception('fleet_vehicle_state error')
            return _err(str(e), 500)

    @http.route('/messenger/api/v1/fleet/vehicle_states', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_vehicle_states(self):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        states = request.env['fleet.vehicle.state'].search([], order='sequence')
        return _ok([{'id': s.id, 'name': s.name} for s in states])

    # ═════════════════════════════════════════════════════════════
    # ODOMETER — manual entry
    # ═════════════════════════════════════════════════════════════
    @http.route('/messenger/api/v1/fleet/vehicle/<int:vehicle_id>/odometer/add', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_odometer_add(self, vehicle_id, **kw):
        """Log a manual odometer reading for a vehicle."""
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            v = request.env['fleet.vehicle'].browse(vehicle_id)
            if not v.exists():
                return _err('vehicle_not_found', 404)
            value = kw.get('value')
            if not value:
                return _err('value required')
            value = float(value)
            if value <= 0:
                return _err('odometer value must be positive')
            log = request.env['fleet.vehicle.odometer'].create({
                'vehicle_id': vehicle_id,
                'value': value,
                'date': kw.get('date') or fields.Date.today().isoformat(),
            })
            return _ok(_odometer_dict(log))
        except Exception as e:
            _logger.exception('fleet_odometer_add error')
            return _err(str(e), 500)

    # ═════════════════════════════════════════════════════════════
    # CONTRACTS
    # ═════════════════════════════════════════════════════════════
    @http.route('/messenger/api/v1/fleet/contracts', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_contracts(self, **kw):
        """List contracts — managers see all; others see their vehicle's contracts."""
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        if 'fleet.vehicle.log.contract' not in request.env:
            return _err('contract_module_not_installed')
        try:
            env = request.env
            state_filter = kw.get('state')  # futur | open | expired | closed
            expiring_soon = kw.get('expiring_soon', False)
            domain = []
            if not self._is_manager():
                employee = env['hr.employee'].search([('user_id', '=', env.uid)], limit=1)
                if employee and employee.address_id:
                    vids = env['fleet.vehicle'].search(
                        [('driver_id', '=', employee.address_id.id)]).ids
                    domain.append(('vehicle_id', 'in', vids))
                else:
                    return _ok([])
            if state_filter:
                domain.append(('state', '=', state_filter))
            if expiring_soon:
                domain.extend([('state', '=', 'open'), ('days_left', '<=', 30)])
            contracts = env['fleet.vehicle.log.contract'].search(
                domain, limit=100, order='expiration_date asc')
            return _ok([_contract_dict(c) for c in contracts])
        except Exception as e:
            _logger.exception('fleet_contracts error')
            return _err(str(e), 500)

    @http.route('/messenger/api/v1/fleet/contract/create', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_contract_create(self, **kw):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        if not self._is_manager():
            return _err('permission_denied', 403)
        try:
            required = ['vehicle_id', 'start_date', 'expiration_date']
            for f in required:
                if not kw.get(f):
                    return _err(f'Missing field: {f}')
            vals = {
                'vehicle_id': int(kw['vehicle_id']),
                'start_date': kw['start_date'],
                'expiration_date': kw['expiration_date'],
                'amount': float(kw.get('amount', 0)),
                'ins_ref': kw.get('ins_ref', ''),
                'state': 'open',
            }
            if kw.get('cost_subtype_id'):
                vals['cost_subtype_id'] = int(kw['cost_subtype_id'])
            if kw.get('insurer_name'):
                partner = request.env['res.partner'].search(
                    [('name', 'ilike', kw['insurer_name'])], limit=1)
                if partner:
                    vals['insurer_id'] = partner.id
            c = request.env['fleet.vehicle.log.contract'].create(vals)
            return _ok(_contract_dict(c))
        except Exception as e:
            _logger.exception('fleet_contract_create error')
            return _err(str(e), 500)

    # ═════════════════════════════════════════════════════════════
    # SERVICES
    # ═════════════════════════════════════════════════════════════
    @http.route('/messenger/api/v1/fleet/services', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_services(self, **kw):
        """List service records — optionally filter by vehicle or state."""
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            domain = []
            if kw.get('vehicle_id'):
                domain.append(('vehicle_id', '=', int(kw['vehicle_id'])))
            if kw.get('state'):
                domain.append(('state', '=', kw['state']))
            services = request.env['fleet.vehicle.log.services'].search(
                domain, limit=50, order='date desc')
            return _ok([_service_dict(s) for s in services])
        except Exception as e:
            _logger.exception('fleet_services error')
            return _err(str(e), 500)

    @http.route('/messenger/api/v1/fleet/service/create', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_service_create(self, **kw):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            for f in ['vehicle_id', 'name']:
                if not kw.get(f):
                    return _err(f'Missing field: {f}')
            vals = {
                'vehicle_id': int(kw['vehicle_id']),
                'name': kw['name'],
                'description': kw.get('description', kw.get('name', '')),
                'notes': kw.get('notes', ''),
                'amount': float(kw.get('cost', 0)),
                'date': kw.get('date') or fields.Date.today().isoformat(),
                'state': 'new',
            }
            if kw.get('service_type_id'):
                vals['service_type_id'] = int(kw['service_type_id'])
            svc = request.env['fleet.vehicle.log.services'].create(vals)
            return _ok(_service_dict(svc))
        except Exception as e:
            _logger.exception('fleet_service_create error')
            return _err(str(e), 500)

    @http.route('/messenger/api/v1/fleet/service/<int:service_id>/state', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_service_state(self, service_id, **kw):
        """Update service log state: new → running → done / cancelled."""
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            svc = request.env['fleet.vehicle.log.services'].browse(service_id)
            if not svc.exists():
                return _err('service_not_found', 404)
            new_state = kw.get('state')
            if new_state not in ('new', 'running', 'done', 'cancelled'):
                return _err('invalid state. Use: new | running | done | cancelled')
            vals = {'state': new_state}
            if kw.get('notes'):
                vals['notes'] = kw['notes']
            if kw.get('cost'):
                vals['amount'] = float(kw['cost'])
            svc.write(vals)
            return _ok(_service_dict(svc))
        except Exception as e:
            _logger.exception('fleet_service_state error')
            return _err(str(e), 500)

    @http.route('/messenger/api/v1/fleet/service_types', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_service_types(self):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        types = request.env['fleet.service.type'].search([])
        return _ok([{'id': t.id, 'name': t.name, 'category': t.category or ''} for t in types])

    # ═════════════════════════════════════════════════════════════
    # DRIVER ASSIGNMENT HISTORY
    # ═════════════════════════════════════════════════════════════
    @http.route('/messenger/api/v1/fleet/vehicle/<int:vehicle_id>/driver_history', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_driver_history(self, vehicle_id):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            history = request.env['fleet.vehicle.assignation.log'].search(
                [('vehicle_id', '=', vehicle_id)], order='date_start desc', limit=50)
            return _ok([_driver_history_dict(h) for h in history])
        except Exception as e:
            _logger.exception('fleet_driver_history error')
            return _err(str(e), 500)

    # ═════════════════════════════════════════════════════════════
    # TRIPS
    # ═════════════════════════════════════════════════════════════
    @http.route('/messenger/api/v1/fleet/trips', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_trips(self, **kw):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            env = request.env
            employee = env['hr.employee'].search([('user_id', '=', env.uid)], limit=1)
            scope = kw.get('scope', 'mine')
            limit = min(int(kw.get('limit', 20)), 100)
            offset = int(kw.get('offset', 0))
            trip_category = kw.get('trip_category')
            project_site = kw.get('project_site')

            if scope == 'mine' and employee:
                domain = [('employee_id', '=', employee.id)]
            elif scope == 'driver' and employee:
                domain = [('driver_id', '=', employee.id)]
            elif scope == 'all' and self._is_manager():
                domain = []
            else:
                domain = [('user_id', '=', env.uid)]

            if kw.get('state'):
                domain.append(('state', '=', kw['state']))
            if trip_category:
                domain.append(('trip_category', '=', trip_category))
            if project_site:
                domain.append(('project_site', 'ilike', project_site))

            trips = env['fleet.vehicle.trip'].search(domain, limit=limit, offset=offset,
                                                     order='date_start desc')
            total = env['fleet.vehicle.trip'].search_count(domain)
            return _ok({'trips': [_trip_dict(t) for t in trips], 'total': total})
        except Exception as e:
            _logger.exception('fleet_trips error')
            return _err(str(e), 500)

    @http.route('/messenger/api/v1/fleet/trip/create', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_trip_create(self, **kw):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            env = request.env
            for f in ['vehicle_id', 'date_start', 'date_end', 'origin', 'destination']:
                if not kw.get(f):
                    return _err(f'Missing required field: {f}')

            vehicle_id = int(kw['vehicle_id'])
            date_start, date_end = kw['date_start'], kw['date_end']

            # Conflict check
            conflict = env['fleet.vehicle.trip'].search([
                ('vehicle_id', '=', vehicle_id),
                ('state', 'not in', ('cancelled', 'rejected', 'completed')),
                ('date_start', '<', date_end), ('date_end', '>', date_start),
            ], limit=1)
            if conflict:
                return _err(
                    f'Vehicle already booked ({conflict.name} by {conflict.employee_id.name}) during this period.',
                    409)

            employee = env['hr.employee'].search([('user_id', '=', env.uid)], limit=1)
            vals = {
                'vehicle_id': vehicle_id,
                'date_start': date_start, 'date_end': date_end,
                'origin': kw['origin'], 'destination': kw['destination'],
                'purpose': kw.get('purpose', ''),
                'trip_category': kw.get('trip_category', 'other'),
                'project_site': kw.get('project_site', ''),
                'client_name': kw.get('client_name', ''),
                'plot_ref': kw.get('plot_ref', ''),
                'employee_id': employee.id if employee else False,
            }
            if kw.get('driver_id'):
                vals['driver_id'] = int(kw['driver_id'])
            trip = env['fleet.vehicle.trip'].create(vals)
            trip.action_confirm()
            return _ok(_trip_dict(trip))
        except Exception as e:
            _logger.exception('fleet_trip_create error')
            return _err(str(e), 500)

    @http.route('/messenger/api/v1/fleet/trip/<int:trip_id>/action', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_trip_action(self, trip_id, **kw):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            trip = request.env['fleet.vehicle.trip'].browse(trip_id)
            if not trip.exists():
                return _err('trip_not_found', 404)
            action = kw.get('action')
            if action == 'approve':
                if not self._is_manager():
                    return _err('permission_denied', 403)
                trip.action_approve()
            elif action == 'reject':
                if not self._is_manager():
                    return _err('permission_denied', 403)
                trip.action_reject(reason=kw.get('reason', ''))
            elif action == 'start':
                trip.action_start()
            elif action == 'complete':
                if kw.get('odometer_end'):
                    trip.odometer_end = float(kw['odometer_end'])
                trip.action_complete()
            elif action == 'cancel':
                trip.action_cancel(reason=kw.get('reason', ''))
            else:
                return _err('unknown_action')
            return _ok(_trip_dict(trip))
        except Exception as e:
            _logger.exception('fleet_trip_action error')
            return _err(str(e), 500)

    # ═════════════════════════════════════════════════════════════
    # GPS SEGMENTS
    # ═════════════════════════════════════════════════════════════
    @http.route('/messenger/api/v1/fleet/trip/<int:trip_id>/segment/start', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_segment_start(self, trip_id, **kw):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            trip = request.env['fleet.vehicle.trip'].browse(trip_id)
            if not trip.exists():
                return _err('trip_not_found', 404)
            if trip.state != 'in_progress':
                return _err('trip_not_in_progress')
            seq = len(trip.segment_ids) + 1
            seg = request.env['fleet.vehicle.trip.segment'].create({
                'trip_id': trip_id, 'sequence': seq,
                'name': kw.get('name', f'Leg {seq}'),
                'start_lat': float(kw.get('lat', 0)),
                'start_lon': float(kw.get('lon', 0)),
                'start_address': kw.get('address', ''),
                'start_time': fields.Datetime.now(),
            })
            return _ok(_segment_dict(seg))
        except Exception as e:
            _logger.exception('fleet_segment_start error')
            return _err(str(e), 500)

    @http.route('/messenger/api/v1/fleet/trip/segment/<int:segment_id>/end', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_segment_end(self, segment_id, **kw):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            seg = request.env['fleet.vehicle.trip.segment'].browse(segment_id)
            if not seg.exists():
                return _err('segment_not_found', 404)
            end_lat = float(kw.get('lat', 0))
            end_lon = float(kw.get('lon', 0))
            gps_trace_raw = kw.get('gps_trace')
            total_distance = 0.0
            speeds = []
            if gps_trace_raw:
                try:
                    points = json.loads(gps_trace_raw)
                    for i in range(1, len(points)):
                        p1, p2 = points[i - 1], points[i]
                        d = _haversine_km(p1[0], p1[1], p2[0], p2[1])
                        total_distance += d
                        dt_s = (p2[2] - p1[2]) / 1000.0 if len(p1) > 2 else 0
                        if dt_s > 0:
                            speeds.append(d / dt_s * 3600)
                except Exception:
                    pass
            if not total_distance and seg.start_lat and seg.start_lon:
                total_distance = _haversine_km(seg.start_lat, seg.start_lon, end_lat, end_lon)
            max_speed = max(speeds) if speeds else 0.0
            avg_speed = sum(speeds) / len(speeds) if speeds else 0.0
            seg.write({
                'end_lat': end_lat, 'end_lon': end_lon,
                'end_address': kw.get('address', ''),
                'end_time': fields.Datetime.now(),
                'distance_km': round(total_distance, 3),
                'max_speed_kmh': round(max_speed, 1),
                'avg_speed_kmh': round(avg_speed, 1),
                'gps_trace': gps_trace_raw or '',
                'notes': kw.get('notes', ''),
            })
            seg.trip_id.gps_distance_km = sum(seg.trip_id.segment_ids.mapped('distance_km'))

            # Speed alert notification to managers
            if seg.speed_exceeded:
                cfg = request.env['messenger.config'].search([], limit=1)
                threshold = cfg.fleet_speed_limit_kmh if cfg else 100.0
                seg.trip_id._notify_managers(
                    f'⚠️ Speed Alert — {seg.trip_id.vehicle_id.display_name}',
                    f'{seg.trip_id.driver_id.name or seg.trip_id.employee_id.name} exceeded '
                    f'{threshold:.0f} km/h (max: {max_speed:.0f} km/h) on trip {seg.trip_id.name}.',
                    'fleet_speed_alert',
                )
            return _ok(_segment_dict(seg))
        except Exception as e:
            _logger.exception('fleet_segment_end error')
            return _err(str(e), 500)

    # ═════════════════════════════════════════════════════════════
    # SPEED VIOLATION LOGGING (real-time from app)
    # ═════════════════════════════════════════════════════════════
    @http.route('/messenger/api/v1/fleet/trip/<int:trip_id>/speed_log', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_speed_log(self, trip_id, **kw):
        """
        Mobile app calls this when it detects the driver exceeding the speed limit.
        Records the violation, notifies driver AND manager (severity-based).
        """
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            trip = request.env['fleet.vehicle.trip'].browse(trip_id)
            if not trip.exists():
                return _err('trip_not_found', 404)

            cfg = request.env['messenger.config'].search([], limit=1)
            limit_kmh = float(kw.get('limit_kmh') or
                              (cfg.fleet_speed_limit_kmh if cfg else 100.0) or 100.0)
            speed_kmh = float(kw.get('speed_kmh', 0))

            if speed_kmh <= limit_kmh:
                return _ok({'logged': False, 'reason': 'speed_within_limit'})

            log = request.env['fleet.vehicle.speed.log'].create({
                'trip_id': trip_id,
                'speed_kmh': speed_kmh,
                'limit_kmh': limit_kmh,
                'lat': float(kw.get('lat', 0)),
                'lon': float(kw.get('lon', 0)),
                'address': kw.get('address', ''),
                'timestamp': fields.Datetime.now(),
            })

            return _ok({
                'logged': True,
                'id': log.id,
                'severity': log.severity,
                'excess_kmh': log.excess_kmh,
                'driver_notified': log.driver_notified,
                'manager_notified': log.manager_notified,
                'speed_limit': limit_kmh,
            })
        except Exception as e:
            _logger.exception('fleet_speed_log error')
            return _err(str(e), 500)

    @http.route('/messenger/api/v1/fleet/speed_logs', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_speed_logs_list(self, **kw):
        """Manager views speed violation logs — filterable by vehicle/driver/trip."""
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            domain = []
            if kw.get('vehicle_id'):
                domain.append(('vehicle_id', '=', int(kw['vehicle_id'])))
            if kw.get('trip_id'):
                domain.append(('trip_id', '=', int(kw['trip_id'])))
            if kw.get('severity'):
                domain.append(('severity', '=', kw['severity']))
            if kw.get('date_from'):
                domain.append(('timestamp', '>=', kw['date_from']))
            if kw.get('date_to'):
                domain.append(('timestamp', '<=', kw['date_to']))
            limit = min(int(kw.get('limit', 50)), 200)
            logs = request.env['fleet.vehicle.speed.log'].search(
                domain, limit=limit, order='timestamp desc')
            total = request.env['fleet.vehicle.speed.log'].search_count(domain)

            # Aggregate by driver for summary
            by_driver = {}
            for sl in logs:
                name = sl.driver_id.name or sl.employee_id.name or 'Unknown'
                by_driver.setdefault(name, {'count': 0, 'max_speed': 0})
                by_driver[name]['count'] += 1
                by_driver[name]['max_speed'] = max(by_driver[name]['max_speed'], sl.speed_kmh)

            return _ok({
                'logs': [_speed_log_dict(sl) for sl in logs],
                'total': total,
                'summary_by_driver': [
                    {'driver': k, 'violation_count': v['count'], 'max_speed': v['max_speed']}
                    for k, v in sorted(by_driver.items(), key=lambda x: -x[1]['count'])
                ],
            })
        except Exception as e:
            _logger.exception('fleet_speed_logs_list error')
            return _err(str(e), 500)

    @http.route('/messenger/api/v1/fleet/speed_limit', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_speed_limit_get(self):
        """Return current global speed limit from config."""
        cfg = request.env['messenger.config'].search([], limit=1)
        limit = (cfg.fleet_speed_limit_kmh if cfg else 100.0) or 100.0
        return _ok({'speed_limit_kmh': limit})

    # ═════════════════════════════════════════════════════════════
    # INSPECTION
    # ═════════════════════════════════════════════════════════════
    @http.route('/messenger/api/v1/fleet/trip/<int:trip_id>/inspection', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_inspection_get(self, trip_id, **kw):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            trip = request.env['fleet.vehicle.trip'].browse(trip_id)
            if not trip.exists():
                return _err('trip_not_found', 404)
            itype = kw.get('type', 'pre')
            items = request.env['fleet.vehicle.trip.inspection'].search(
                [('trip_id', '=', trip_id), ('inspection_type', '=', itype)])
            if not items:
                defaults = _PRE_TRIP_DEFAULTS if itype == 'pre' else _POST_TRIP_DEFAULTS
                items = request.env['fleet.vehicle.trip.inspection'].create([{
                    'trip_id': trip_id, 'inspection_type': itype,
                    'sequence': (i + 1) * 10, 'item': label,
                } for i, label in enumerate(defaults)])
            return _ok([_inspection_dict(i) for i in items])
        except Exception as e:
            _logger.exception('fleet_inspection error')
            return _err(str(e), 500)

    @http.route('/messenger/api/v1/fleet/inspection/<int:item_id>/update', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_inspection_update(self, item_id, **kw):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            item = request.env['fleet.vehicle.trip.inspection'].browse(item_id)
            if not item.exists():
                return _err('item_not_found', 404)
            vals = {}
            if 'ok' in kw:
                vals['ok'] = bool(kw['ok'])
                vals['checked_by'] = request.env.uid if vals['ok'] else False
                vals['checked_at'] = fields.Datetime.now() if vals['ok'] else False
            if 'notes' in kw:
                vals['notes'] = kw['notes']
            item.write(vals)
            return _ok(_inspection_dict(item))
        except Exception as e:
            _logger.exception('fleet_inspection_update error')
            return _err(str(e), 500)

    # ═════════════════════════════════════════════════════════════
    # EXPENSES
    # ═════════════════════════════════════════════════════════════
    @http.route('/messenger/api/v1/fleet/trip/<int:trip_id>/expense/add', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_expense_add(self, trip_id, **kw):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            trip = request.env['fleet.vehicle.trip'].browse(trip_id)
            if not trip.exists():
                return _err('trip_not_found', 404)
            if not kw.get('amount'):
                return _err('amount required')
            vals = {
                'trip_id': trip_id,
                'category': kw.get('category', 'fuel'),
                'amount': float(kw['amount']),
                'note': kw.get('note', ''),
                'date': kw.get('date') or fields.Date.today().isoformat(),
                'logged_by': request.env.uid,
            }
            if kw.get('receipt_base64'):
                vals['receipt_image'] = kw['receipt_base64']
            expense = request.env['fleet.vehicle.trip.expense'].create(vals)
            return _ok(_expense_dict(expense))
        except Exception as e:
            _logger.exception('fleet_expense_add error')
            return _err(str(e), 500)

    @http.route('/messenger/api/v1/fleet/trip/<int:trip_id>/expenses', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_expenses_list(self, trip_id):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            trip = request.env['fleet.vehicle.trip'].browse(trip_id)
            if not trip.exists():
                return _err('trip_not_found', 404)
            return _ok({'expenses': [_expense_dict(e) for e in trip.expense_ids],
                        'total': trip.total_expense})
        except Exception as e:
            _logger.exception('fleet_expenses_list error')
            return _err(str(e), 500)

    # ═════════════════════════════════════════════════════════════
    # CALENDAR
    # ═════════════════════════════════════════════════════════════
    @http.route('/messenger/api/v1/fleet/calendar', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_calendar(self, **kw):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            domain = [('state', 'not in', ('cancelled', 'rejected'))]
            if kw.get('date_from'):
                domain.append(('date_end', '>=', kw['date_from']))
            if kw.get('date_to'):
                domain.append(('date_start', '<=', kw['date_to']))
            if kw.get('vehicle_id'):
                domain.append(('vehicle_id', '=', int(kw['vehicle_id'])))
            if kw.get('trip_category'):
                domain.append(('trip_category', '=', kw['trip_category']))
            trips = request.env['fleet.vehicle.trip'].search(domain, limit=200, order='date_start asc')
            return _ok([{
                'id': t.id,
                'title': f'{t.vehicle_id.display_name} — {t.employee_id.name}',
                'start': t.date_start.isoformat() if t.date_start else '',
                'end': t.date_end.isoformat() if t.date_end else '',
                'state': t.state,
                'trip_category': t.trip_category or '',
                'project_site': t.project_site or '',
                'vehicle_id': t.vehicle_id.id,
                'vehicle_name': t.vehicle_id.display_name,
                'license_plate': t.vehicle_id.license_plate or '',
                'employee_name': t.employee_id.name if t.employee_id else '',
                'origin': t.origin or '',
                'destination': t.destination or '',
            } for t in trips])
        except Exception as e:
            _logger.exception('fleet_calendar error')
            return _err(str(e), 500)

    # ═════════════════════════════════════════════════════════════
    # ADMIN
    # ═════════════════════════════════════════════════════════════
    @http.route('/messenger/api/v1/fleet/admin/pending', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_admin_pending(self):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        if not self._is_manager():
            return _err('permission_denied', 403)
        trips = request.env['fleet.vehicle.trip'].search(
            [('state', '=', 'confirmed')], order='date_start asc')
        return _ok([_trip_dict(t) for t in trips])

    @http.route('/messenger/api/v1/fleet/drivers', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_drivers(self):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        vehicles = request.env['fleet.vehicle'].search([('driver_id', '!=', False)])
        employees = request.env['hr.employee'].search(
            [('address_id', 'in', vehicles.mapped('driver_id').ids)])
        emp_map = {e.address_id.id: e for e in employees}
        result = []
        for v in vehicles:
            emp = emp_map.get(v.driver_id.id)
            result.append({
                'vehicle_id': v.id, 'vehicle_name': v.display_name,
                'driver_partner_id': v.driver_id.id, 'driver_name': v.driver_id.name,
                'employee_id': emp.id if emp else False,
                'employee_name': emp.name if emp else v.driver_id.name,
            })
        return _ok(result)

    # ═════════════════════════════════════════════════════════════
    # REAL ESTATE — ANALYTICS
    # ═════════════════════════════════════════════════════════════
    @http.route('/messenger/api/v1/fleet/realestate/report', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_realestate_report(self, **kw):
        """
        Real-estate specific: trips by category, project site, client.
        Gives management a cost/activity breakdown per project/site.
        """
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            date_from = kw.get('date_from')
            date_to = kw.get('date_to')
            domain = [('state', 'not in', ('cancelled', 'rejected'))]
            if date_from:
                domain.append(('date_start', '>=', date_from))
            if date_to:
                domain.append(('date_start', '<=', date_to))

            trips = request.env['fleet.vehicle.trip'].search(domain)

            # By category
            by_category = {}
            for t in trips:
                cat = t.trip_category or 'other'
                by_category.setdefault(cat, {'count': 0, 'km': 0.0, 'expense': 0.0})
                by_category[cat]['count'] += 1
                by_category[cat]['km'] += t.distance_km or 0
                by_category[cat]['expense'] += t.total_expense or 0

            # By project site
            by_site = {}
            for t in trips:
                site = t.project_site or 'Unassigned'
                by_site.setdefault(site, {'count': 0, 'km': 0.0, 'expense': 0.0})
                by_site[site]['count'] += 1
                by_site[site]['km'] += t.distance_km or 0
                by_site[site]['expense'] += t.total_expense or 0

            # Speed violations in period
            speed_domain = []
            if date_from:
                speed_domain.append(('timestamp', '>=', date_from))
            if date_to:
                speed_domain.append(('timestamp', '<=', date_to))
            violations = request.env['fleet.vehicle.speed.log'].search_count(speed_domain)

            return _ok({
                'total_trips': len(trips),
                'total_km': round(sum(t.distance_km for t in trips), 1),
                'total_expense': round(sum(t.total_expense for t in trips), 2),
                'speed_violations': violations,
                'by_category': [
                    {'category': k, 'trips': v['count'],
                     'km': round(v['km'], 1), 'expense': round(v['expense'], 2)}
                    for k, v in sorted(by_category.items(), key=lambda x: -x[1]['count'])
                ],
                'by_project_site': [
                    {'site': k, 'trips': v['count'],
                     'km': round(v['km'], 1), 'expense': round(v['expense'], 2)}
                    for k, v in sorted(by_site.items(), key=lambda x: -x[1]['count'])
                ],
            })
        except Exception as e:
            _logger.exception('fleet_realestate_report error')
            return _err(str(e), 500)

    # ═════════════════════════════════════════════════════════════
    # SOS
    # ═════════════════════════════════════════════════════════════
    @http.route('/messenger/api/v1/fleet/trip/<int:trip_id>/sos', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_sos(self, trip_id, **kw):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            trip = request.env['fleet.vehicle.trip'].browse(trip_id)
            if not trip.exists():
                return _err('trip_not_found', 404)
            lat, lon = kw.get('lat', 0), kw.get('lon', 0)
            message = kw.get('message', 'Driver needs assistance')
            driver_name = trip.driver_id.name or trip.employee_id.name or 'Driver'
            maps_url = f'https://maps.google.com/?q={lat},{lon}'
            trip._notify_managers(
                f'🆘 SOS — {driver_name}',
                f'{driver_name} needs help on trip {trip.name}. Vehicle: {trip.vehicle_id.display_name}. '
                f'Message: {message}. Location: {maps_url}',
                'fleet_sos',
            )
            trip.message_post(
                body=f'🆘 <b>SOS Alert</b> from {driver_name}<br/>Message: {message}<br/>'
                     f'<a href="{maps_url}">View Location</a>',
                message_type='comment', subtype_xmlid='mail.mt_note',
            )
            return _ok({'sent': True, 'maps_url': maps_url})
        except Exception as e:
            _logger.exception('fleet_sos error')
            return _err(str(e), 500)

    # ═════════════════════════════════════════════════════════════
    # LIVE TRIP — GPS NOTES & SERVICE STOPS
    # ═════════════════════════════════════════════════════════════

    @http.route('/messenger/api/v1/fleet/trip/<int:trip_id>/gps_complete', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_trip_gps_complete(self, trip_id, **kw):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            trip = request.env['fleet.vehicle.trip'].browse(trip_id)
            if not trip.exists():
                return _err('trip_not_found', 404)
            gps_km = float(kw.get('gps_distance_km', 0))
            stop_lat = float(kw.get('stop_lat', 0))
            stop_lon = float(kw.get('stop_lon', 0))
            elapsed_sec = int(kw.get('elapsed_sec', 0))
            note = kw.get('note', '').strip()
            vals = {}
            if gps_km > 0:
                vals['gps_distance_km'] = gps_km
                if not trip.odometer_end and trip.odometer_start:
                    vals['odometer_end'] = round(trip.odometer_start + gps_km, 2)
            trip.write(vals)
            # Create vehicle odometer log
            if gps_km > 0 and trip.vehicle_id:
                new_odometer = (trip.odometer_end or 0.0) or (trip.odometer_start + gps_km)
                if new_odometer > 0:
                    try:
                        request.env['fleet.vehicle.odometer'].create({
                            'vehicle_id': trip.vehicle_id.id,
                            'value': round(new_odometer, 2),
                            'date': fields.Date.today(),
                            'driver_id': trip.driver_id.address_id.id if trip.driver_id and trip.driver_id.address_id else False,
                        })
                    except Exception:
                        pass
            maps_url = f'https://maps.google.com/?q={stop_lat},{stop_lon}' if stop_lat else ''
            h = elapsed_sec // 3600
            m = (elapsed_sec % 3600) // 60
            s = elapsed_sec % 60
            body = (f'⏹ <b>GPS Tracking Stopped</b><br/>'
                    f'GPS Distance: {gps_km:.2f} km | Duration: {h:02d}:{m:02d}:{s:02d}')
            if trip.odometer_end:
                body += f'<br/>Odometer updated: {trip.odometer_end:.1f} km'
            if maps_url:
                body += f'<br/>Stop location: <a href="{maps_url}">View on map</a>'
            if note:
                body += f'<br/>Note: {note}'
            trip.message_post(body=body, message_type='comment', subtype_xmlid='mail.mt_note')
            return _ok({
                'saved': True,
                'gps_distance_km': gps_km,
                'odometer_end': trip.odometer_end or 0.0,
            })
        except Exception as e:
            _logger.exception('fleet_trip_gps_complete error')
            return _err(str(e), 500)

    @http.route('/messenger/api/v1/fleet/trip/<int:trip_id>/log_note', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_trip_log_note(self, trip_id, **kw):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            trip = request.env['fleet.vehicle.trip'].browse(trip_id)
            if not trip.exists():
                return _err('trip_not_found', 404)
            event = kw.get('event', 'note')
            lat = float(kw.get('lat', 0))
            lon = float(kw.get('lon', 0))
            note = kw.get('note', '').strip()
            icons = {'start': '▶️', 'pause': '⏸️', 'resume': '▶️', 'stop': '⏹️', 'note': '📝'}
            labels = {'start': 'Trip Started', 'pause': 'Trip Paused', 'resume': 'Trip Resumed',
                      'stop': 'Trip Stopped', 'note': 'Note'}
            icon = icons.get(event, '📝')
            label = labels.get(event, 'Note')
            maps_url = f'https://maps.google.com/?q={lat},{lon}' if lat else ''
            body = f'{icon} <b>{label}</b>'
            if maps_url:
                body += f' — <a href="{maps_url}">{lat:.5f}, {lon:.5f}</a>'
            if note:
                body += f'<br/>{note}'
            trip.message_post(body=body, message_type='comment', subtype_xmlid='mail.mt_note')
            return _ok({'posted': True})
        except Exception as e:
            _logger.exception('fleet_trip_log_note error')
            return _err(str(e), 500)

    @http.route('/messenger/api/v1/fleet/trip/<int:trip_id>/service_stop', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_trip_service_stop(self, trip_id, **kw):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            trip = request.env['fleet.vehicle.trip'].browse(trip_id)
            if not trip.exists():
                return _err('trip_not_found', 404)
            service_type = kw.get('service_type', 'other')
            note = kw.get('note', '').strip()
            amount = float(kw.get('amount', 0))
            lat = float(kw.get('lat', 0))
            lon = float(kw.get('lon', 0))
            svc_vals = {
                'vehicle_id': trip.vehicle_id.id,
                'date': fields.Date.today(),
                'description': f'[Trip {trip.name}] {service_type.title()}: {note}',
                'notes': note,
                'state': 'done',
            }
            if amount > 0:
                svc_vals['amount'] = amount
            if kw.get('odometer'):
                svc_vals['odometer'] = float(kw['odometer'])
            svc_type_rec = request.env['fleet.service.type'].search([('name', 'ilike', service_type)], limit=1)
            if svc_type_rec:
                svc_vals['service_type_id'] = svc_type_rec.id
            svc = request.env['fleet.vehicle.log.services'].create(svc_vals)
            if amount > 0:
                cat_map = {'fuel': 'fuel', 'breakdown': 'other', 'food': 'meals', 'rest': 'other', 'other': 'other'}
                request.env['fleet.vehicle.trip.expense'].create({
                    'trip_id': trip_id,
                    'category': cat_map.get(service_type, 'other'),
                    'amount': amount,
                    'note': f'{service_type.title()} stop: {note}',
                    'date': fields.Date.today(),
                    'logged_by': request.env.uid,
                })
            maps_url = f'https://maps.google.com/?q={lat},{lon}' if lat else ''
            icons_map = {'fuel': '⛽', 'breakdown': '🔧', 'food': '🍽️', 'rest': '😴', 'other': '🛑'}
            icon = icons_map.get(service_type, '🛑')
            body = f'{icon} <b>Service Stop — {service_type.title()}</b>'
            if maps_url:
                body += f' at <a href="{maps_url}">{lat:.5f}, {lon:.5f}</a>'
            if note:
                body += f'<br/>Note: {note}'
            if amount > 0:
                body += f'<br/>Amount: {amount:.2f}'
            trip.message_post(body=body, message_type='comment', subtype_xmlid='mail.mt_note')
            return _ok({'service_id': svc.id, 'posted': True})
        except Exception as e:
            _logger.exception('fleet_trip_service_stop error')
            return _err(str(e), 500)

    # ═════════════════════════════════════════════════════════════
    # PDF REPORT
    # ═════════════════════════════════════════════════════════════
    @http.route('/messenger/api/v1/fleet/trip/<int:trip_id>/report', type='jsonrpc', auth='user', methods=['POST'])
    def fleet_trip_report(self, trip_id):
        if not self._fleet_available():
            return _err('fleet_module_not_installed')
        try:
            trip = request.env['fleet.vehicle.trip'].browse(trip_id)
            if not trip.exists():
                return _err('trip_not_found', 404)
            report = request.env['ir.actions.report'].search(
                [('report_name', '=', 'odoo_messenger_api.report_fleet_trip')], limit=1)
            if not report:
                return _ok({'type': 'json', 'trip': _trip_dict(trip)})
            pdf_content, _ = report._render_qweb_pdf([trip_id])
            return _ok({'type': 'pdf', 'filename': f'trip_{trip.name}.pdf',
                        'base64': base64.b64encode(pdf_content).decode()})
        except Exception as e:
            _logger.exception('fleet_trip_report error')
            return _err(str(e), 500)


def _haversine_km(lat1, lon1, lat2, lon2):
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
