# -*- coding: utf-8 -*-
"""Attendance map: fences + check-in/out points, scoped like the team board.

Portal users see what their grant scopes (own, or their team with a team
grant); internal users see their own points, or — with `team` — the people
whose attendance their Odoo rights let them read (attendance rows read with
their own rights, so record rules still decide).
"""
from datetime import datetime, time, timedelta

from odoo import fields, http
from odoo.exceptions import AccessError
from odoo.http import request

from ._compat import JSON, ok, err
from .workforce import employee_scope

MAX_POINTS = 500


def _day(value, default):
    try:
        return fields.Date.to_date(value) if value else default
    except (TypeError, ValueError):
        return default


def _nearest(employee, cfg, lat, lon):
    """(inside, distance_m, site_name) against this employee's fences."""
    if lat is None or lon is None:
        return None, None, None
    sites = employee._kormi_allowed_sites().filtered('has_location')
    best = None
    for site in sites:
        metres = cfg.haversine_distance(lat, lon, site.latitude, site.longitude)
        if best is None or metres < best[0]:
            best = (metres, site)
    if best is None:
        return None, None, None
    metres, site = best
    return metres <= site.radius, round(metres, 1), site.name


def _maps(lat, lon):
    return ('https://www.google.com/maps?q=%s,%s' % (lat, lon)
            if lat is not None and lon is not None else None)


class KormiGeoController(http.Controller):

    @http.route('/kormi/api/v1/geo/overview', type=JSON, auth='user')
    def overview(self, date_from=None, date_to=None, team=False, **kw):
        env = request.env
        try:
            employees, portal = employee_scope(team is True)
        except AccessError:
            return err('access_denied', 'You do not have access to these locations.')
        today = fields.Date.context_today(env.user)
        start = _day(date_from, today)
        end = _day(date_to, today)
        if end < start or (end - start).days > 92:
            return err('bad_range', 'Choose a range of up to three months.')
        Att = env['hr.attendance'].sudo() if portal else env['hr.attendance']
        rows = Att.search([
            ('employee_id', 'in', employees.ids),
            ('check_in', '>=', datetime.combine(start, time.min)),
            ('check_in', '<', datetime.combine(end + timedelta(days=1), time.min)),
        ], order='check_in desc', limit=MAX_POINTS)
        cfg = env['kormi.config'].get_singleton()
        has_ip = 'in_ip_address' in Att._fields
        points = []
        for rec in rows:
            employee = rec.employee_id.sudo()
            in_lat, in_lon, out_lat, out_lon = rec._kormi_coords()
            in_ok, in_m, in_site = _nearest(employee, cfg, in_lat, in_lon)
            out_ok, out_m, out_site = _nearest(employee, cfg, out_lat, out_lon)
            points.append({
                'attendance_id': rec.id,
                'employee_id': employee.id,
                'employee_name': employee.name,
                'check_in': str(rec.check_in) if rec.check_in else None,
                'check_out': str(rec.check_out) if rec.check_out else None,
                'source': rec.kormi_source or '',
                'in': {'lat': in_lat, 'lon': in_lon, 'maps_url': _maps(in_lat, in_lon),
                       'ip': (rec.in_ip_address or None) if has_ip else None,
                       'inside': in_ok, 'distance_m': in_m, 'site': in_site},
                'out': {'lat': out_lat, 'lon': out_lon, 'maps_url': _maps(out_lat, out_lon),
                        'ip': (rec.out_ip_address or None) if has_ip else None,
                        'inside': out_ok, 'distance_m': out_m, 'site': out_site},
            })
        # Fence geometry is setup data, not personal data, and only the fences
        # that apply to the people already in scope are returned — read it
        # with sudo (portal users and non-HR officers have no kormi.site ACL).
        fences = env['kormi.site'].sudo().browse()
        for employee in employees.sudo():
            fences |= employee._kormi_allowed_sites()
        grant = env['kormi.access.grant'].sudo()._resolve_for_user(env.uid)
        if portal:
            can_edit = bool(grant and grant.can_edit_attendance)
        else:
            can_edit = env['hr.attendance'].has_access('write')
        return ok({
            'date_from': str(start), 'date_to': str(end),
            'team': team is True,
            'enforced': bool(cfg.geofence_enabled),
            'fences': [{'id': s.id, 'name': s.name, 'lat': s.latitude, 'lon': s.longitude,
                        'radius': s.radius, 'global': s.is_global}
                       for s in fences.filtered('has_location')],
            'points': points,
            'truncated': len(rows) == MAX_POINTS,
            'can_edit': can_edit,
        })
