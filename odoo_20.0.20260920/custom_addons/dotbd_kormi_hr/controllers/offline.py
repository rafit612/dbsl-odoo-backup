# -*- coding: utf-8 -*-
"""Offline check-in / check-out: punches tapped without internet, sent later.

The app asks first, keeps the phone time of the tap, the GPS fix if it got
one (or why not), and a phone-side reference, then sends the queue here when
it reconnects. Each punch is stored at the TAPPED time and visibly marked
(kormi_in_offline / kormi_out_offline, the time it reached the server, the
location state and a note), so a manager can tell it from a live punch.

Still refused: a time in the future or older than the configured limit, a
check-in while already checked in, a check-out with nothing open before it,
anything Odoo's own overlap rules reject, a mocked location when the company
blocks those, and offline punches when the company switched them off.
"""
import logging
from datetime import datetime, timedelta

import pytz

from odoo import fields, http
from odoo.exceptions import UserError, ValidationError
from odoo.http import request

from ._compat import JSON, ok, err

_logger = logging.getLogger(__name__)

_GPS_LABEL = {
    'unavailable': 'no GPS fix',
    'denied': 'location permission denied',
    'off': 'location turned off',
}


def _remote_ip():
    try:
        return request.httprequest.remote_addr
    except Exception:  # pragma: no cover
        return None


def _parse_utc(raw):
    """'YYYY-MM-DD HH:MM:SS' (UTC) or ISO 8601 with offset -> naive UTC."""
    if not raw:
        return None
    text = str(raw).strip().replace('Z', '+00:00')
    try:
        value = datetime.fromisoformat(text)
    except ValueError:
        return None
    if value.tzinfo:
        value = value.astimezone(pytz.utc).replace(tzinfo=None)
    return value.replace(microsecond=0)


def _coord(raw, lo, hi):
    if raw in (None, ''):
        return None
    value = float(raw)
    return value if lo <= value <= hi else None


class KormiOfflineController(http.Controller):

    def _caller_employee(self):
        """(employee, grant) for the caller: internal users as their own
        employee, portal users through a grant that allows mobile check-in."""
        user = request.env.user
        grant = request.env['kormi.access.grant'].sudo()._resolve_for_user(user.id)
        if grant:
            return (grant.employee_id if grant.can_checkin_mobile else None), grant
        if not user.share:
            return user.sudo().employee_id, grant
        return None, grant

    @http.route('/kormi/api/v1/attendance/offline_sync', type=JSON, auth='user',
                methods=['POST'])
    def offline_sync(self, punches=None, **kw):
        cfg = request.env['kormi.config'].get_singleton()
        emp, grant = self._caller_employee()
        if not emp:
            return err('no_employee', 'No employee with mobile check-in is linked to this account.')
        if not cfg.mobile_checkin_enabled:
            return err('checkin_disabled', 'Mobile check-in is turned off for this company.')
        if not cfg.offline_punch_enabled:
            return err('offline_disabled',
                       'Offline check-in is turned off for this company. '
                       'Please check in again now that you are online.')
        items = [p for p in (punches or []) if isinstance(p, dict)][:50]
        # Oldest first, so a check-in and its check-out apply in order.
        items.sort(key=lambda p: str(p.get('device_time') or ''))
        return ok({'results': [self._apply(emp, grant, cfg, p) for p in items]})

    def _apply(self, emp, grant, cfg, p):
        Att = request.env['hr.attendance'].sudo()
        Audit = request.env['kormi.audit.log']
        ip = _remote_ip()
        ref = str(p.get('client_ref') or '')[:64]
        action = p.get('action')
        result = {'client_ref': ref, 'action': action}

        def refuse(message, audit_note=None):
            Audit._record('attendance.offline', outcome='refused', employee=emp,
                          note='%s — %s' % (action, audit_note or message), ip=ip)
            return dict(result, status='refused', message=message)

        if not ref or action not in ('check_in', 'check_out'):
            return dict(result, status='refused', message='This offline punch was malformed.')
        done = Att.search(['|', ('kormi_in_ref', '=', ref), ('kormi_out_ref', '=', ref)], limit=1)
        if done:
            return dict(result, status='duplicate', attendance_id=done.id,
                        message='Already recorded.')
        if 'kormi_checkin_blocked' in emp._fields and emp.sudo().kormi_checkin_blocked:
            return refuse('Mobile check-in is blocked for you. Please contact HR.')

        when = _parse_utc(p.get('device_time'))
        now = fields.Datetime.now()
        if not when:
            return refuse('The time of this punch could not be read.')
        if when > now + timedelta(minutes=5):
            return refuse('Your phone clock is ahead of the server, so this punch was not '
                          'recorded. Correct the phone time and check in again.')
        max_hours = cfg.offline_punch_max_hours or 72
        if when < now - timedelta(hours=max_hours):
            return refuse('This offline punch is older than %d hours and was not recorded. '
                          'Ask HR to add it.' % max_hours)
        if p.get('is_mocked') and cfg.block_mock_location:
            return refuse('Your device reported a simulated location.', 'mock location')

        try:
            lat = _coord(p.get('latitude'), -90, 90)
            lon = _coord(p.get('longitude'), -180, 180)
        except (TypeError, ValueError):
            lat = lon = None
        gps = p.get('gps') if p.get('gps') in ('ok', 'unavailable', 'denied', 'off') else None
        if lat is None or lon is None:
            lat = lon = None
            gps = gps if gps and gps != 'ok' else 'unavailable'
        else:
            gps = 'ok'

        tz = pytz.timezone(emp.tz or 'UTC') if (emp.tz or 'UTC') in pytz.all_timezones_set else pytz.utc

        def local(dt):
            return pytz.utc.localize(dt).astimezone(tz).strftime('%d %b %H:%M')

        label = 'Check-in' if action == 'check_in' else 'Check-out'
        parts = ['%s recorded offline at %s (phone time), reached the server at %s' % (
            label, local(when), local(now))]
        if gps != 'ok':
            parts.append(_GPS_LABEL[gps])
        extra = grant.site_ids if (grant and grant.require_geofence) else None
        force = bool(grant and grant.require_geofence)
        allowed, fence = emp.sudo()._kormi_geofence_check(lat, lon, ip, extra_sites=extra, force=force)
        if not allowed:
            # It already happened offline; record it and say so rather than lose it.
            parts.append('geofence: %s' % emp.sudo()._kormi_geofence_message(fence))
        note = '; '.join(parts)

        gps_fields = Att._kormi_gps_fields()
        openrec = Att.search([('employee_id', '=', emp.id), ('check_out', '=', False)],
                             order='check_in desc', limit=1)
        try:
            with request.env.cr.savepoint():
                if action == 'check_in':
                    if openrec:
                        return refuse('You were already checked in at %s, so this offline '
                                      'check-in was not recorded.' % local(openrec.check_in))
                    vals = {'employee_id': emp.id, 'check_in': when,
                            'kormi_source': 'mobile_offline', 'kormi_in_offline': True,
                            'kormi_in_synced_at': now, 'kormi_in_gps': gps,
                            'kormi_in_ref': ref, 'kormi_offline_note': note}
                    if lat is not None and gps_fields.get('in_lat'):
                        vals[gps_fields['in_lat']] = lat
                        vals[gps_fields['in_lon']] = lon
                    rec = Att.create(vals)
                else:
                    if not openrec or openrec.check_in >= when:
                        return refuse('There was no open check-in before this time, so this '
                                      'offline check-out was not recorded.')
                    vals = {'check_out': when, 'kormi_out_offline': True,
                            'kormi_out_synced_at': now, 'kormi_out_gps': gps,
                            'kormi_out_ref': ref,
                            'kormi_offline_note': '; '.join(
                                x for x in (openrec.kormi_offline_note, note) if x)}
                    if lat is not None and gps_fields.get('out_lat'):
                        vals[gps_fields['out_lat']] = lat
                        vals[gps_fields['out_lon']] = lon
                    openrec.write(vals)
                    rec = openrec
                if cfg.offline_punch_review and 'dotbd_needs_review' in Att._fields:
                    rec.with_context(dotbd_reviewing=True).write({
                        'dotbd_needs_review': True, 'dotbd_review_state': 'pending',
                        'dotbd_flag_note': note[:250]})
        except (ValidationError, UserError) as exc:
            return refuse(str(exc.args[0] if exc.args else exc)[:300])
        except Exception as exc:  # pragma: no cover - defensive
            _logger.exception('kormi: offline punch failed for emp %s', emp.id)
            Audit._record('attendance.offline', outcome='error', employee=emp,
                          note=str(exc)[:200], ip=ip)
            return dict(result, status='error', message='The server could not record this punch.')

        Audit._record('attendance.offline', outcome='applied', employee=emp, record=rec,
                      note=note, ip=ip, latitude=lat, longitude=lon)
        return dict(result, status='applied', attendance_id=rec.id,
                    time=fields.Datetime.to_string(when), message=note)
