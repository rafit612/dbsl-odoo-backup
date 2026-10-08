# -*- coding: utf-8 -*-
"""Attendance additions for the mobile backend.

GPS field names vary by what else is installed, so nothing here hardcodes them
outside of `_kormi_gps_fields`, which probes the registry once.
"""
import logging
from collections import defaultdict

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

# Field-name candidates seen across core Odoo and our biometric suites, in the
# order we prefer them. Probed against fields_get(), never assumed present.
_GPS_IN_LAT = ('in_latitude', 'check_in_latitude', 'checkin_latitude', 'latitude')
_GPS_IN_LON = ('in_longitude', 'check_in_longitude', 'checkin_longitude', 'longitude')
_GPS_OUT_LAT = ('out_latitude', 'check_out_latitude', 'checkout_latitude')
_GPS_OUT_LON = ('out_longitude', 'check_out_longitude', 'checkout_longitude')

# Punch logs of the biometric suites (detected at runtime, never depended on).
_PUNCH_MODELS = (
    ('zk.machine.attendance', 'ZKTeco'),
    ('hikvision.machine.attendance', 'Hikvision'),
)
# A device punch belongs to the check-in or check-out it is this close to.
_PUNCH_MATCH_SECONDS = 300
# Odoo's in_mode / out_mode values (the suites store the same words as text).
_MODE_LABELS = {
    'kiosk': 'Kiosk',
    'systray': 'Web browser',
    'manual': 'Manual entry',
    'technical': 'Automatic check-out',
    'auto_check_out': 'Automatic check-out',
}

_GPS_STATES = [
    ('ok', 'Recorded'),
    ('unavailable', 'No GPS fix'),
    ('denied', 'Permission denied'),
    ('off', 'Location turned off'),
]


class HrAttendance(models.Model):
    _inherit = 'hr.attendance'

    kormi_source = fields.Selection(
        [('mobile', 'Kormi Mobile App'),
         ('mobile_offline', 'Kormi Mobile App (recorded offline)'),
         ('portal_edit', 'Edited via Kormi Portal')],
        string='Kormi Origin', readonly=True, index=True,
        help='Set when this record was created or changed through the mobile '
             'backend. Empty for everything else.')
    # ── Offline punches ─────────────────────────────────────────────────────
    # Tapped in the app without internet, sent when it reconnected. The punch
    # time is the PHONE's time at the tap; these fields make that visible so a
    # manager can tell an offline punch from a live one at a glance.
    kormi_in_offline = fields.Boolean('Check-in Recorded Offline', readonly=True, copy=False)
    kormi_out_offline = fields.Boolean('Check-out Recorded Offline', readonly=True, copy=False)
    kormi_offline = fields.Boolean('Offline Punch', compute='_compute_kormi_offline',
                                   store=True, index=True)
    kormi_in_synced_at = fields.Datetime('Check-in Reached Server', readonly=True, copy=False)
    kormi_out_synced_at = fields.Datetime('Check-out Reached Server', readonly=True, copy=False)
    kormi_in_gps = fields.Selection(_GPS_STATES, 'Check-in Location', readonly=True, copy=False)
    kormi_out_gps = fields.Selection(_GPS_STATES, 'Check-out Location', readonly=True, copy=False)
    kormi_in_ref = fields.Char(readonly=True, copy=False, index=True,
                               help='Phone-side id of the offline check-in (no duplicates on retry).')
    kormi_out_ref = fields.Char(readonly=True, copy=False, index=True,
                                help='Phone-side id of the offline check-out.')
    kormi_offline_note = fields.Char('Offline Note', readonly=True, copy=False)
    kormi_in_maps_url = fields.Char(compute='_compute_kormi_maps_urls')
    kormi_out_maps_url = fields.Char(compute='_compute_kormi_maps_urls')
    # Where each punch came from, in words, for the app's attendance details:
    # "ZKTeco device · Gate 1", "Kormi app", "Web browser · Chrome", "Automatic
    # check-out". Not stored — derived from the suites' punch logs, Odoo's
    # in_mode/in_browser and the Kormi origin, so nothing needs migrating.
    kormi_in_source = fields.Char('Check-in Source (Kormi)', compute='_compute_kormi_sources',
                                  compute_sudo=True)
    kormi_out_source = fields.Char('Check-out Source (Kormi)', compute='_compute_kormi_sources',
                                   compute_sudo=True)

    @api.depends('kormi_in_offline', 'kormi_out_offline')
    def _compute_kormi_offline(self):
        for rec in self:
            rec.kormi_offline = rec.kormi_in_offline or rec.kormi_out_offline

    @api.model
    def _kormi_gps_fields(self):
        """Resolve the GPS field names actually present on this database."""
        available = set(self.fields_get().keys())

        def pick(candidates):
            for name in candidates:
                if name in available:
                    return name
            return None

        return {
            'in_lat': pick(_GPS_IN_LAT),
            'in_lon': pick(_GPS_IN_LON),
            'out_lat': pick(_GPS_OUT_LAT),
            'out_lon': pick(_GPS_OUT_LON),
        }

    def _kormi_coords(self):
        """Return (in_lat, in_lon, out_lat, out_lon) for this record, or Nones."""
        self.ensure_one()
        f = self._kormi_gps_fields()

        def get(key):
            name = f.get(key)
            if not name:
                return None
            val = self[name]
            return float(val) if val else None

        return get('in_lat'), get('in_lon'), get('out_lat'), get('out_lon')

    def _kormi_device_punches(self):
        """{attendance id: [(punching_time, vendor, device name)]} from the
        ZKTeco / Hikvision suites' punch logs, whichever are installed. Read
        under sudo: those logs are closed to everyone but the suites' groups."""
        ids = [i for i in self.ids if isinstance(i, int)]
        punches = defaultdict(list)
        for model, vendor in _PUNCH_MODELS:
            if not ids or model not in self.env:
                continue
            Punch = self.env[model].sudo()
            if 'hr_attendance_id' not in Punch._fields or 'punching_time' not in Punch._fields:
                continue
            with_device = 'device_id' in Punch._fields
            for row in Punch.search_read(
                    [('hr_attendance_id', 'in', ids)],
                    ['hr_attendance_id', 'punching_time'] + (['device_id'] if with_device else [])):
                device = row.get('device_id')
                punches[row['hr_attendance_id'][0]].append(
                    (row['punching_time'], vendor, device[1] if device else None))
        return punches

    def _kormi_source_label(self, side, punches):
        when = self.check_in if side == 'in' else self.check_out
        if not when:
            return False
        near = [(abs((time - when).total_seconds()), vendor, device)
                for time, vendor, device in punches.get(self.id, []) if time]
        near = [item for item in near if item[0] <= _PUNCH_MATCH_SECONDS]
        if near:
            _, vendor, device = min(near, key=lambda item: item[0])
            return '%s device · %s' % (vendor, device) if device else '%s device' % vendor

        def value(name):
            return self[name] if name in self._fields else False

        mode = value('%s_mode' % side) or ''
        browser = value('%s_browser' % side) or ''
        if value('kormi_%s_offline' % side):
            return 'Kormi app (offline)'
        if self.kormi_source in ('mobile', 'mobile_offline') or 'dart' in browser.lower():
            return 'Kormi app'
        if mode in _MODE_LABELS:
            label = _MODE_LABELS[mode]
            return '%s · %s' % (label, browser) if mode == 'systray' and browser else label
        if mode:
            return mode.replace('_', ' ').capitalize()
        if browser:
            return 'Web browser · %s' % browser
        if self.kormi_source == 'portal_edit':
            return 'Edited in Kormi'
        return 'Manual entry'

    def _compute_kormi_sources(self):
        punches = self._kormi_device_punches()
        for rec in self:
            rec.kormi_in_source = rec._kormi_source_label('in', punches)
            rec.kormi_out_source = rec._kormi_source_label('out', punches)

    def _compute_kormi_maps_urls(self):
        for rec in self:
            in_lat, in_lon, out_lat, out_lon = rec._kormi_coords()
            rec.kormi_in_maps_url = (
                'https://www.google.com/maps?q=%s,%s' % (in_lat, in_lon)
                if in_lat and in_lon else False)
            rec.kormi_out_maps_url = (
                'https://www.google.com/maps?q=%s,%s' % (out_lat, out_lon)
                if out_lat and out_lon else False)
