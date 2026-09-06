# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit
#
################################################################################
"""Hikvision ISAPI transport layer.

Plain-Python client for Hikvision access-control terminals. Defines no Odoo
models — it is imported by ``biometric_device_details`` and the wizards.

Verified against a live DS-K1T320EFWX (firmware V3.5.2 build 240401). See
``docs/ISAPI_REFERENCE.md`` for the recorded responses behind every assumption
here, and ``PLAN.md`` for how this fits the wider port.

Four behaviours drive the design; each one is a bug if ignored:

1. A HTTP 200 is *not* success. Hikvision answers ``200`` with a
   ``ResponseStatus`` body carrying ``statusCode``. Only ``statusCode == 1``
   means OK; ``2`` (device busy) is transient and worth retrying.
2. The device clock need not match Odoo's. The reference unit ships on
   ``CST-8:00:00`` (UTC+8) while the site runs UTC+6, and every event timestamp
   carries the device's own offset.
3. ``maxResults`` is capped at 30 for both ``AcsEvent`` and ``UserInfo/Search``,
   so every list endpoint must page on ``responseStatusStrg``.
4. ``employeeNo`` is a 1-32 character string, never an integer.
"""

import json
import logging
import re
import time as _time
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

import requests
from requests.auth import HTTPDigestAuth, HTTPBasicAuth

_logger = logging.getLogger(__name__)

# ── ISAPI status codes (ResponseStatus.statusCode) ───────────────────────────
STATUS_OK = 1
STATUS_DEVICE_BUSY = 2
STATUS_DEVICE_ERROR = 3
STATUS_INVALID_OPERATION = 4
STATUS_INVALID_FORMAT = 5
STATUS_INVALID_CONTENT = 6
STATUS_REBOOT_REQUIRED = 7

STATUS_LABELS = {
    STATUS_OK: 'OK',
    STATUS_DEVICE_BUSY: 'Device Busy',
    STATUS_DEVICE_ERROR: 'Device Error',
    STATUS_INVALID_OPERATION: 'Invalid Operation',
    STATUS_INVALID_FORMAT: 'Invalid Message Format',
    STATUS_INVALID_CONTENT: 'Invalid Message Content',
    STATUS_REBOOT_REQUIRED: 'Reboot Required',
}

# Paged-search terminator values (AcsEvent / UserInfoSearch responseStatusStrg)
SEARCH_MORE = 'MORE'
SEARCH_OK = 'OK'
SEARCH_NO_MATCH = 'NO MATCH'

# Device-side page ceiling. Asking for more is silently clamped, which would
# make naive "len(rows) < requested -> last page" logic loop forever.
MAX_PAGE_SIZE = 30

# AcsEvent major types. Authentications — the only ones that are attendance —
# live under EVENT.
MAJOR_ALL = 0
MAJOR_ALARM = 1
MAJOR_EXCEPTION = 2
MAJOR_OPERATION = 3
MAJOR_EVENT = 5

# AcsEvent.attendanceStatus enumeration. Note Hikvision's own inconsistent
# casing between 'overtimeIn' and 'overTimeOut' — always match casefolded.
ATTENDANCE_STATUSES = (
    'undefined', 'checkIn', 'checkOut',
    'breakIn', 'breakOut', 'overtimeIn', 'overTimeOut',
)

_NS_RE = re.compile(r'^\{.*?\}')
# Hikvision timezone strings are POSIX-style: the sign is INVERTED relative to
# UTC. 'CST-8:00:00' means UTC+8, not UTC-8.
_TZ_RE = re.compile(r'^\s*([A-Za-z]*)\s*([+-]?)(\d{1,2}):?(\d{2})?:?(\d{2})?')


# ── Exceptions ───────────────────────────────────────────────────────────────
class HikvisionError(Exception):
    """Base for every ISAPI failure."""


class HikvisionConnectionError(HikvisionError):
    """Device unreachable, timed out, or TLS failed."""


class HikvisionAuthError(HikvisionError):
    """Digest/Basic credentials rejected (HTTP 401), or account locked."""


class HikvisionResponseError(HikvisionError):
    """Device answered with a non-OK ``statusCode``."""

    def __init__(self, status_code, sub_status=None, error_msg=None,
                 error_code=None, path=None):
        self.status_code = status_code
        self.sub_status = sub_status or ''
        self.error_msg = error_msg or ''
        self.error_code = error_code
        self.path = path or ''
        label = STATUS_LABELS.get(status_code, 'Unknown')
        detail = self.error_msg or self.sub_status or label
        super().__init__(
            "ISAPI %s failed: %s (statusCode=%s%s)"
            % (self.path or 'request', detail, status_code,
               ", subStatusCode=%s" % self.sub_status if self.sub_status else '')
        )


class HikvisionNotSupported(HikvisionResponseError):
    """Endpoint or feature absent on this model/firmware.

    Expected, not exceptional: capability varies wildly across the Hikvision
    range. Callers that probe optional features should catch this and hide the
    feature rather than surfacing an error.
    """


# ── Helpers ──────────────────────────────────────────────────────────────────
def strip_ns(tag):
    """Drop the ``{http://...}`` XML namespace prefix from a tag."""
    return _NS_RE.sub('', tag or '')


def xml_to_dict(element):
    """Convert an ElementTree node to a dict shaped like Hikvision's JSON.

    Attributes are prefixed with ``@`` and repeated children collapse into
    lists, so a caller can read an XML and a JSON response through the same
    code path.
    """
    result = {}
    for key, value in (element.attrib or {}).items():
        result['@' + strip_ns(key)] = value

    children = list(element)
    if not children:
        text = (element.text or '').strip()
        if not result:
            return text
        if text:
            result['#text'] = text
        return result

    for child in children:
        tag = strip_ns(child.tag)
        value = xml_to_dict(child)
        if tag in result:
            if not isinstance(result[tag], list):
                result[tag] = [result[tag]]
            result[tag].append(value)
        else:
            result[tag] = value
    return result


def parse_xml(text):
    """Parse an ISAPI XML document into ``{root_tag: {...}}``."""
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise HikvisionError("Malformed XML from device: %s" % exc) from exc
    return {strip_ns(root.tag): xml_to_dict(root)}


def parse_device_timezone(tz_string):
    """Return the UTC offset of a Hikvision ``timeZone`` string.

    Hikvision uses POSIX ``TZ`` semantics, where the sign is inverted: the
    device's own ``CST-8:00:00`` is UTC **+8**, matching the ``+08:00`` it
    stamps on ``localTime``. Getting this backwards shifts every punch by
    sixteen hours.

    Returns ``None`` when the string cannot be understood, so callers can fall
    back to the offset carried by the timestamp itself.
    """
    if not tz_string:
        return None
    match = _TZ_RE.match(tz_string)
    if not match:
        return None
    _name, sign, hours, minutes, seconds = match.groups()
    try:
        delta = timedelta(
            hours=int(hours),
            minutes=int(minutes or 0),
            seconds=int(seconds or 0),
        )
    except (TypeError, ValueError):
        return None
    # POSIX: 'UTC-8' denotes eight hours EAST of Greenwich. Invert.
    return -delta if sign != '-' else delta


def parse_device_datetime(value, default_offset=None):
    """Parse an ISAPI timestamp into an aware ``datetime``.

    Handles ``2026-07-27T23:43:52+08:00``, the ``Z`` suffix, and bare
    ``2026-07-27T00:00:00`` (seen on ``UserInfo.Valid``). A naive value is
    interpreted in ``default_offset``, falling back to UTC.
    """
    if not value:
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        text = str(value).strip().replace(' ', 'T')
        if text.endswith(('Z', 'z')):
            text = text[:-1] + '+00:00'
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            for fmt in ('%Y-%m-%dT%H:%M:%S', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d'):
                try:
                    parsed = datetime.strptime(text, fmt)
                    break
                except ValueError:
                    continue
            else:
                _logger.warning("Unparseable ISAPI timestamp %r", value)
                return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(
            tzinfo=timezone(default_offset) if default_offset is not None
            else timezone.utc)
    return parsed


def to_odoo_datetime(value, default_offset=None):
    """Convert an ISAPI timestamp to the naive-UTC datetime Odoo stores."""
    parsed = parse_device_datetime(value, default_offset=default_offset)
    if parsed is None:
        return None
    return parsed.astimezone(timezone.utc).replace(tzinfo=None)


def format_device_datetime(value, offset=None):
    """Render a datetime as an offset-qualified ISAPI timestamp.

    Search bounds are always sent with an explicit offset so the device never
    has to guess, regardless of how its own clock is configured.
    """
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    if offset is not None:
        value = value.astimezone(timezone(offset))
    return value.replace(microsecond=0).isoformat()


def _walk_status(payload, _depth=0):
    """Find a ``ResponseStatus``-shaped dict anywhere in a parsed body.

    Requires ``statusString`` alongside ``statusCode`` so an unrelated field
    that merely happens to be called ``statusCode`` cannot be mistaken for a
    device error.
    """
    if _depth > 6 or not isinstance(payload, dict):
        return None
    if 'statusCode' in payload and 'statusString' in payload:
        return payload
    for value in payload.values():
        found = _walk_status(value, _depth + 1)
        if found is not None:
            return found
    return None


# ── Client ───────────────────────────────────────────────────────────────────
class HikvisionISAPI:
    """HTTP client for one Hikvision device.

    Not thread-safe: give each worker its own instance, or use it as a context
    manager so the pooled connection is released promptly::

        with HikvisionISAPI('192.168.10.89', username='admin', password='x') as api:
            info = api.device_info()
    """

    def __init__(self, host, port=80, username='admin', password='',
                 use_https=False, timeout=15, max_retries=2, verify_ssl=False,
                 auth_method='digest'):
        if not host:
            raise HikvisionConnectionError("No device IP/hostname configured.")
        self.host = str(host).strip()
        self.port = int(port or (443 if use_https else 80))
        self.username = username or ''
        self.password = password or ''
        self.use_https = bool(use_https)
        self.timeout = timeout
        self.max_retries = max(0, int(max_retries))
        self.verify_ssl = verify_ssl
        self.auth_method = auth_method
        self._session = None
        self._capabilities = None
        self._tz_offset = None

    # ── plumbing ────────────────────────────────────────────────────────────
    @property
    def base_url(self):
        scheme = 'https' if self.use_https else 'http'
        default = 443 if self.use_https else 80
        host = self.host if self.port == default else '%s:%s' % (self.host, self.port)
        return '%s://%s' % (scheme, host)

    @property
    def session(self):
        if self._session is None:
            session = requests.Session()
            if self.auth_method == 'basic':
                session.auth = HTTPBasicAuth(self.username, self.password)
            else:
                session.auth = HTTPDigestAuth(self.username, self.password)
            session.verify = self.verify_ssl
            self._session = session
        return self._session

    def close(self):
        if self._session is not None:
            self._session.close()
            self._session = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    # ── request ─────────────────────────────────────────────────────────────
    def request(self, method, path, json_body=None, xml_body=None, params=None,
                timeout=None, retries=None, raw=False):
        """Issue one ISAPI call and return the parsed body.

        Raises :class:`HikvisionResponseError` (or its ``NotSupported``
        subclass) when the device reports failure — including the common case
        of an error delivered with HTTP 200.

        ``raw=True`` returns the undecoded :class:`requests.Response`, for
        binary payloads such as enrolled face JPEGs.
        """
        url = self.base_url + (path if path.startswith('/') else '/' + path)
        timeout = self.timeout if timeout is None else timeout
        attempts = self.max_retries if retries is None else retries

        headers = {'Accept': 'application/json, application/xml, text/xml, */*'}
        data = None
        if json_body is not None:
            headers['Content-Type'] = 'application/json'
            data = json.dumps(json_body).encode('utf-8')
        elif xml_body is not None:
            headers['Content-Type'] = 'application/xml'
            data = xml_body.encode('utf-8') if isinstance(xml_body, str) else xml_body

        last_error = None
        for attempt in range(attempts + 1):
            try:
                response = self.session.request(
                    method, url, data=data, params=params,
                    headers=headers, timeout=timeout)
            except requests.exceptions.Timeout as exc:
                last_error = HikvisionConnectionError(
                    "Timed out after %ss contacting %s" % (timeout, self.host))
            except requests.exceptions.SSLError as exc:
                # TLS problems never fix themselves on retry.
                raise HikvisionConnectionError(
                    "TLS error contacting %s: %s" % (self.host, exc)) from exc
            except requests.exceptions.ConnectionError as exc:
                last_error = HikvisionConnectionError(
                    "Cannot reach %s: %s" % (self.host, exc))
            except requests.exceptions.RequestException as exc:
                last_error = HikvisionConnectionError(
                    "Request to %s failed: %s" % (self.host, exc))
            else:
                if response.status_code in (401, 403):
                    # Bad credentials stay bad; retrying only walks the device
                    # closer to locking the account out.
                    raise HikvisionAuthError(
                        "Authentication rejected by %s (HTTP %s). Check the "
                        "username/password and that the account is not locked."
                        % (self.host, response.status_code))
                if raw:
                    if response.status_code >= 400:
                        raise HikvisionConnectionError(
                            "HTTP %s from %s%s"
                            % (response.status_code, self.host, path))
                    return response
                try:
                    payload = self._decode(response)
                except HikvisionError:
                    if response.status_code >= 400:
                        raise HikvisionConnectionError(
                            "HTTP %s from %s%s"
                            % (response.status_code, self.host, path))
                    raise
                try:
                    self._check_status(payload, path)
                except HikvisionResponseError as exc:
                    # 'Device Busy' is transient — back off and try again.
                    if (exc.status_code == STATUS_DEVICE_BUSY
                            and attempt < attempts):
                        last_error = exc
                        _time.sleep(0.5 * (attempt + 1))
                        continue
                    raise
                if response.status_code >= 400:
                    raise HikvisionConnectionError(
                        "HTTP %s from %s%s"
                        % (response.status_code, self.host, path))
                return payload

            if attempt < attempts:
                _time.sleep(0.5 * (attempt + 1))

        raise last_error

    @staticmethod
    def _decode(response):
        """Parse a response body as JSON or XML, whichever it actually is.

        Content-Type is unreliable on some firmware, so sniff the body.
        """
        text = (response.text or '').strip()
        if not text:
            return {}
        if text[0] in '{[':
            try:
                return json.loads(text)
            except ValueError as exc:
                raise HikvisionError("Malformed JSON from device: %s" % exc) from exc
        if text.startswith('<'):
            return parse_xml(text)
        raise HikvisionError("Unrecognised response body: %s" % text[:200])

    @staticmethod
    def _check_status(payload, path):
        """Raise if a parsed body carries a non-OK ``statusCode``."""
        status = _walk_status(payload)
        if not status:
            return
        try:
            code = int(status.get('statusCode'))
        except (TypeError, ValueError):
            return
        if code == STATUS_OK:
            return
        sub = (status.get('subStatusCode') or '').strip()
        error_code = status.get('errorCode')
        try:
            error_code = int(error_code) if error_code is not None else None
        except (TypeError, ValueError):
            error_code = None
        klass = (HikvisionNotSupported
                 if sub.lower() in ('notsupport', 'notsupported')
                 else HikvisionResponseError)
        raise klass(code, sub_status=sub, error_msg=status.get('errorMsg'),
                    error_code=error_code, path=path)

    def get(self, path, **kw):
        return self.request('GET', path, **kw)

    def post(self, path, json_body=None, **kw):
        return self.request('POST', path, json_body=json_body, **kw)

    def put(self, path, json_body=None, xml_body=None, **kw):
        return self.request('PUT', path, json_body=json_body,
                            xml_body=xml_body, **kw)

    def delete(self, path, **kw):
        return self.request('DELETE', path, **kw)

    # ── paged search ────────────────────────────────────────────────────────
    def search_paged(self, path, cond_key, envelope_key, list_key,
                     condition=None, page_size=MAX_PAGE_SIZE, max_pages=10000):
        """Yield every row of a paged ISAPI search.

        Implements the ``searchID`` / ``searchResultPosition`` /
        ``responseStatusStrg`` contract shared by ``AcsEvent`` and
        ``UserInfo/Search``. One ``searchID`` is reused for the whole walk, as
        the device keys its result cursor on it.
        """
        page_size = max(1, min(int(page_size or MAX_PAGE_SIZE), MAX_PAGE_SIZE))
        search_id = uuid.uuid4().hex[:16]
        position = 0
        seen_pages = 0

        while seen_pages < max_pages:
            body = {cond_key: dict(
                condition or {},
                searchID=search_id,
                searchResultPosition=position,
                maxResults=page_size,
            )}
            payload = self.post(path, json_body=body)
            envelope = payload.get(envelope_key) or {}
            rows = envelope.get(list_key) or []
            if isinstance(rows, dict):
                rows = [rows]

            for row in rows:
                yield row

            status = (envelope.get('responseStatusStrg')
                      or envelope.get('responseStatus') or '')
            if str(status).upper() != SEARCH_MORE:
                return

            try:
                advanced = int(envelope.get('numOfMatches') or 0)
            except (TypeError, ValueError):
                advanced = 0
            if advanced <= 0:
                # 'MORE' with nothing returned would spin forever.
                _logger.warning(
                    "Device %s reported MORE but returned no rows for %s; "
                    "stopping at position %s", self.host, path, position)
                return
            position += advanced
            seen_pages += 1

        _logger.warning("Aborted paged search of %s on %s after %s pages",
                        path, self.host, max_pages)

    # ── system ──────────────────────────────────────────────────────────────
    def device_info(self):
        """Identity and hardware counts (``/ISAPI/System/deviceInfo``)."""
        return (self.get('/ISAPI/System/deviceInfo') or {}).get('DeviceInfo', {})

    def capabilities(self, refresh=False):
        """Access-control capability flags, cached for the instance's life.

        Drive UI visibility from these rather than hard-coding a model list —
        the same build has to serve the whole Hikvision range.
        """
        if self._capabilities is None or refresh:
            payload = self.get('/ISAPI/AccessControl/capabilities') or {}
            self._capabilities = payload.get('AccessControl', {})
        return self._capabilities

    def supports(self, flag, refresh=False):
        """True when an ``isSupportX`` capability flag is set."""
        value = (self.capabilities(refresh=refresh) or {}).get(flag)
        if isinstance(value, str):
            return value.strip().lower() == 'true'
        return bool(value)

    def device_time(self):
        """Return ``(aware_datetime, timezone_string, utc_offset)``.

        The offset is taken from ``localTime`` when present, since that is what
        event timestamps agree with, and only falls back to parsing the
        ``timeZone`` string.
        """
        payload = (self.get('/ISAPI/System/time') or {}).get('Time', {})
        tz_string = payload.get('timeZone') or ''
        moment = parse_device_datetime(payload.get('localTime'))
        offset = moment.utcoffset() if moment is not None else None
        if offset is None:
            offset = parse_device_timezone(tz_string)
        self._tz_offset = offset
        return moment, tz_string, offset

    @property
    def tz_offset(self):
        """Cached device UTC offset, fetched on first use."""
        if self._tz_offset is None:
            try:
                self.device_time()
            except HikvisionError:
                _logger.debug("Could not read time from %s", self.host)
        return self._tz_offset

    def set_device_time(self, moment, tz_string='CST-6:00:00'):
        """Push a wall-clock time and timezone to the device."""
        if moment.tzinfo is not None:
            moment = moment.replace(tzinfo=None)
        body = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Time version="2.0" xmlns="http://www.isapi.org/ver20/XMLSchema">'
            '<timeMode>manual</timeMode>'
            '<localTime>%s</localTime>'
            '<timeZone>%s</timeZone>'
            '</Time>' % (moment.strftime('%Y-%m-%dT%H:%M:%S'), tz_string)
        )
        self._tz_offset = None
        return self.put('/ISAPI/System/time', xml_body=body)

    def reboot(self):
        return self.put('/ISAPI/System/reboot')

    def test_connection(self):
        """Probe the device and summarise it for the UI.

        Never raises for a merely-absent optional feature: capability and clock
        reads are best-effort so a working device still reports as reachable.
        """
        info = self.device_info()
        result = {
            'device_name': info.get('deviceName'),
            'model': info.get('model'),
            'serial_number': info.get('serialNumber'),
            'mac_address': info.get('macAddress'),
            'firmware_version': info.get('firmwareVersion'),
            'firmware_released': info.get('firmwareReleasedDate'),
            'device_type': info.get('deviceType'),
            'sub_type': info.get('subDeviceType'),
            'door_num': _as_int(info.get('electroLockNum')),
            'alarm_out_num': _as_int(info.get('alarmOutNum')),
            'alarm_in_num': _as_int(info.get('localZoneNum')),
        }
        try:
            moment, tz_string, offset = self.device_time()
            result.update({
                'device_time': moment,
                'device_timezone': tz_string,
                'device_utc_offset': offset,
            })
        except HikvisionError as exc:
            _logger.info("Time unavailable on %s: %s", self.host, exc)
        try:
            caps = self.capabilities()
            result.update({
                'supports_face': _flag(caps, 'isSupportCaptureFace'),
                'supports_fingerprint': _flag(caps, 'isSupportFingerPrintCfg'),
                'supports_card': _flag(caps, 'isSupportCardInfo'),
                'supports_user_info': _flag(caps, 'isSupportUserInfo'),
                'supports_events': _flag(caps, 'isSupportAcsEvent'),
                'supports_door_control': _flag(caps, 'isSupportRemoteControlDoor'),
                'supports_fdlib': _flag(caps, 'isSupportFDLib'),
            })
        except HikvisionError as exc:
            _logger.info("Capabilities unavailable on %s: %s", self.host, exc)
        return result

    # ── access-control events ───────────────────────────────────────────────
    def iter_acs_events(self, start, end, major=MAJOR_EVENT, minor=0,
                        page_size=MAX_PAGE_SIZE, employee_no=None,
                        with_picture=False):
        """Yield raw ``AcsEvent`` records between two datetimes.

        Bounds are sent with the device's own UTC offset so a mismatched device
        clock cannot silently shift the window.
        """
        offset = self.tz_offset
        condition = {
            'major': int(major),
            'minor': int(minor),
            'startTime': format_device_datetime(start, offset),
            'endTime': format_device_datetime(end, offset),
        }
        if employee_no:
            condition['employeeNoString'] = str(employee_no)
        if with_picture:
            condition['picEnable'] = True
        return self.search_paged(
            '/ISAPI/AccessControl/AcsEvent?format=json',
            cond_key='AcsEventCond', envelope_key='AcsEvent',
            list_key='InfoList', condition=condition, page_size=page_size)

    def iter_attendance_events(self, start, end, page_size=MAX_PAGE_SIZE,
                               employee_no=None, with_picture=False):
        """Yield only the ``AcsEvent`` records that represent a real punch.

        A single authentication produces *three* ``major=5`` records on the
        reference device — door-open (``minor=21``), the authentication itself
        (``minor=38``), and door-close (``minor=22``) — each with its own
        ``serialNo``. Feeding all three into attendance would treble every
        punch.

        The companion records carry no ``employeeNoString``, so presence of an
        employee is the filter. That rule holds regardless of which ``minor``
        codes a given model emits, which matters because this module has to
        serve the whole Hikvision range rather than one tested unit.
        """
        for event in self.iter_acs_events(
                start, end, major=MAJOR_EVENT, minor=0, page_size=page_size,
                employee_no=employee_no, with_picture=with_picture):
            if is_attendance_event(event):
                yield event

    def count_acs_events(self, start, end, major=MAJOR_EVENT, minor=0):
        """Total matching events, via a cheap one-row query."""
        offset = self.tz_offset
        body = {'AcsEventCond': {
            'searchID': uuid.uuid4().hex[:16],
            'searchResultPosition': 0,
            'maxResults': 1,
            'major': int(major),
            'minor': int(minor),
            'startTime': format_device_datetime(start, offset),
            'endTime': format_device_datetime(end, offset),
        }}
        envelope = (self.post('/ISAPI/AccessControl/AcsEvent?format=json',
                              json_body=body) or {}).get('AcsEvent', {})
        return _as_int(envelope.get('totalMatches')) or 0

    def parse_acs_event(self, event):
        """Normalise one raw ``AcsEvent`` record for the Odoo layer.

        ``serial_no`` is monotonic per device and is the dedupe key — punches
        collide within a single second, so timestamps are not usable for that.
        """
        offset = self._tz_offset
        return {
            'employee_no': _as_str(event.get('employeeNoString')
                                   or event.get('employeeNo')),
            'name': event.get('name') or '',
            'punch_time': to_odoo_datetime(event.get('time'),
                                           default_offset=offset),
            'punch_time_raw': event.get('time'),
            'serial_no': _as_int(event.get('serialNo')),
            'major': _as_int(event.get('major')),
            'minor': _as_int(event.get('minor')),
            'card_no': _as_str(event.get('cardNo')),
            'card_type': _as_int(event.get('cardType')),
            'card_reader_no': _as_int(event.get('cardReaderNo')),
            'door_no': _as_int(event.get('doorNo')),
            # The *configured* verification policy, not the method actually
            # used: the reference device reports 'faceOrFpOrCardOrPw' whichever
            # way the person authenticated. Do not present it as "verified by".
            'verify_mode': event.get('currentVerifyMode') or '',
            'attendance_status': _normalise_attendance_status(
                event.get('attendanceStatus')),
            'user_type': event.get('userType') or '',
            'mask': event.get('mask') or '',
            'picture_url': event.get('pictureURL') or '',
            # The only trustworthy hint at *how* the person authenticated:
            # the device attaches a face bounding box when it recognised a
            # face. currentVerifyMode cannot be used for this — it reports the
            # configured policy, identically for every punch.
            'has_face_rect': bool(event.get('FaceRect')),
        }

    # ── users ───────────────────────────────────────────────────────────────
    def iter_users(self, page_size=MAX_PAGE_SIZE, fuzzy=None):
        """Yield every enrolled user record."""
        condition = {}
        if fuzzy:
            condition['fuzzySearch'] = str(fuzzy)[:128]
        return self.search_paged(
            '/ISAPI/AccessControl/UserInfo/Search?format=json',
            cond_key='UserInfoSearchCond', envelope_key='UserInfoSearch',
            list_key='UserInfo', condition=condition, page_size=page_size)

    def parse_user(self, user):
        """Normalise one ``UserInfo`` record.

        ``employee_no`` stays a string: the device allows up to 32 characters
        of any type, so casting to int corrupts alphanumeric IDs.
        """
        valid = user.get('Valid') or {}
        return {
            'employee_no': _as_str(user.get('employeeNo')),
            'name': user.get('name') or '',
            'user_type': user.get('userType') or 'normal',
            'gender': user.get('gender') or 'unknown',
            'has_password': bool(user.get('password')),
            'num_of_face': _as_int(user.get('numOfFace')) or 0,
            'num_of_fp': _as_int(user.get('numOfFP')) or 0,
            'num_of_card': _as_int(user.get('numOfCard')) or 0,
            'group_id': _as_int(user.get('groupId')),
            'door_right': user.get('doorRight') or '',
            'face_url': user.get('faceURL') or '',
            'valid_enabled': _as_bool(valid.get('enable')),
            'valid_begin': to_odoo_datetime(valid.get('beginTime'),
                                            default_offset=self._tz_offset),
            'valid_end': to_odoo_datetime(valid.get('endTime'),
                                          default_offset=self._tz_offset),
        }

    def create_user(self, employee_no, name, valid_from=None, valid_to=None,
                    door_right='1', door_no=1, plan_template_no='1',
                    user_type='normal'):
        """Enrol a user. ``Valid`` is mandatory — omitting it fails with
        ``MessageParametersLack``, verified live 2026-07-28."""
        valid_from = valid_from or datetime(2020, 1, 1)
        valid_to = valid_to or datetime(2037, 1, 1)
        body = {'UserInfo': {
            'employeeNo': str(employee_no)[:32],
            'name': (name or '')[:32],
            'userType': user_type,
            'Valid': {
                'enable': True,
                'beginTime': valid_from.strftime('%Y-%m-%dT%H:%M:%S'),
                'endTime': valid_to.strftime('%Y-%m-%dT%H:%M:%S'),
                'timeType': 'local',
            },
            'doorRight': str(door_right),
            'RightPlan': [{'doorNo': int(door_no),
                          'planTemplateNo': str(plan_template_no)}],
        }}
        return self.post('/ISAPI/AccessControl/UserInfo/Record?format=json',
                         json_body=body)

    def modify_user(self, employee_no, **fields_to_update):
        """Partial update — only send what changed."""
        body = {'UserInfo': dict(fields_to_update, employeeNo=str(employee_no)[:32])}
        return self.put('/ISAPI/AccessControl/UserInfo/Modify?format=json',
                        json_body=body)

    def delete_user(self, employee_no):
        body = {'UserInfoDelCond': {
            'EmployeeNoList': [{'employeeNo': str(employee_no)[:32]}]}}
        return self.put('/ISAPI/AccessControl/UserInfo/Delete?format=json',
                        json_body=body)

    def user_exists(self, employee_no):
        body = {'UserInfoSearchCond': {
            'searchID': uuid.uuid4().hex[:16], 'searchResultPosition': 0,
            'maxResults': 1,
            'EmployeeNoList': [{'employeeNo': str(employee_no)[:32]}]}}
        envelope = (self.post('/ISAPI/AccessControl/UserInfo/Search?format=json',
                              json_body=body) or {}).get('UserInfoSearch', {})
        return _as_int(envelope.get('totalMatches') or 0) > 0

    def count_users(self):
        """Total enrolled users, via a cheap one-row query."""
        body = {'UserInfoSearchCond': {
            'searchID': uuid.uuid4().hex[:16],
            'searchResultPosition': 0,
            'maxResults': 1,
        }}
        envelope = (self.post('/ISAPI/AccessControl/UserInfo/Search?format=json',
                              json_body=body) or {}).get('UserInfoSearch', {})
        return _as_int(envelope.get('totalMatches')) or 0

    # ── face ────────────────────────────────────────────────────────────────
    def upload_face(self, employee_no, image_bytes, name='', fdid='1',
                    face_lib_type='blackFD', filename='face.jpg'):
        """Attach a face photo to an already-enrolled user.

        Verified live 2026-07-28 on an ACS (access-control) device: the
        camera-style ``Intelligent/FDLib/FDSetUp`` endpoint is for library
        management only and returns ``methodNotAllowed`` here; this is the
        correct path for this device class. ``FPID`` is the user's
        ``employeeNo`` — the user must already exist (``create_user`` first)
        or this fails with ``employeeNoNotExist``. If a face is already
        enrolled, this fails with ``deviceUserAlreadyExistFace`` — delete the
        existing one before re-uploading.
        """
        record = json.dumps({
            'faceLibType': face_lib_type, 'FDID': str(fdid),
            'FPID': str(employee_no)[:32], 'name': (name or '')[:48],
        })
        boundary = uuid.uuid4().hex
        parts = []
        parts.append(
            ('--%s\r\nContent-Disposition: form-data; name="FaceDataRecord"\r\n'
             'Content-Type: application/json\r\n\r\n%s\r\n' % (boundary, record)
             ).encode('utf-8'))
        parts.append(
            ('--%s\r\nContent-Disposition: form-data; name="img"; '
             'filename="%s"\r\nContent-Type: image/jpeg\r\n\r\n'
             % (boundary, filename)).encode('utf-8'))
        parts.append(image_bytes)
        parts.append(('\r\n--%s--\r\n' % boundary).encode('utf-8'))
        body = b''.join(parts)

        path = ('/ISAPI/Intelligent/FDLib/FaceDataRecord?format=json'
                '&FDID=%s&faceLibType=%s' % (fdid, face_lib_type))
        headers = {'Content-Type': 'multipart/form-data; boundary=%s' % boundary}
        response = self.session.request(
            'POST', self.base_url + path, data=body, headers=headers,
            timeout=self.timeout)
        payload = self._decode(response)
        self._check_status(payload, path)
        return payload

    def delete_face(self, employee_no, fdid='1', face_lib_type='blackFD'):
        body = {'FaceDataDelCond': {'faceLibType': face_lib_type,
                                    'FDID': str(fdid),
                                    'FPID': [str(employee_no)[:32]]}}
        return self.put('/ISAPI/Intelligent/FDLib/FDSearch/Delete?format=json',
                        json_body=body)

    # ── card ────────────────────────────────────────────────────────────────
    def create_card(self, employee_no, card_no, card_type='normalCard'):
        """Enrol a card. Verified shape 2026-07-28 (posting against a
        non-existent employeeNo returns employeeNoNotExist)."""
        body = {'CardInfo': {'employeeNo': str(employee_no)[:32],
                            'cardNo': str(card_no)[:20], 'cardType': card_type}}
        return self.post('/ISAPI/AccessControl/CardInfo/Record?format=json',
                         json_body=body)

    def delete_card(self, card_no):
        body = {'CardInfoDelCond': {'CardNoList': [{'cardNo': str(card_no)[:20]}]}}
        return self.put('/ISAPI/AccessControl/CardInfo/Delete?format=json',
                        json_body=body)

    # ── fingerprint ─────────────────────────────────────────────────────────
    def capture_fingerprint(self, finger_no=1, timeout=20):
        """Ask the device to capture one fingerprint interactively.

        This blocks on the device side waiting for a physical finger touch —
        call with a generous timeout and tell the user to place their finger
        on the device now. Capabilities verified live; the capture flow itself
        has not yet been exercised end-to-end.
        """
        body = {'CaptureFingerPrintCond': {'fingerNo': int(finger_no)}}
        return self.post('/ISAPI/AccessControl/CaptureFingerPrint?format=json',
                         json_body=body, timeout=timeout)

    def delete_fingerprint(self, employee_no, finger_no=None):
        cond = {'employeeNo': str(employee_no)[:32]}
        if finger_no is not None:
            cond['fingerNo'] = int(finger_no)
        return self.put('/ISAPI/AccessControl/FingerPrint/Delete?format=json',
                        json_body={'FingerPrintDelCond': cond})

    # ── door ────────────────────────────────────────────────────────────────
    def door_control(self, door_no=1, command='open'):
        """Remotely ``open``, ``close`` or ``alwaysOpen`` a door."""
        body = ('<RemoteControlDoor version="2.0" '
                'xmlns="http://www.isapi.org/ver20/XMLSchema">'
                '<cmd>%s</cmd></RemoteControlDoor>' % command)
        return self.put('/ISAPI/AccessControl/RemoteControl/door/%s'
                        % int(door_no), xml_body=body)


# ── small coercions ──────────────────────────────────────────────────────────
def _as_int(value):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError, AttributeError):
        return None


def _as_str(value):
    if value is None:
        return ''
    return str(value).strip()


def _as_bool(value):
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() == 'true'


def _flag(caps, name):
    value = (caps or {}).get(name)
    if isinstance(value, str):
        return value.strip().lower() == 'true'
    return bool(value)


def is_attendance_event(event):
    """True when a raw ``AcsEvent`` record is an actual person authenticating.

    Identified by the presence of an employee rather than by ``minor`` code:
    door-open/close companions and system events carry none, and the exact
    ``minor`` values vary across the Hikvision range.
    """
    if not isinstance(event, dict):
        return False
    if _as_int(event.get('major')) != MAJOR_EVENT:
        return False
    return bool(_as_str(event.get('employeeNoString')
                        or event.get('employeeNo')))


def _normalise_attendance_status(value):
    """Map ``attendanceStatus`` onto the documented enum, case-insensitively.

    Hikvision itself is inconsistent here — ``overtimeIn`` against
    ``overTimeOut`` — so never compare raw strings.
    """
    text = _as_str(value)
    if not text:
        return 'undefined'
    lowered = text.lower()
    for known in ATTENDANCE_STATUSES:
        if known.lower() == lowered:
            return known
    return text
