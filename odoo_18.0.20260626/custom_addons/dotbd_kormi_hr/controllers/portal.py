# -*- coding: utf-8 -*-
"""Plane B — endpoints for portal users.

Every route here MUST carry @requires_grant. The test suite walks the routing
map and fails if one does not, so forgetting the decorator breaks the build
rather than opening a hole.

`sudo()` appears throughout. That is the point: portal users have no ACL on HR
models, so the grant check *is* the access control. It happens in the decorator,
before the body runs, and the resolved grant arrives as request.kormi_grant.
"""
import logging

from odoo import http, fields
from odoo.http import request

from ._compat import JSON, ok, err, requires_grant

_logger = logging.getLogger(__name__)


def _remote_ip():
    try:
        return request.httprequest.remote_addr
    except Exception:
        return None


def _leave_type_field():
    return 'holiday_status_id' if 'holiday_status_id' in request.env['hr.leave']._fields else 'work_entry_type_id'


def _att_payload(rec):
    in_lat, in_lon, out_lat, out_lon = rec._kormi_coords()
    return {
        'id': rec.id,
        'employee_id': rec.employee_id.id,
        'employee_name': rec.employee_id.name,
        'check_in': str(rec.check_in) if rec.check_in else None,
        'check_out': str(rec.check_out) if rec.check_out else None,
        'worked_hours': round(rec.worked_hours or 0.0, 2),
        'check_in_lat': in_lat, 'check_in_lng': in_lon,
        'check_out_lat': out_lat, 'check_out_lng': out_lon,
        'source': rec.kormi_source or None,
        'in_source': rec.kormi_in_source or None,
        'out_source': rec.kormi_out_source or None,
        'offline': bool(rec.kormi_offline),
        'offline_note': rec.kormi_offline_note or None,
    }



def _store_check_in_photo(attendance, employee, image):
    """Odoo 20's check-in photo, for a check-in from the phone: kept exactly
    as Odoo keeps it (same size limits, same field), when the company asks
    for pictures. Other versions have no such field; nothing is stored."""
    if not image or 'in_image' not in attendance._fields:
        return
    if not getattr(employee.company_id.sudo(), 'attendance_capture_check_in', False):
        return
    from odoo.addons.hr_attendance.controllers.main import HrAttendance
    from odoo.tools import BinaryBytes
    data = HrAttendance._get_validated_check_in_image_and_type(image, True)
    if data:
        attendance.sudo().in_image = BinaryBytes(data['image'])

class KormiPortalController(http.Controller):

    # ── Profile ─────────────────────────────────────────────────────────────

    @http.route('/kormi/api/v1/portal/profile', type=JSON, auth='user')
    @requires_grant()
    def profile(self):
        grant = request.kormi_grant
        emp = grant.employee_id
        return ok({
            'employee_id': emp.id,
            'name': emp.name,
            'job_title': emp.job_title or None,
            'department': emp.department_id.name or None,
            'manager': emp.parent_id.name or None,
            'work_email': emp.work_email or None,
            'work_phone': emp.work_phone or None,
            'company': emp.company_id.name or None,
            'scope_type': grant.scope_type,
            # Which own-contact fields /profile/update will accept on THIS
            # database. A portal user cannot read ir.model.fields, and 19.0
            # has no res.partner.mobile at all, so the app must not guess.
            'contact_fields': sorted(
                f for f in self._OWN_CONTACT_FIELDS
                if f in request.env['res.partner']._fields),
        })

    # ── Attendance: read ────────────────────────────────────────────────────

    @http.route('/kormi/api/v1/portal/attendance/list', type=JSON, auth='user')
    @requires_grant('can_view_attendance')
    def attendance_list(self, date_from=None, date_to=None, employee_id=None,
                        limit=100, offset=0, **kw):
        grant = request.kormi_grant
        allowed = grant._scoped_employee_ids()

        if employee_id:
            employee_id = int(employee_id)
            if employee_id not in allowed:
                return err('out_of_scope',
                           'That employee is outside your access scope.')
            targets = [employee_id]
        else:
            targets = allowed

        domain = [('employee_id', 'in', targets)]
        if date_from:
            domain.append(('check_in', '>=', date_from))
        if date_to:
            domain.append(('check_in', '<=', '%s 23:59:59' % date_to))

        Att = request.env['hr.attendance'].sudo()
        total = Att.search_count(domain)
        recs = Att.search(domain, order='check_in desc',
                          limit=min(int(limit), 500), offset=int(offset))
        return ok({
            'total': total,
            'count': len(recs),
            'records': [_att_payload(r) for r in recs],
        })

    @http.route('/kormi/api/v1/portal/attendance/detail', type=JSON, auth='user')
    @requires_grant('can_view_attendance')
    def attendance_detail(self, attendance_id=None, **kw):
        if not attendance_id:
            return err('attendance_id_required')
        grant = request.kormi_grant
        rec = request.env['hr.attendance'].sudo().browse(int(attendance_id))
        if not rec.exists():
            return err('not_found')
        if not grant._may_touch_employee(rec.employee_id.id):
            return err('out_of_scope')
        return ok(_att_payload(rec))

    @http.route('/kormi/api/v1/portal/attendance/summary', type=JSON, auth='user')
    @requires_grant('can_view_attendance')
    def attendance_summary(self, date_from=None, date_to=None, **kw):
        grant = request.kormi_grant
        domain = [('employee_id', 'in', grant._scoped_employee_ids())]
        if date_from:
            domain.append(('check_in', '>=', date_from))
        if date_to:
            domain.append(('check_in', '<=', '%s 23:59:59' % date_to))
        recs = request.env['hr.attendance'].sudo().search(domain)
        worked = sum(r.worked_hours or 0.0 for r in recs)
        return ok({
            'records': len(recs),
            'worked_hours': round(worked, 2),
            'open_records': len(recs.filtered(lambda r: not r.check_out)),
            'employees': len(recs.mapped('employee_id')),
        })

    # ── Attendance: write ───────────────────────────────────────────────────

    @http.route('/kormi/api/v1/portal/attendance/edit', type=JSON, auth='user',
                methods=['POST'])
    @requires_grant('can_edit_attendance')
    def attendance_edit(self, attendance_id=None, check_in=None, check_out=None,
                        reason=None, **kw):
        """Change an attendance record as a non-user.

        Ownership is re-derived from the grant on every call. The client's claim
        about which record it may touch is never trusted, and the whole thing is
        audited whether it succeeds or not.
        """
        ip = _remote_ip()
        grant = request.kormi_grant
        Audit = request.env['kormi.audit.log']

        if not attendance_id:
            return err('attendance_id_required')
        if check_in is None and check_out is None:
            return err('nothing_to_change')

        rec = request.env['hr.attendance'].sudo().browse(int(attendance_id))
        if not rec.exists():
            Audit._record('attendance.edit', outcome='refused',
                          note='not found: %s' % attendance_id, ip=ip)
            return err('not_found')

        if not grant._may_touch_employee(rec.employee_id.id):
            Audit._record('attendance.edit', outcome='refused',
                          employee=rec.employee_id, record=rec,
                          note='outside grant scope', ip=ip)
            return err('out_of_scope',
                       'That record belongs to someone outside your scope.')

        before = {'check_in': str(rec.check_in), 'check_out': str(rec.check_out)}
        after = dict(before)
        if check_in is not None:
            after['check_in'] = check_in
        if check_out is not None:
            after['check_out'] = check_out

        cfg = request.env['kormi.config'].get_singleton()
        if cfg.portal_edit_requires_approval:
            Audit._record('attendance.edit', outcome='proposed',
                          employee=rec.employee_id, record=rec,
                          before=before, after=after, note=reason, ip=ip)
            return ok({'status': 'proposed', 'id': rec.id,
                       'before': before, 'proposed': after},
                      message='Sent to your manager for approval.')

        vals = {}
        if check_in is not None:
            vals['check_in'] = check_in
        if check_out is not None:
            vals['check_out'] = check_out
        vals['kormi_source'] = 'portal_edit'
        try:
            rec.write(vals)
        except Exception as exc:
            Audit._record('attendance.edit', outcome='error',
                          employee=rec.employee_id, record=rec,
                          before=before, after=after,
                          note=str(exc)[:200], ip=ip)
            return err('write_failed', str(exc)[:200])

        Audit._record('attendance.edit', outcome='applied',
                      employee=rec.employee_id, record=rec,
                      before=before,
                      after={'check_in': str(rec.check_in),
                             'check_out': str(rec.check_out)},
                      note=reason, ip=ip)
        return ok({'status': 'applied', 'id': rec.id,
                   'before': before, 'after': _att_payload(rec)})

    # ── Attendance: check in / check out ────────────────────────────────────

    @http.route('/kormi/api/v1/portal/attendance/status', type=JSON, auth='user')
    @requires_grant('can_view_attendance')
    def attendance_status(self, **kw):
        """What the check-in button should say right now.

        The app must never decide this for itself: whether you are currently
        checked in is a fact about the database, and a stale client that thinks
        otherwise would create a duplicate open record.
        """
        grant = request.kormi_grant
        emp = grant.employee_id
        cfg = request.env['kormi.config'].get_singleton()
        Att = request.env['hr.attendance'].sudo()

        openrec = Att.search(
            [('employee_id', '=', emp.id), ('check_out', '=', False)],
            order='check_in desc', limit=1)

        today = fields.Date.context_today(request.env.user)
        todays = Att.search([
            ('employee_id', '=', emp.id),
            ('check_in', '>=', '%s 00:00:00' % today),
        ])
        return ok({
            'employee_id': emp.id,
            'employee_name': emp.name,
            'checked_in': bool(openrec),
            'since': str(openrec.check_in) if openrec else None,
            'open_record_id': openrec.id if openrec else None,
            'hours_today': round(sum(todays.mapped('worked_hours') or [0.0]), 2),
            'server_time': str(fields.Datetime.now()),
            'can_checkin': bool(grant.can_checkin_mobile and cfg.mobile_checkin_enabled),
            'geofence_enforced': bool(cfg.geofence_enabled or grant.require_geofence),
            'sites': [{
                'id': s.id, 'name': s.name,
                'latitude': s.latitude, 'longitude': s.longitude,
                'radius': s.radius,
            } for s in self._checkin_sites(grant, cfg) if s.has_location],
        })

    def _checkin_sites(self, grant, cfg):
        """Which sites are relevant to this user's check-in: the granted
        employee's own fences, the global ones if they use global fences,
        and — when the grant requires a geofence — the grant's own sites."""
        extra = grant.site_ids if grant.require_geofence else None
        return grant.employee_id._kormi_allowed_sites(extra)

    def _resolve_geofence(self, grant, cfg, lat, lon, ip):
        """Portal check-in fence decision. The rule itself lives on
        hr.employee (`_kormi_geofence_check`) so internal check-ins through
        Odoo's own route are judged exactly the same way."""
        extra = grant.site_ids if grant.require_geofence else None
        return grant.employee_id._kormi_geofence_check(
            lat, lon, ip, extra_sites=extra, force=grant.require_geofence)

    @http.route('/kormi/api/v1/portal/attendance/toggle', type=JSON,
                auth='user', methods=['POST'])
    @requires_grant('can_checkin_mobile')
    def attendance_toggle(self, latitude=None, longitude=None, accuracy=None,
                          is_mocked=False, device_id=None, note=None,
                          action=None, check_in_image=None, **kw):
        """Check in, or check out if already in. One endpoint, one round trip.

        Two rules that are not negotiable:

        * **The server clock decides the time.** A client timestamp is accepted
          nowhere — a phone with a wrong (or deliberately wrong) clock must not
          be able to move its own attendance, because attendance feeds payroll.
        * **A portal user acts only as their own granted employee.** There is
          no employee_id parameter. Checking someone else in is not a scope
          question, it is a different feature, and it is not this one.

        Every attempt is audited, refusals included, with the coordinates that
        were presented.
        """
        ip = _remote_ip()
        grant = request.kormi_grant
        emp = grant.employee_id
        Audit = request.env['kormi.audit.log']
        cfg = request.env['kormi.config'].get_singleton()

        device = (request.env['kormi.device'].sudo().browse(int(device_id))
                  if device_id else request.env['kormi.device'])
        if device and (not device.exists() or device.user_id.id != request.env.uid):
            device = request.env['kormi.device']

        def coord(raw, lo, hi):
            if raw in (None, ''):
                return None
            value = float(raw)
            if not lo <= value <= hi:
                raise ValueError('out of range: %s' % value)
            return value

        try:
            lat = coord(latitude, -90, 90)
            lon = coord(longitude, -180, 180)
        except (TypeError, ValueError) as exc:
            Audit._record('attendance.toggle', outcome='refused', employee=emp,
                          note='bad coordinates: %s' % str(exc)[:80], ip=ip)
            return err('bad_coordinates',
                       'Latitude and longitude were not usable numbers.')

        def audit(outcome, note_text, record=None):
            Audit._record('attendance.toggle', outcome=outcome, employee=emp,
                          record=record, note=note_text, ip=ip,
                          device=device or None,
                          latitude=lat, longitude=lon)

        if not cfg.mobile_checkin_enabled:
            audit('refused', 'mobile check-in disabled globally')
            return err('checkin_disabled',
                       'Mobile check-in is turned off for this company.')

        # A spoofed location is a security event, not a validation error: record
        # it against the employee and refuse, so the attempt survives in the log.
        if is_mocked and cfg.block_mock_location:
            audit('refused', 'mock location reported by device')
            _logger.warning('kormi: mock location refused for uid %s emp %s',
                            request.env.uid, emp.id)
            return err('mock_location',
                       'Your device reports a simulated location.')

        # Config may allow mocked fixes (a test fleet, an emulator rollout).
        # Allowed is not the same as unrecorded — carry it into the audit note.
        suspicions = ['mock location (allowed by config)'] if is_mocked else []

        allowed, fence = self._resolve_geofence(grant, cfg, lat, lon, ip)
        if not allowed:
            audit('refused', 'geofence: %s (%s m)' % (
                fence.get('error'), fence.get('distance_m')))
            return err(fence.get('error', 'outside_geofence'),
                       grant.employee_id._kormi_geofence_message(fence),
                       geofence=fence)

        Att = request.env['hr.attendance'].sudo()
        openrec = Att.search(
            [('employee_id', '=', emp.id), ('check_out', '=', False)],
            order='check_in desc', limit=1)

        # The caller may state what it believes it is doing. If the server
        # disagrees, the server wins and says so — that beats silently doing
        # the opposite of what the user tapped.
        if action in ('in', 'out'):
            expected_open = action == 'out'
            if bool(openrec) != expected_open:
                audit('refused', 'client asked to check %s while %s' % (
                    action, 'open' if openrec else 'closed'))
                return err(
                    'state_mismatch',
                    'You are already checked %s.' % ('in' if openrec else 'out'),
                    checked_in=bool(openrec))

        gps = Att._kormi_gps_fields()
        now = fields.Datetime.now()

        try:
            if openrec:
                vals = {'check_out': now, 'kormi_source': 'mobile'}
                if lat is not None and gps.get('out_lat'):
                    vals[gps['out_lat']] = lat
                if lon is not None and gps.get('out_lon'):
                    vals[gps['out_lon']] = lon
                # Odoo's own attendance IP fields (18.0/19.0/19.5): the
                # phone's address is kept with every mobile punch.
                if ip and 'out_ip_address' in Att._fields:
                    vals['out_ip_address'] = ip
                openrec.write(vals)
                rec, kind = openrec, 'checked_out'
            else:
                vals = {'employee_id': emp.id, 'check_in': now,
                        'kormi_source': 'mobile'}
                if lat is not None and gps.get('in_lat'):
                    vals[gps['in_lat']] = lat
                if lon is not None and gps.get('in_lon'):
                    vals[gps['in_lon']] = lon
                if ip and 'in_ip_address' in Att._fields:
                    vals['in_ip_address'] = ip
                rec, kind = Att.create(vals), 'checked_in'
                _store_check_in_photo(rec, emp, check_in_image)
        except Exception as exc:
            audit('error', str(exc)[:200])
            _logger.exception('kormi: toggle failed for emp %s', emp.id)
            return err('toggle_failed', str(exc)[:200])

        detail = [kind] + suspicions + ([note] if note else [])
        audit('applied', ' — '.join(str(part) for part in detail), record=rec)
        if device:
            device.touch(ip=ip)

        return ok({
            'action': kind,
            'server_time': str(now),
            'accuracy_m': float(accuracy) if accuracy not in (None, '') else None,
            'geofence': fence,
            'attendance': _att_payload(rec),
        })

    # ── Team ────────────────────────────────────────────────────────────────

    @http.route('/kormi/api/v1/portal/team', type=JSON, auth='user')
    @requires_grant('can_view_team')
    def team(self):
        grant = request.kormi_grant
        emps = request.env['hr.employee'].sudo().browse(
            grant._scoped_employee_ids())
        today = fields.Date.context_today(request.env.user)
        open_att = request.env['hr.attendance'].sudo().search(
            [('employee_id', 'in', emps.ids), ('check_out', '=', False)])
        checked_in = set(open_att.mapped('employee_id').ids)
        return ok({
            'date': str(today),
            'count': len(emps),
            'employees': [{
                'id': e.id,
                'name': e.name,
                'job_title': e.job_title or None,
                'department': e.department_id.name or None,
                'checked_in': e.id in checked_in,
            } for e in emps],
        })

    # ── Leave / time off ────────────────────────────────────────────────────
    #
    # `hr.leave` is as closed to a portal user as `hr.attendance` is, so the
    # app's leave screens — and the employee dashboard, which loads a leave
    # balance before it will render anything at all — need the same treatment:
    # read it under sudo, after the grant says which employees are in scope.

    @http.route('/kormi/api/v1/portal/leave/list', type=JSON, auth='user')
    @requires_grant()
    def leave_list(self, date_from=None, date_to=None, state=None,
                   employee_id=None, limit=80, offset=0, **kw):
        """Time-off records for the employees this grant covers."""
        grant = request.kormi_grant
        if 'hr.leave' not in request.env:
            return err('leave_unavailable',
                       'hr_holidays is not installed on this database.')

        scoped = grant._scoped_employee_ids() if grant.can_view_leave else grant.employee_id.ids
        if employee_id:
            if int(employee_id) not in scoped:
                return err('out_of_scope')
            scoped = [int(employee_id)]

        domain = [('employee_id', 'in', scoped)]
        if date_from:
            domain.append(('date_to', '>=', date_from))
        if date_to:
            domain.append(('date_from', '<=', date_to))
        if state:
            domain.append(('state', '=', state))

        Leave = request.env['hr.leave'].sudo()
        records = Leave.search(domain, limit=int(limit), offset=int(offset),
                               order='date_from desc')
        return ok({
            'count': Leave.search_count(domain),
            'records': [{
                'id': rec.id,
                'employee_id': rec.employee_id.id,
                'employee_name': rec.employee_id.name,
                'leave_type': rec[_leave_type_field()].name or None,
                'leave_type_id': rec[_leave_type_field()].id,
                'date_from': str(rec.date_from) if rec.date_from else None,
                'date_to': str(rec.date_to) if rec.date_to else None,
                'number_of_days': rec.number_of_days or 0.0,
                'state': rec.state,
                'description': rec.name or None,
            } for rec in records],
        })

    @http.route('/kormi/api/v1/portal/leave/types', type=JSON, auth='user')
    @requires_grant()
    def leave_types(self, **kw):
        type_model = request.env['hr.leave']._fields[_leave_type_field()].comodel_name
        # Leave types are configuration, not employee data — no scoping needed,
        # but still read under sudo because a portal user has no ACL for them.
        types = request.env[type_model].sudo().search([])
        # Odoo 20 counts some types in calendar days (a week off = 7 days)
        # and others in working days; the app says which.
        counts = 'count_days_as' in types._fields
        return ok({'records': [dict({'id': t.id, 'name': t.name},
                                    **({'count_days_as': t.count_days_as} if counts else {}))
                               for t in types]})

    @http.route('/kormi/api/v1/portal/leave/dashboard', type=JSON, auth='user')
    @requires_grant()
    def leave_dashboard(self, **kw):
        """Balance / allocation summary for the grant's own employee.

        This is what the employee dashboard blocks on. It reports the figures
        for the grant holder only — not the team — because a balance is a
        personal number and a manager's own dashboard should show their own.
        """
        grant = request.kormi_grant
        emp = grant.employee_id
        if 'hr.leave' not in request.env:
            return err('leave_unavailable',
                       'hr_holidays is not installed on this database.')

        Leave = request.env['hr.leave'].sudo()
        today = fields.Date.context_today(request.env.user)

        allocated = taken = 0.0
        if 'hr.leave.allocation' in request.env:
            allocations = request.env['hr.leave.allocation'].sudo().search([
                ('employee_id', '=', emp.id), ('state', '=', 'validate')])
            allocated = sum(allocations.mapped('number_of_days') or [0.0])

        taken_leaves = Leave.search([('employee_id', '=', emp.id),
                                     ('state', '=', 'validate')])
        taken = sum(taken_leaves.mapped('number_of_days') or [0.0])

        pending = Leave.search_count([('employee_id', '=', emp.id),
                                      ('state', 'in', ('confirm', 'validate1'))])

        upcoming = Leave.search([('employee_id', '=', emp.id),
                                 ('date_from', '>=', str(today)),
                                 ('state', 'in', ('confirm', 'validate1',
                                                  'validate'))],
                                limit=1, order='date_from asc')

        return ok({
            'employee_id': emp.id,
            'allocated_days': round(allocated, 2),
            'taken_days': round(taken, 2),
            'remaining_days': round(allocated - taken, 2),
            'pending_requests': pending,
            'next_leave_date': str(upcoming.date_from) if upcoming else None,
            'next_leave_type': (upcoming[_leave_type_field()].name
                                if upcoming else None),
        })

    @http.route('/kormi/api/v1/portal/leave/request', type=JSON, auth='user',
                methods=['POST'])
    @requires_grant('can_request_leave')
    def leave_request(self, leave_type_id=None, date_from=None, date_to=None,
                      description=None, **kw):
        """Submit a time-off request for the grant's own employee."""
        ip = _remote_ip()
        grant = request.kormi_grant
        Audit = request.env['kormi.audit.log']

        if 'hr.leave' not in request.env:
            return err('leave_unavailable')
        if not (leave_type_id and date_from and date_to):
            return err('missing_fields',
                       'Leave type and both dates are required.')

        vals = {
            'employee_id': grant.employee_id.id,
            _leave_type_field(): int(leave_type_id),
            'request_date_from': date_from,
            'request_date_to': date_to,
        }
        if description:
            vals['name'] = description

        try:
            leave = request.env['hr.leave'].sudo().create(vals)
        except Exception as exc:
            Audit._record('leave.request', outcome='error',
                          employee=grant.employee_id,
                          note=str(exc)[:200], ip=ip)
            return err('create_failed', str(exc)[:200])

        Audit._record('leave.request', outcome='applied',
                      employee=grant.employee_id, record=leave,
                      after={'date_from': date_from, 'date_to': date_to},
                      note=description, ip=ip)
        return ok({'id': leave.id, 'state': leave.state,
                   'number_of_days': leave.number_of_days or 0.0})

    @http.route('/kormi/api/v1/portal/leave/approve', type=JSON, auth='user',
                methods=['POST'])
    @requires_grant('can_approve_leave')
    def leave_approve(self, leave_id=None, action='approve', **kw):
        """Approve or refuse a team member's request.

        Only reachable with `can_approve_leave`, which the read-only manager
        role does not carry — so a read-only manager sees the request and
        cannot act on it, which is the whole point of the two roles.
        """
        ip = _remote_ip()
        grant = request.kormi_grant
        Audit = request.env['kormi.audit.log']

        if not leave_id:
            return err('leave_id_required')
        leave = request.env['hr.leave'].sudo().browse(int(leave_id))
        if not leave.exists():
            return err('not_found')
        if not grant._may_touch_employee(leave.employee_id.id):
            Audit._record('leave.approve', outcome='refused',
                          employee=leave.employee_id, record=leave,
                          note='outside grant scope', ip=ip)
            return err('out_of_scope',
                       'That request belongs to someone outside your scope.')
        # Approving your own leave is a segregation-of-duties problem, not a
        # convenience. Refuse it even for a read-write manager.
        if leave.employee_id.id == grant.employee_id.id:
            Audit._record('leave.approve', outcome='refused',
                          employee=leave.employee_id, record=leave,
                          note='self-approval', ip=ip)
            return err('self_approval_denied',
                       'You cannot approve your own time off.')

        before = {'state': leave.state}
        try:
            if action == 'refuse':
                leave.action_refuse()
            else:
                leave.action_approve()
        except Exception as exc:
            Audit._record('leave.approve', outcome='error',
                          employee=leave.employee_id, record=leave,
                          before=before, note=str(exc)[:200], ip=ip)
            return err('approve_failed', str(exc)[:200])

        Audit._record('leave.approve', outcome='applied',
                      employee=leave.employee_id, record=leave,
                      before=before, after={'state': leave.state},
                      note=action, ip=ip)
        return ok({'id': leave.id, 'state': leave.state})

    # ── Own contact details ─────────────────────────────────────────────────
    #
    # A portal user can read their own res.partner but not write it, so the
    # app's profile edit used to fail — and the app then queued the change and
    # showed it locally, which looked like a successful save that never reached
    # the server. This mirrors what Odoo's own /my/account page does: the
    # caller's OWN partner, a fixed list of contact fields, under sudo.
    _OWN_CONTACT_FIELDS = ('phone', 'mobile', 'mobile_phone',
                           'x_studio_mobile_phone', 'email', 'street',
                           'street2', 'city', 'zip', 'state_id', 'country_id')

    @http.route('/kormi/api/v1/portal/profile/update', type=JSON, auth='user',
                methods=['POST'])
    @requires_grant()
    def profile_update(self, values=None, partner_id=None, **kw):
        ip = _remote_ip()
        partner = request.env.user.partner_id
        Audit = request.env['kormi.audit.log']

        if partner_id and int(partner_id) != partner.id:
            Audit._record('profile.update', outcome='refused',
                          note='not own contact: %s' % partner_id, ip=ip)
            return err('out_of_scope',
                       'You can only change your own contact details.')

        values = dict(values or {})
        if not values:
            return err('nothing_to_change')

        Partner = request.env['res.partner']
        allowed = {f for f in self._OWN_CONTACT_FIELDS if f in Partner._fields}
        rejected = sorted(set(values) - allowed)
        if rejected:
            Audit._record('profile.update', outcome='refused',
                          note='fields not allowed: %s' % rejected, ip=ip)
            return err('field_not_allowed',
                       'These details cannot be changed from the app: %s'
                       % ', '.join(rejected), fields=rejected)

        clean = {}
        for key, value in values.items():
            if key in ('state_id', 'country_id'):
                if isinstance(value, (list, tuple)):
                    value = value[0] if value else False
                clean[key] = int(value) if value else False
            else:
                clean[key] = value or False

        def plain(record, key):
            v = record[key]
            return v.id if hasattr(v, '_name') else v

        before = {k: plain(partner, k) for k in clean}
        try:
            partner.sudo().write(clean)
        except Exception as exc:
            Audit._record('profile.update', outcome='error',
                          before=before, note=str(exc)[:200], ip=ip)
            return err('write_failed', str(exc)[:200])

        Audit._record('profile.update', outcome='applied', before=before,
                      after={k: plain(partner, k) for k in clean}, ip=ip)
        return ok({'partner_id': partner.id, 'updated': sorted(clean)})
