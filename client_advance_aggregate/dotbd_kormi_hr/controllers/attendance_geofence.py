# -*- coding: utf-8 -*-
"""Internal users' check-in/out obeys the Kormi geofence too.

Odoo's own `/hr_attendance/systray_check_in_out` (used by the mobile app's
internal path and by the web check-in button) receives the phone's
coordinates even when the company has device tracking off — Odoo only drops
them later. The fence is checked here, before anything is recorded, with
the same rule as the portal check-in (`hr.employee._kormi_geofence_check`).
Kiosk, manual and device punches never pass through this route.
"""
from odoo import http
from odoo.exceptions import UserError
from odoo.http import request

from odoo.addons.hr_attendance.controllers.main import HrAttendance

from .auth import _remote_ip


def _coordinate(value):
    try:
        return None if value in (False, None, '') else float(value)
    except (TypeError, ValueError):
        return None


class KormiGeofencedAttendance(HrAttendance):

    @http.route()
    def systray_attendance(self, latitude=False, longitude=False, *args, **kwargs):
        employee = request.env.user.employee_id
        if employee:
            allowed, payload = employee.sudo()._kormi_geofence_check(
                _coordinate(latitude), _coordinate(longitude), _remote_ip())
            if not allowed:
                raise UserError(employee._kormi_geofence_message(payload))
        return super().systray_attendance(latitude, longitude, *args, **kwargs)
