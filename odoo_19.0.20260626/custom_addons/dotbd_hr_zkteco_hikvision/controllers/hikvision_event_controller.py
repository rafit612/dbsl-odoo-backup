# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit
#
#    Hikvision ISAPI Event Notification receiver.
#    The device dials Odoo and POSTs each access event as it happens — the
#    Hikvision equivalent of the ZK Push push protocol, over ordinary HTTP.
#
################################################################################

import datetime
import json
import logging

from odoo import http, fields, SUPERUSER_ID, api, _
from odoo.http import request
from odoo.modules.registry import Registry as OdooRegistry

from odoo.addons.dotbd_hr_zkteco_hikvision.models.hikvision_isapi import (
    is_attendance_event,
    parse_xml,
    to_odoo_datetime,
    MAJOR_EVENT,
)

_logger = logging.getLogger(__name__)

# Keys the device may use for the JSON/XML part of a multipart POST. Firmware
# varies, so the part is located by content rather than by name where possible.
_ALERT_KEYS = ('EventNotificationAlert', 'eventNotificationAlert')


class HikvisionEventController(http.Controller):
    """Receives ``EventNotificationAlert`` posts from Hikvision terminals.

    Configure the device under *Network → HTTP Listening*, or press
    **Configure Push on Device** on the Odoo device form, which writes it via
    ``/ISAPI/Event/notification/httpHosts/1``.

    The route is ``auth='none'``: the device authenticates nothing and cannot
    hold an Odoo session. It is therefore treated as untrusted input — every
    event must resolve to a known device record before anything is written.
    """

    # ─────────────────────────── helpers ───────────────────────────

    def _senv(self, db=None):
        """SUPERUSER environment usable from an ``auth='none'`` route.

        Under ``auth='none'`` ``request.env.uid`` is falsy, and mail.thread
        hooks or computed fields can still reach for ``self.env.user`` and get
        an empty recordset. Binding SUPERUSER_ID explicitly avoids that.

        Binding it on a *new* Environment is not sufficient on its own. At the
        end of the request Odoo flushes through the transaction's **default**
        environment, not ours, and that one is still the ``auth='none'``
        request env with no user. Any recompute that reaches for
        ``self.env.user`` then explodes far away from our code -- notably a
        related Binary field (an employee avatar, say) whose write lands in
        ``ir.attachment._check_contents``, which calls ``sudo(False)`` and then
        ``env.user._get_group_ids()``::

            ValueError: Expected singleton: res.users()

        So promote the request environment itself. ``update_env`` replaces
        ``request.env`` in place, which makes the transaction's default env a
        real superuser env and keeps the later flush safe.
        """
        if db and db != request.env.cr.dbname:
            # Separate registry: its own cursor and transaction, whose default
            # environment is the superuser one we build here.
            registry = OdooRegistry(db)
            cr = registry.cursor()
            return api.Environment(cr, SUPERUSER_ID, {}), cr
        request.update_env(user=SUPERUSER_ID)
        return api.Environment(request.env.cr, SUPERUSER_ID, {}), None

    def _client_ip(self):
        headers = request.httprequest.headers
        forwarded = headers.get('X-Forwarded-For', '')
        if forwarded:
            return forwarded.split(',')[0].strip()
        return request.httprequest.remote_addr or ''

    def _extract_alert(self):
        """Pull the event payload out of the request, whatever shape it took.

        Hikvision firmware sends any of:
          * ``application/json`` body
          * ``application/xml`` / ``text/xml`` body
          * ``multipart/form-data`` with the alert in one part and an optional
            JPEG in another

        Returns the inner alert dict, or ``None``.
        """
        req = request.httprequest
        candidates = []

        # Multipart: scan every part rather than trusting a field name.
        try:
            for part in list(req.files.values()):
                candidates.append(part.read())
            for value in req.form.values():
                candidates.append(value)
        except Exception as exc:  # noqa: BLE001 - malformed multipart
            _logger.debug("Hikvision push: could not read multipart parts: %s", exc)

        if not candidates:
            candidates.append(req.get_data())

        for raw in candidates:
            alert = self._parse_candidate(raw)
            if alert is not None:
                return alert
        return None

    @staticmethod
    def _parse_candidate(raw):
        """Decode one part as JSON or XML and return the alert body."""
        if raw is None:
            return None
        if isinstance(raw, bytes):
            # JPEG and other binary parts are not payloads.
            if raw[:3] == b'\xff\xd8\xff':
                return None
            try:
                raw = raw.decode('utf-8', errors='strict')
            except UnicodeDecodeError:
                return None
        text = (raw or '').strip()
        if not text:
            return None

        payload = None
        if text[0] in '{[':
            try:
                payload = json.loads(text)
            except ValueError:
                return None
        elif text[0] == '<':
            try:
                payload = parse_xml(text)
            except Exception:  # noqa: BLE001 - not our payload
                return None
        if not isinstance(payload, dict):
            return None

        for key in _ALERT_KEYS:
            if key in payload:
                inner = payload[key]
                return inner if isinstance(inner, dict) else None
        # Some firmware posts the alert body unwrapped.
        if 'AccessControllerEvent' in payload or 'eventType' in payload:
            return payload
        return None

    def _find_device(self, env, alert, remote_ip):
        """Resolve the alert to a configured device.

        Matched by MAC first, since that is stable and present in every alert;
        the alert does not reliably carry a serial number. Falls back to the
        address the device reports, then the socket address.
        """
        Device = env['biometric.device.details'].with_context(active_test=False)
        mac = (alert.get('macAddress') or '').strip().lower()
        if mac:
            device = Device.search([('mac_address', '=ilike', mac)], limit=1)
            if device:
                return device

        event = alert.get('AccessControllerEvent') or {}
        serial = (event.get('serialNo') or alert.get('serialNo') or '')
        serial = str(serial).strip()
        if serial and not serial.isdigit():
            # Only a real device serial, never the per-event counter.
            device = Device.search(['|', ('device_serial', '=', serial),
                                    ('serial_number', '=', serial)], limit=1)
            if device:
                return device

        for candidate_ip in (alert.get('ipAddress'), remote_ip):
            if candidate_ip:
                device = Device.search(
                    [('device_ip', '=', str(candidate_ip).strip())], limit=1)
                if device:
                    return device
        return Device.browse()

    @staticmethod
    def _log_first_payload(env, device, alert):
        """Keep the first raw payload per device for diagnosis.

        Field naming varies across models and firmware, and this log is what
        makes an unfamiliar terminal debuggable without physical access.
        """
        if device.push_event_count:
            return
        try:
            env['biometric.device.log'].sudo().create({
                'device_id': device.id,
                'log_type': 'push',
                'status': 'success',
                'details': ('First pushed payload from this device:\n\n%s'
                            % json.dumps(alert, indent=2, default=str))[:8000],
            })
        except Exception as exc:  # noqa: BLE001 - diagnostics only
            _logger.debug("Could not store first push payload: %s", exc)

    # ─────────────────────────── routes ───────────────────────────

    @http.route('/hikvision/event', type='http', auth='none', csrf=False,
                methods=['POST'], save_session=False)
    def event(self, **kwargs):
        return self._handle(None)

    @http.route('/hikvision/event/<string:db>', type='http', auth='none',
                csrf=False, methods=['POST'], save_session=False)
    def event_db(self, db, **kwargs):
        return self._handle(db)

    def _handle(self, db):
        """Ingest one pushed event.

        Always answers 200: a terminal that receives an error may retry in a
        tight loop or disable the listening host entirely, and a punch already
        recorded must not be re-sent forever. Problems are logged instead.
        """
        cr = None
        try:
            alert = self._extract_alert()
            if alert is None:
                _logger.warning("Hikvision push from %s: unrecognised payload "
                                "(content-type %s)", self._client_ip(),
                                request.httprequest.content_type)
                return request.make_response('OK', [('Content-Type', 'text/plain')])

            env, cr = self._senv(db)
            remote_ip = self._client_ip()
            device = self._find_device(env, alert, remote_ip)
            if not device:
                _logger.warning(
                    "Hikvision push from %s (mac=%s): no matching device "
                    "configured — add it in Odoo and press Test Connection so "
                    "its MAC is recorded.", remote_ip, alert.get('macAddress'))
                if cr:
                    cr.commit()
                return request.make_response('OK', [('Content-Type', 'text/plain')])

            self._log_first_payload(env, device, alert)
            event = alert.get('AccessControllerEvent') or {}
            # Normalise to the shape iter_acs_events() produces so the same
            # parsing and de-duplication apply to pushed and polled events.
            normalised = dict(event)
            normalised.setdefault('major', event.get('majorEventType'))
            normalised.setdefault('minor', event.get('subEventType'))
            normalised.setdefault('time', alert.get('dateTime'))

            is_punch = is_attendance_event(normalised)
            device._register_push_event(is_attendance=is_punch)

            if is_punch:
                self._ingest(env, device, normalised)
            elif str(event.get('majorEventType') or '') == str(MAJOR_EVENT):
                _logger.debug("Device %s: non-attendance event minor=%s",
                              device.name, event.get('subEventType'))

            if cr:
                cr.commit()
            return request.make_response('OK', [('Content-Type', 'text/plain')])
        except Exception:  # noqa: BLE001 - never surface a 500 to the device
            _logger.exception("Hikvision push handling failed")
            if cr:
                try:
                    cr.rollback()
                except Exception:  # noqa: BLE001
                    pass
            return request.make_response('OK', [('Content-Type', 'text/plain')])
        finally:
            if cr:
                try:
                    cr.close()
                except Exception:  # noqa: BLE001
                    pass

    def _ingest(self, env, device, event):
        """Turn one pushed authentication into a stored punch."""
        device = device.sudo()
        # Pushed timestamps normally carry the device's offset
        # ("2026-07-28T00:55:39+08:00"). If firmware sends a naive one, fall
        # back to the offset detected during Test Connection rather than
        # assuming UTC — that assumption is what shifts every punch.
        offset = None
        if device.device_tz_offset:
            offset = datetime.timedelta(hours=device.device_tz_offset)
        row = {
            'employee_no': str(event.get('employeeNoString')
                               or event.get('employeeNo') or '').strip(),
            'name': event.get('name') or '',
            'punch_time': to_odoo_datetime(event.get('time'),
                                           default_offset=offset),
            'serial_no': self._as_int(event.get('serialNo')),
            'major': self._as_int(event.get('major')),
            'minor': self._as_int(event.get('minor')),
            'card_no': str(event.get('cardNo') or '').strip(),
            'door_no': self._as_int(event.get('doorNo')),
            'verify_mode': event.get('currentVerifyMode') or '',
            'attendance_status': event.get('attendanceStatus') or 'undefined',
            'has_face_rect': bool(event.get('FaceRect')),
        }
        if not row['punch_time']:
            _logger.warning("Device %s: pushed event has no usable timestamp (%r)",
                            device.name, event.get('time'))
            return

        # An inactive device is registered but not yet approved by an admin;
        # its punches must not silently enter attendance.
        if not device.active:
            _logger.info("Device %s is archived — ignoring pushed punch for %s",
                         device.name, row['employee_no'])
            return

        if row['attendance_status'] not in ('', 'undefined'):
            device._note_direction_support(True)

        outcome = device._ingest_punch(row, source='push')
        if outcome == 'unmapped':
            _logger.info(
                "Device %s: pushed punch for unknown device user %r — set "
                "Device User ID on the matching employee.",
                device.name, row['employee_no'])
        elif outcome == 'conflict':
            # _ingest_punch already logged the detail at WARNING. Repeated
            # here at INFO only so the per-punch trace stays readable.
            _logger.info(
                "Device %s: pushed punch for device user %r DROPPED — that ID "
                "belongs to a different person in Odoo.",
                device.name, row['employee_no'])
        else:
            _logger.info("Device %s: pushed punch %s for %s -> %s",
                         device.name, row['punch_time'], row['employee_no'],
                         outcome)

        env['biometric.device.log'].sudo().create({
            'device_id': device.id,
            'log_type': 'push',
            'status': 'success' if outcome in ('new', 'duplicate') else 'warning',
            'records_found': 1,
            'records_new': 1 if outcome == 'new' else 0,
            'records_duplicate': 1 if outcome == 'duplicate' else 0,
            # A 'conflict' counts as not-found rather than as a stored punch:
            # the ID exists in Odoo, but not as this person, so from this
            # device's point of view the employee is unknown.
            'employees_not_found': 1 if outcome in ('unmapped', 'conflict') else 0,
            # Built on the device record, not here. `_()` resolves the language
            # by inspecting its caller's frame for `self.env`; a controller
            # method has no `self.env`, and a pushed event arrives on an
            # auth='none' route with no user and no request language, so
            # calling `_()` from this frame makes Odoo log a full stack trace
            # ("no translation language detected") for every single punch.
            'details': device._push_log_details(row, outcome),
        })

    @staticmethod
    def _as_int(value):
        try:
            return int(str(value).strip())
        except (TypeError, ValueError, AttributeError):
            return None
