# -*- coding: utf-8 -*-
import math
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError

_SPEED_ALERT_DEFAULT = 100.0  # km/h


def haversine_km(lat1, lon1, lat2, lon2):
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


# ─────────────────────────────────────────────────────────────────────────────
class FleetVehicleTrip(models.Model):
    """
    Car booking/trip request.
    Workflow: draft → confirmed → approved → in_progress → completed / rejected / cancelled
    """
    _name = 'fleet.vehicle.trip'
    _description = 'Fleet Vehicle Trip'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date_start desc'

    name = fields.Char(string='Trip Reference', required=True, copy=False,
                       readonly=True, default='New', tracking=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('approved', 'Approved'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('rejected', 'Rejected'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', required=True, tracking=True)

    # ── Requester ─────────────────────────────────────────────────
    employee_id = fields.Many2one('hr.employee', string='Requested By',
                                  required=True, tracking=True,
                                  default=lambda self: self.env['hr.employee'].search(
                                      [('user_id', '=', self.env.uid)], limit=1))
    user_id = fields.Many2one('res.users', related='employee_id.user_id', store=True)

    # ── Vehicle & Driver ──────────────────────────────────────────
    vehicle_id = fields.Many2one('fleet.vehicle', string='Vehicle',
                                 required=True, tracking=True,
                                 domain=[('state_id.name', 'not in', ['Archived'])])
    driver_id = fields.Many2one('hr.employee', string='Driver', tracking=True)
    driver_user_id = fields.Many2one('res.users', related='driver_id.user_id', store=True)

    # ── Schedule ──────────────────────────────────────────────────
    date_start = fields.Datetime(string='Departure', required=True, tracking=True)
    date_end = fields.Datetime(string='Expected Return', required=True, tracking=True)
    actual_start = fields.Datetime(string='Actual Start')
    actual_end = fields.Datetime(string='Actual End')

    # ── Route ────────────────────────────────────────────────────
    origin = fields.Char(string='From', required=True)
    destination = fields.Char(string='To', required=True)
    purpose = fields.Text(string='Purpose / Client Visit')

    # ── Real-Estate specific trip categorisation ──────────────────
    trip_category = fields.Selection([
        ('client_visit', 'Client Visit'),
        ('site_inspection', 'Site Inspection'),
        ('material_delivery', 'Material Delivery'),
        ('land_survey', 'Land Survey'),
        ('showroom', 'Showroom Transfer'),
        ('staff_transfer', 'Staff Transfer'),
        ('government_office', 'Government / RAJUK / DC Office'),
        ('airport_pickup', 'Airport Pickup'),
        ('vendor_visit', 'Vendor / Supplier Visit'),
        ('other', 'Other'),
    ], string='Trip Category', default='other', tracking=True)
    project_site = fields.Char(string='Project / Site Name', tracking=True)
    client_name = fields.Char(string='Client Name')
    plot_ref = fields.Char(string='Plot / Flat Reference')

    # ── Odometer ─────────────────────────────────────────────────
    odometer_start = fields.Float(string='Odometer Start (km)', digits=(10, 2))
    odometer_end = fields.Float(string='Odometer End (km)', digits=(10, 2))
    distance_km = fields.Float(string='Total Distance (km)', compute='_compute_distance',
                               store=True, digits=(10, 2))

    # ── GPS segments ─────────────────────────────────────────────
    segment_ids = fields.One2many('fleet.vehicle.trip.segment', 'trip_id', string='Journey Segments')
    gps_distance_km = fields.Float(string='GPS Distance (km)', digits=(10, 2))

    # ── Inspection & expenses ─────────────────────────────────────
    pre_inspection_ids = fields.One2many(
        'fleet.vehicle.trip.inspection', 'trip_id', string='Pre-trip Inspection',
        domain=[('inspection_type', '=', 'pre')])
    post_inspection_ids = fields.One2many(
        'fleet.vehicle.trip.inspection', 'trip_id', string='Post-trip Inspection',
        domain=[('inspection_type', '=', 'post')])
    expense_ids = fields.One2many('fleet.vehicle.trip.expense', 'trip_id', string='Expenses')
    total_expense = fields.Float(string='Total Expenses', compute='_compute_expenses',
                                 store=True, digits=(10, 2))

    # ── Speed ─────────────────────────────────────────────────────
    speed_alert = fields.Boolean(string='Speed Limit Exceeded', default=False)
    speed_log_ids = fields.One2many('fleet.vehicle.speed.log', 'trip_id', string='Speed Violation Logs')
    speed_violation_count = fields.Integer(compute='_compute_speed_violations', store=True)

    # ── Approval ──────────────────────────────────────────────────
    approved_by = fields.Many2one('res.users', string='Approved By', readonly=True)
    approved_date = fields.Datetime(string='Approved On', readonly=True)
    rejection_reason = fields.Text(string='Rejection Reason')
    cancel_reason = fields.Text(string='Cancellation Reason')

    # ── Computed ──────────────────────────────────────────────────
    duration_hours = fields.Float(string='Duration (hrs)', compute='_compute_duration', store=True)

    # ────────────────────────────────────────────────────────────
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('fleet.vehicle.trip') or 'New'
        return super().create(vals_list)

    @api.depends('odometer_start', 'odometer_end')
    def _compute_distance(self):
        for rec in self:
            rec.distance_km = max(0.0, (rec.odometer_end or 0.0) - (rec.odometer_start or 0.0))

    @api.depends('actual_start', 'actual_end')
    def _compute_duration(self):
        for rec in self:
            if rec.actual_start and rec.actual_end:
                rec.duration_hours = (rec.actual_end - rec.actual_start).total_seconds() / 3600.0
            else:
                rec.duration_hours = 0.0

    @api.depends('expense_ids.amount')
    def _compute_expenses(self):
        for rec in self:
            rec.total_expense = sum(rec.expense_ids.mapped('amount'))

    @api.depends('speed_log_ids')
    def _compute_speed_violations(self):
        for rec in self:
            rec.speed_violation_count = len(rec.speed_log_ids)

    # ── Overlap check ─────────────────────────────────────────────
    @api.constrains('vehicle_id', 'date_start', 'date_end', 'state')
    def _check_vehicle_overlap(self):
        for rec in self:
            if rec.state in ('cancelled', 'rejected', 'completed'):
                continue
            conflict = self.search([
                ('id', '!=', rec.id),
                ('vehicle_id', '=', rec.vehicle_id.id),
                ('state', 'not in', ('cancelled', 'rejected', 'completed')),
                ('date_start', '<', rec.date_end),
                ('date_end', '>', rec.date_start),
            ], limit=1)
            if conflict:
                raise ValidationError(_(
                    'Vehicle "%s" is already booked (%s by %s) during the selected period.'
                ) % (rec.vehicle_id.display_name, conflict.name, conflict.employee_id.name))

    @api.constrains('date_start', 'date_end')
    def _check_dates(self):
        for rec in self:
            if rec.date_end <= rec.date_start:
                raise ValidationError(_('Expected return must be after departure.'))

    # ── State transitions ─────────────────────────────────────────
    def action_confirm(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_('Only draft trips can be confirmed.'))
            rec.state = 'confirmed'

    def action_approve(self):
        for rec in self:
            if rec.state != 'confirmed':
                raise UserError(_('Only confirmed trips can be approved.'))
            rec.write({'state': 'approved', 'approved_by': self.env.uid,
                       'approved_date': fields.Datetime.now()})
            rec._notify_requester('Trip Approved ✅',
                f'Your booking {rec.name} for {rec.vehicle_id.display_name} has been approved.',
                'fleet_approved')

    def action_reject(self, reason=''):
        for rec in self:
            if rec.state != 'confirmed':
                raise UserError(_('Only confirmed trips can be rejected.'))
            rec.write({'state': 'rejected', 'rejection_reason': reason})
            rec._notify_requester('Trip Rejected ❌',
                f'Your booking {rec.name} was rejected. Reason: {reason or "No reason given"}',
                'fleet_rejected')

    def action_start(self):
        for rec in self:
            if rec.state != 'approved':
                raise UserError(_('Trip must be approved before starting.'))
            odometer = self.env['fleet.vehicle.odometer'].search(
                [('vehicle_id', '=', rec.vehicle_id.id)], order='date desc, id desc', limit=1)
            rec.write({'state': 'in_progress', 'actual_start': fields.Datetime.now(),
                       'odometer_start': odometer.value if odometer else 0.0})
            rec._notify_managers('Trip Started 🚗',
                f'{rec.employee_id.name} started {rec.name} in {rec.vehicle_id.display_name}.',
                'fleet_started')

    def action_complete(self):
        for rec in self:
            if rec.state != 'in_progress':
                raise UserError(_('Only in-progress trips can be completed.'))
            if rec.odometer_end and rec.odometer_end > rec.odometer_start:
                self.env['fleet.vehicle.odometer'].create({
                    'vehicle_id': rec.vehicle_id.id,
                    'value': rec.odometer_end,
                    'date': fields.Date.today(),
                    'driver_id': rec.driver_id.address_id.id if rec.driver_id and rec.driver_id.address_id else False,
                })
            rec.write({'state': 'completed', 'actual_end': fields.Datetime.now()})
            rec._notify_managers('Trip Completed ✔️',
                f'{rec.employee_id.name} completed {rec.name}. Distance: {rec.distance_km:.1f} km.',
                'fleet_completed')

    def action_cancel(self, reason=''):
        for rec in self:
            if rec.state == 'completed':
                raise UserError(_('Completed trips cannot be cancelled.'))
            rec.write({'state': 'cancelled', 'cancel_reason': reason})

    def action_reset_draft(self):
        for rec in self:
            if rec.state not in ('cancelled', 'rejected'):
                raise UserError(_('Only cancelled or rejected trips can be reset.'))
            rec.state = 'draft'

    # ── Push helpers ──────────────────────────────────────────────
    def _notify_requester(self, title, body, notif_type):
        self.ensure_one()
        if not self.user_id:
            return
        try:
            self.env['mail.thread'].sudo()._send_fcm_notification(
                self.user_id.partner_id.ids,
                fcm_payload={'notification': {'title': title, 'body': body},
                             'data': {'type': notif_type, 'trip_id': str(self.id), 'trip_name': self.name}})
        except Exception:
            pass

    def _notify_driver(self, title, body, notif_type):
        self.ensure_one()
        driver_user = self.driver_user_id or self.user_id
        if not driver_user:
            return
        try:
            self.env['mail.thread'].sudo()._send_fcm_notification(
                driver_user.partner_id.ids,
                fcm_payload={'notification': {'title': title, 'body': body},
                             'data': {'type': notif_type, 'trip_id': str(self.id)}})
        except Exception:
            pass

    def _notify_managers(self, title, body, notif_type):
        try:
            # Prefer the vehicle's fleet manager; fallback to system admins
            mgr_ids = []
            if self.vehicle_id and self.vehicle_id.manager_id:
                mgr_ids = [self.vehicle_id.manager_id.partner_id.id]
            if not mgr_ids:
                mgrs = self.env['res.users'].search([
                    ('group_ids', 'in', self.env.ref('base.group_system').id),
                    ('active', '=', True),
                ])
                mgr_ids = mgrs.mapped('partner_id').ids
            if mgr_ids:
                self.env['mail.thread'].sudo()._send_fcm_notification(
                    mgr_ids,
                    fcm_payload={'notification': {'title': title, 'body': body},
                                 'data': {'type': notif_type, 'trip_id': str(self.id)}})
        except Exception:
            pass


# ─────────────────────────────────────────────────────────────────────────────
class FleetVehicleTripSegment(models.Model):
    _name = 'fleet.vehicle.trip.segment'
    _description = 'Trip Segment (GPS Leg)'
    _order = 'sequence, id'

    trip_id = fields.Many2one('fleet.vehicle.trip', required=True, ondelete='cascade')
    sequence = fields.Integer(default=1)
    name = fields.Char(required=True)

    start_lat = fields.Float(digits=(10, 7))
    start_lon = fields.Float(digits=(10, 7))
    start_address = fields.Char()
    start_time = fields.Datetime()

    end_lat = fields.Float(digits=(10, 7))
    end_lon = fields.Float(digits=(10, 7))
    end_address = fields.Char()
    end_time = fields.Datetime()

    distance_km = fields.Float(digits=(10, 3))
    max_speed_kmh = fields.Float(digits=(6, 1))
    avg_speed_kmh = fields.Float(digits=(6, 1))
    speed_exceeded = fields.Boolean(default=False)
    gps_trace = fields.Text()
    notes = fields.Char()

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        cfg = self.env['messenger.config'].search([], limit=1)
        threshold = (cfg.fleet_speed_limit_kmh if cfg else _SPEED_ALERT_DEFAULT) or _SPEED_ALERT_DEFAULT
        for rec in records:
            if rec.max_speed_kmh and rec.max_speed_kmh > threshold:
                rec.speed_exceeded = True
                rec.trip_id.speed_alert = True
        return records

    def write(self, vals):
        res = super().write(vals)
        if 'max_speed_kmh' in vals:
            cfg = self.env['messenger.config'].search([], limit=1)
            threshold = (cfg.fleet_speed_limit_kmh if cfg else _SPEED_ALERT_DEFAULT) or _SPEED_ALERT_DEFAULT
            for rec in self:
                if rec.max_speed_kmh > threshold:
                    rec.speed_exceeded = True
                    rec.trip_id.speed_alert = True
        return res


# ─────────────────────────────────────────────────────────────────────────────
class FleetVehicleSpeedLog(models.Model):
    """
    Real-time speed violation log.
    Every time the mobile app detects the driver exceeding the limit,
    it posts here. Managers see a full audit trail per driver/vehicle.
    """
    _name = 'fleet.vehicle.speed.log'
    _description = 'Fleet Speed Violation Log'
    _order = 'timestamp desc'

    trip_id = fields.Many2one('fleet.vehicle.trip', string='Trip',
                               required=True, ondelete='cascade', index=True)
    vehicle_id = fields.Many2one('fleet.vehicle', related='trip_id.vehicle_id',
                                  store=True, index=True)
    driver_id = fields.Many2one('hr.employee', related='trip_id.driver_id', store=True)
    employee_id = fields.Many2one('hr.employee', related='trip_id.employee_id', store=True)

    timestamp = fields.Datetime(string='Time', required=True, default=fields.Datetime.now)
    speed_kmh = fields.Float(string='Recorded Speed (km/h)', required=True, digits=(6, 1))
    limit_kmh = fields.Float(string='Speed Limit (km/h)', required=True, digits=(6, 1))
    excess_kmh = fields.Float(string='Excess (km/h)', compute='_compute_excess', store=True, digits=(6, 1))

    lat = fields.Float(string='Latitude', digits=(10, 7))
    lon = fields.Float(string='Longitude', digits=(10, 7))
    address = fields.Char(string='Location')

    driver_notified = fields.Boolean(string='Driver Notified', default=False)
    manager_notified = fields.Boolean(string='Manager Notified', default=False)

    severity = fields.Selection([
        ('low', 'Low (<10 km/h over)'),
        ('medium', 'Medium (10-30 km/h over)'),
        ('high', 'High (>30 km/h over)'),
    ], compute='_compute_severity', store=True)

    @api.depends('speed_kmh', 'limit_kmh')
    def _compute_excess(self):
        for rec in self:
            rec.excess_kmh = max(0.0, (rec.speed_kmh or 0) - (rec.limit_kmh or 0))

    @api.depends('excess_kmh')
    def _compute_severity(self):
        for rec in self:
            if rec.excess_kmh < 10:
                rec.severity = 'low'
            elif rec.excess_kmh < 30:
                rec.severity = 'medium'
            else:
                rec.severity = 'high'

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            # Flag trip
            rec.trip_id.speed_alert = True

            excess = rec.speed_kmh - rec.limit_kmh
            driver_name = (rec.driver_id.name or rec.employee_id.name or 'Driver')
            vehicle_name = rec.vehicle_id.display_name

            # Notify driver
            try:
                rec.trip_id._notify_driver(
                    '⚠️ Speed Alert',
                    f'You are driving at {rec.speed_kmh:.0f} km/h. Speed limit is {rec.limit_kmh:.0f} km/h. Please slow down.',
                    'fleet_speed_warning_driver',
                )
                rec.driver_notified = True
            except Exception:
                pass

            # Notify manager only for medium/high severity
            if rec.severity in ('medium', 'high'):
                try:
                    rec.trip_id._notify_managers(
                        f'🚨 Speed Violation — {vehicle_name}',
                        f'{driver_name} drove at {rec.speed_kmh:.0f} km/h (+{excess:.0f} over limit) on trip {rec.trip_id.name}.',
                        'fleet_speed_warning_manager',
                    )
                    rec.manager_notified = True
                except Exception:
                    pass

        return records


# ─────────────────────────────────────────────────────────────────────────────
class FleetVehicleTripInspection(models.Model):
    _name = 'fleet.vehicle.trip.inspection'
    _description = 'Trip Vehicle Inspection'
    _order = 'sequence, id'

    trip_id = fields.Many2one('fleet.vehicle.trip', required=True, ondelete='cascade')
    inspection_type = fields.Selection([
        ('pre', 'Pre-trip'), ('post', 'Post-trip')], required=True, default='pre')
    sequence = fields.Integer(default=10)
    item = fields.Char(required=True)
    ok = fields.Boolean(default=False)
    notes = fields.Char()
    checked_by = fields.Many2one('res.users', readonly=True)
    checked_at = fields.Datetime(readonly=True)

    def action_check(self):
        self.write({'ok': True, 'checked_by': self.env.uid, 'checked_at': fields.Datetime.now()})

    def action_uncheck(self):
        self.write({'ok': False, 'checked_by': False, 'checked_at': False})


# ─────────────────────────────────────────────────────────────────────────────
class FleetVehicleTripExpense(models.Model):
    _name = 'fleet.vehicle.trip.expense'
    _description = 'Trip Expense'
    _order = 'date, id'

    trip_id = fields.Many2one('fleet.vehicle.trip', required=True, ondelete='cascade')
    date = fields.Date(required=True, default=fields.Date.today)
    category = fields.Selection([
        ('fuel', 'Fuel'), ('toll', 'Toll'), ('parking', 'Parking'),
        ('maintenance', 'Maintenance'), ('other', 'Other'),
    ], required=True, default='fuel')
    amount = fields.Float(digits=(10, 2), required=True)
    currency_id = fields.Many2one('res.currency',
                                   related='trip_id.employee_id.company_id.currency_id')
    note = fields.Char()
    receipt_image = fields.Binary()
    logged_by = fields.Many2one('res.users', default=lambda self: self.env.uid)
