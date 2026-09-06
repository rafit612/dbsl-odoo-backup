# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit
#
################################################################################
"""Unit tests for the ISAPI transport layer.

Every fixture below is a real response captured from a DS-K1T320EFWX
(firmware V3.5.2) on 2026-07-27, so these run in CI without hardware while
still exercising the shapes the device actually sends.
"""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from ..models.hikvision_isapi import (
    ATTENDANCE_STATUSES,
    MAX_PAGE_SIZE,
    HikvisionAuthError,
    HikvisionConnectionError,
    HikvisionISAPI,
    HikvisionNotSupported,
    HikvisionResponseError,
    format_device_datetime,
    is_attendance_event,
    parse_device_datetime,
    parse_device_timezone,
    parse_xml,
    to_odoo_datetime,
    xml_to_dict,
)

DEVICE_INFO_XML = """<?xml version="1.0" encoding="UTF-8"?>
<DeviceInfo version="2.0" xmlns="http://www.isapi.org/ver20/XMLSchema">
<deviceName>Access Controller</deviceName>
<model>DS-K1T320EFWX</model>
<serialNumber>DS-K1T320EFWX20240401V030502ENFG1948136</serialNumber>
<macAddress>04:03:12:2d:03:23</macAddress>
<firmwareVersion>V3.5.2</firmwareVersion>
<deviceType>ACS</deviceType>
<localZoneNum>0</localZoneNum>
<alarmOutNum>0</alarmOutNum>
<electroLockNum>1</electroLockNum>
</DeviceInfo>"""

TIME_XML = """<?xml version="1.0" encoding="UTF-8"?>
<Time version="2.0" xmlns="http://www.isapi.org/ver20/XMLSchema">
<timeMode>manual</timeMode>
<localTime>2026-07-27T23:43:52+08:00</localTime>
<timeZone>CST-8:00:00</timeZone>
</Time>"""

NOT_SUPPORT_JSON = {
    "statusCode": 4, "statusString": "Invalid Operation",
    "subStatusCode": "notSupport", "errorCode": 1073741825,
    "errorMsg": "notSupport",
}

DEVICE_BUSY_JSON = {
    "statusCode": 2, "statusString": "Device Busy",
    "subStatusCode": "deviceBusy", "errorMsg": "deviceBusy",
}

# One real punch, captured live on 2026-07-27. Three major=5 records with
# consecutive serialNos; only the middle one names an employee.
DOOR_OPEN_EVENT = {
    "major": 5, "minor": 21, "time": "2026-07-27T23:56:01+08:00",
    "doorNo": 1, "serialNo": 30, "currentVerifyMode": "invalid",
    "mask": "unknown",
}

AUTH_EVENT = {
    "major": 5, "minor": 38, "time": "2026-07-27T23:56:01+08:00",
    "cardType": 1, "name": "rafit", "cardReaderNo": 1, "doorNo": 1,
    "employeeNoString": "1", "serialNo": 29, "userType": "normal",
    "currentVerifyMode": "faceOrFpOrCardOrPw", "mask": "unknown",
}

DOOR_CLOSE_EVENT = {
    "major": 5, "minor": 22, "time": "2026-07-27T23:56:06+08:00",
    "doorNo": 1, "serialNo": 31, "currentVerifyMode": "invalid",
    "mask": "unknown",
}

USER_JSON = {
    "employeeNo": "1", "name": "rafit", "userType": "normal",
    "Valid": {"enable": False, "beginTime": "2026-07-27T00:00:00",
              "endTime": "2036-07-26T23:59:59", "timeType": "local"},
    "password": "", "doorRight": "1", "gender": "unknown",
    "numOfCard": 0, "numOfFP": 1, "numOfFace": 1, "groupId": 1,
    "faceURL": "http://192.168.10.89/LOCALS/pic/enrlFace/0/0000000001.jpg",
}


class _FakeResponse:
    def __init__(self, body, status_code=200):
        self.text = body if isinstance(body, str) else __import__('json').dumps(body)
        self.status_code = status_code


@tagged('post_install', '-at_install')
class TestHikvisionHelpers(TransactionCase):
    """Pure functions — parsing, timezone maths, coercion."""

    def test_xml_namespace_is_stripped(self):
        parsed = parse_xml(DEVICE_INFO_XML)
        self.assertIn('DeviceInfo', parsed)
        self.assertEqual(parsed['DeviceInfo']['model'], 'DS-K1T320EFWX')

    def test_xml_repeated_tags_become_a_list(self):
        xml = '<Root><Item>a</Item><Item>b</Item></Root>'
        self.assertEqual(parse_xml(xml)['Root']['Item'], ['a', 'b'])

    def test_xml_attributes_are_prefixed(self):
        node = parse_xml('<Root><portNo min="0" max="65535"/></Root>')['Root']
        self.assertEqual(node['portNo']['@min'], '0')
        self.assertEqual(node['portNo']['@max'], '65535')

    def test_malformed_xml_raises(self):
        with self.assertRaises(Exception):
            parse_xml('<Root><unclosed>')

    def test_posix_timezone_sign_is_inverted(self):
        """'CST-8:00:00' is UTC+8, matching the '+08:00' on localTime.

        Reading it as UTC-8 would shift every punch by sixteen hours.
        """
        self.assertEqual(parse_device_timezone('CST-8:00:00'),
                         timedelta(hours=8))
        self.assertEqual(parse_device_timezone('CST-6:00:00'),
                         timedelta(hours=6))
        self.assertEqual(parse_device_timezone('CST+5:00:00'),
                         timedelta(hours=-5))

    def test_timezone_agrees_with_localtime_offset(self):
        payload = parse_xml(TIME_XML)['Time']
        from_string = parse_device_timezone(payload['timeZone'])
        from_stamp = parse_device_datetime(payload['localTime']).utcoffset()
        self.assertEqual(from_string, from_stamp)

    def test_timezone_handles_junk(self):
        self.assertIsNone(parse_device_timezone(''))
        self.assertIsNone(parse_device_timezone(None))
        self.assertIsNone(parse_device_timezone('nonsense'))

    def test_parse_datetime_variants(self):
        self.assertEqual(
            parse_device_datetime('2026-07-27T23:43:52+08:00').utcoffset(),
            timedelta(hours=8))
        self.assertEqual(
            parse_device_datetime('2026-07-27T15:43:52Z').utcoffset(),
            timedelta(0))
        # A naive stamp adopts the supplied device offset.
        naive = parse_device_datetime('2026-07-27T00:00:00',
                                      default_offset=timedelta(hours=6))
        self.assertEqual(naive.utcoffset(), timedelta(hours=6))
        self.assertIsNone(parse_device_datetime(''))
        self.assertIsNone(parse_device_datetime('not-a-date'))

    def test_to_odoo_datetime_converts_to_naive_utc(self):
        """A +08:00 stamp must land in UTC, naive, for Odoo storage."""
        result = to_odoo_datetime('2026-07-27T23:43:52+08:00')
        self.assertEqual(result, datetime(2026, 7, 27, 15, 43, 52))
        self.assertIsNone(result.tzinfo)

    def test_device_and_site_offset_disagreement(self):
        """The real hazard: device on UTC+8, site on UTC+6.

        The same wall-clock reading must not collapse to the same instant.
        """
        as_device = to_odoo_datetime('2026-07-27T09:00:00+08:00')
        as_site = to_odoo_datetime('2026-07-27T09:00:00+06:00')
        self.assertEqual(as_site - as_device, timedelta(hours=2))

    def test_format_datetime_carries_an_explicit_offset(self):
        moment = datetime(2026, 7, 27, 9, 0, 0, tzinfo=timezone.utc)
        self.assertEqual(
            format_device_datetime(moment, timedelta(hours=6)),
            '2026-07-27T15:00:00+06:00')
        self.assertIsNone(format_device_datetime(None))

    def test_format_datetime_round_trips(self):
        moment = datetime(2026, 7, 27, 9, 30, 0, tzinfo=timezone.utc)
        text = format_device_datetime(moment, timedelta(hours=8))
        self.assertEqual(parse_device_datetime(text), moment)


@tagged('post_install', '-at_install')
class TestHikvisionClient(TransactionCase):
    """Request handling, error mapping and pagination."""

    def setUp(self):
        super().setUp()
        self.api = HikvisionISAPI('192.168.10.89', username='admin',
                                  password='secret', max_retries=0)

    def _reply(self, *bodies):
        """Patch the session so successive calls return successive bodies."""
        responses = [_FakeResponse(b) for b in bodies]
        return patch.object(type(self.api.session), 'request',
                            side_effect=responses)

    def test_base_url_omits_the_default_port(self):
        self.assertEqual(
            HikvisionISAPI('10.0.0.1', port=80).base_url, 'http://10.0.0.1')
        self.assertEqual(
            HikvisionISAPI('10.0.0.1', port=8080).base_url,
            'http://10.0.0.1:8080')
        self.assertEqual(
            HikvisionISAPI('10.0.0.1', port=443, use_https=True).base_url,
            'https://10.0.0.1')

    def test_missing_host_is_rejected(self):
        with self.assertRaises(HikvisionConnectionError):
            HikvisionISAPI('')

    def test_device_info_parses(self):
        with self._reply(DEVICE_INFO_XML):
            info = self.api.device_info()
        self.assertEqual(info['serialNumber'],
                         'DS-K1T320EFWX20240401V030502ENFG1948136')
        self.assertEqual(info['electroLockNum'], '1')

    def test_error_body_on_http_200_still_raises(self):
        """The central trap: Hikvision reports failure with a 200 status."""
        with self._reply(NOT_SUPPORT_JSON):
            with self.assertRaises(HikvisionNotSupported):
                self.api.get('/ISAPI/System/Network/ISUP')

    def test_not_supported_is_a_response_error(self):
        """So callers may catch the broad class when they do not care why."""
        self.assertTrue(issubclass(HikvisionNotSupported,
                                   HikvisionResponseError))

    def test_error_details_are_preserved(self):
        with self._reply(NOT_SUPPORT_JSON):
            with self.assertRaises(HikvisionResponseError) as caught:
                self.api.get('/ISAPI/whatever')
        self.assertEqual(caught.exception.status_code, 4)
        self.assertEqual(caught.exception.sub_status, 'notSupport')
        self.assertEqual(caught.exception.error_code, 1073741825)

    def test_success_envelope_does_not_raise(self):
        with self._reply({"statusCode": 1, "statusString": "OK",
                          "subStatusCode": "ok"}):
            self.assertEqual(self.api.put('/ISAPI/System/time')['statusCode'], 1)

    def test_unrelated_status_code_field_is_not_an_error(self):
        """Only a real ResponseStatus (code + string) counts as failure."""
        with self._reply({"Thing": {"statusCode": 7}}):
            self.assertEqual(self.api.get('/x')['Thing']['statusCode'], 7)

    def test_device_busy_is_retried_then_succeeds(self):
        self.api.max_retries = 1
        with patch.object(type(self.api.session), 'request',
                          side_effect=[_FakeResponse(DEVICE_BUSY_JSON),
                                       _FakeResponse(DEVICE_INFO_XML)]):
            with patch('time.sleep'):
                info = self.api.device_info()
        self.assertEqual(info['model'], 'DS-K1T320EFWX')

    def test_401_raises_auth_error_without_retrying(self):
        """Retrying bad credentials only pushes the account toward lockout."""
        with patch.object(type(self.api.session), 'request',
                          return_value=_FakeResponse('', 401)) as request:
            self.api.max_retries = 3
            with self.assertRaises(HikvisionAuthError):
                self.api.device_info()
        self.assertEqual(request.call_count, 1)

    def test_device_time_reports_offset(self):
        with self._reply(TIME_XML):
            moment, tz_string, offset = self.api.device_time()
        self.assertEqual(tz_string, 'CST-8:00:00')
        self.assertEqual(offset, timedelta(hours=8))
        self.assertEqual(moment.hour, 23)

    def test_capabilities_are_cached(self):
        caps = '<AccessControl><isSupportUserInfo>true</isSupportUserInfo>' \
               '<isSupportNFCCfg>false</isSupportNFCCfg></AccessControl>'
        with patch.object(type(self.api.session), 'request',
                          return_value=_FakeResponse(caps)) as request:
            self.assertTrue(self.api.supports('isSupportUserInfo'))
            self.assertFalse(self.api.supports('isSupportNFCCfg'))
            self.assertFalse(self.api.supports('isSupportMissingFlag'))
        self.assertEqual(request.call_count, 1)


@tagged('post_install', '-at_install')
class TestHikvisionPagination(TransactionCase):
    """The 30-row page cap and the MORE/OK/NO MATCH contract."""

    def setUp(self):
        super().setUp()
        self.api = HikvisionISAPI('192.168.10.89', username='admin',
                                  password='secret', max_retries=0)
        self.api._tz_offset = timedelta(hours=8)

    @staticmethod
    def _page(rows, status, total):
        return {"AcsEvent": {"searchID": "x", "totalMatches": total,
                             "responseStatusStrg": status,
                             "numOfMatches": len(rows), "InfoList": rows}}

    def _events(self, start, count):
        return [{"major": 5, "minor": 38, "serialNo": n,
                 "time": "2026-07-27T09:00:00+08:00", "employeeNoString": "1"}
                for n in range(start, start + count)]

    def test_walks_every_page_until_status_leaves_more(self):
        pages = [self._page(self._events(1, 30), 'MORE', 45),
                 self._page(self._events(31, 15), 'OK', 45)]
        with patch.object(type(self.api.session), 'request',
                          side_effect=[_FakeResponse(p) for p in pages]):
            rows = list(self.api.iter_acs_events(
                datetime(2026, 7, 1), datetime(2026, 7, 28)))
        self.assertEqual(len(rows), 45)
        self.assertEqual(rows[-1]['serialNo'], 45)

    def test_no_match_yields_nothing(self):
        empty = {"AcsEvent": {"searchID": "x", "totalMatches": 0,
                              "responseStatusStrg": "NO MATCH",
                              "numOfMatches": 0}}
        with patch.object(type(self.api.session), 'request',
                          return_value=_FakeResponse(empty)):
            rows = list(self.api.iter_acs_events(
                datetime(2026, 7, 1), datetime(2026, 7, 28)))
        self.assertEqual(rows, [])

    def test_more_with_zero_rows_does_not_spin_forever(self):
        """A firmware that says MORE but returns nothing must not hang Odoo."""
        stuck = self._page([], 'MORE', 99)
        with patch.object(type(self.api.session), 'request',
                          return_value=_FakeResponse(stuck)) as request:
            rows = list(self.api.iter_acs_events(
                datetime(2026, 7, 1), datetime(2026, 7, 28)))
        self.assertEqual(rows, [])
        self.assertEqual(request.call_count, 1)

    def test_page_size_is_clamped_to_the_device_cap(self):
        captured = {}

        def _capture(method, url, **kw):
            captured['body'] = __import__('json').loads(kw['data'])
            return _FakeResponse(self._page([], 'OK', 0))

        with patch.object(type(self.api.session), 'request',
                          side_effect=_capture):
            list(self.api.iter_acs_events(
                datetime(2026, 7, 1), datetime(2026, 7, 28), page_size=500))
        self.assertEqual(
            captured['body']['AcsEventCond']['maxResults'], MAX_PAGE_SIZE)

    def test_search_id_is_stable_across_pages(self):
        """The device keys its cursor on searchID; changing it restarts."""
        ids = []

        def _capture(method, url, **kw):
            body = __import__('json').loads(kw['data'])
            ids.append(body['AcsEventCond']['searchID'])
            status = 'MORE' if len(ids) == 1 else 'OK'
            return _FakeResponse(self._page(self._events(len(ids), 30), status, 60))

        with patch.object(type(self.api.session), 'request',
                          side_effect=_capture):
            list(self.api.iter_acs_events(
                datetime(2026, 7, 1), datetime(2026, 7, 28)))
        self.assertEqual(len(ids), 2)
        self.assertEqual(ids[0], ids[1])

    def test_search_bounds_carry_the_device_offset(self):
        captured = {}

        def _capture(method, url, **kw):
            captured['body'] = __import__('json').loads(kw['data'])
            return _FakeResponse(self._page([], 'OK', 0))

        with patch.object(type(self.api.session), 'request',
                          side_effect=_capture):
            list(self.api.iter_acs_events(
                datetime(2026, 7, 1, 0, 0, tzinfo=timezone.utc),
                datetime(2026, 7, 28, 0, 0, tzinfo=timezone.utc)))
        self.assertTrue(
            captured['body']['AcsEventCond']['startTime'].endswith('+08:00'))


@tagged('post_install', '-at_install')
class TestHikvisionRecordMapping(TransactionCase):
    """Normalising raw device records for the Odoo layer."""

    def setUp(self):
        super().setUp()
        self.api = HikvisionISAPI('192.168.10.89', username='admin',
                                  password='secret')
        self.api._tz_offset = timedelta(hours=8)

    def test_event_maps_to_odoo_fields(self):
        parsed = self.api.parse_acs_event({
            "major": 5, "minor": 38, "time": "2026-07-27T09:00:00+08:00",
            "serialNo": 42, "employeeNoString": "1", "name": "rafit",
            "currentVerifyMode": "cardOrFaceOrFp",
            "attendanceStatus": "checkIn", "doorNo": 1, "cardNo": "",
        })
        self.assertEqual(parsed['employee_no'], '1')
        self.assertEqual(parsed['serial_no'], 42)
        self.assertEqual(parsed['punch_time'], datetime(2026, 7, 27, 1, 0))
        self.assertEqual(parsed['attendance_status'], 'checkIn')
        self.assertEqual(parsed['verify_mode'], 'cardOrFaceOrFp')

    def test_alphanumeric_employee_no_survives(self):
        """employeeNo is up to 32 chars of any type — casting to int corrupts it."""
        parsed = self.api.parse_acs_event({"employeeNoString": "EMP-007A",
                                           "serialNo": 1})
        self.assertEqual(parsed['employee_no'], 'EMP-007A')
        self.assertIsInstance(parsed['employee_no'], str)

    def test_employee_no_falls_back_to_numeric_field(self):
        parsed = self.api.parse_acs_event({"employeeNo": 12, "serialNo": 1})
        self.assertEqual(parsed['employee_no'], '12')

    def test_attendance_status_casing_is_normalised(self):
        """Hikvision writes 'overtimeIn' but 'overTimeOut' — never compare raw."""
        for raw, expected in (('checkin', 'checkIn'),
                              ('CHECKOUT', 'checkOut'),
                              ('overtimeout', 'overTimeOut'),
                              ('', 'undefined'),
                              (None, 'undefined')):
            parsed = self.api.parse_acs_event({"attendanceStatus": raw})
            self.assertEqual(parsed['attendance_status'], expected)

    def test_unknown_attendance_status_is_passed_through(self):
        parsed = self.api.parse_acs_event({"attendanceStatus": "futureMode"})
        self.assertEqual(parsed['attendance_status'], 'futureMode')

    def test_documented_statuses_are_all_recognised(self):
        for status in ATTENDANCE_STATUSES:
            parsed = self.api.parse_acs_event({"attendanceStatus": status})
            self.assertEqual(parsed['attendance_status'], status)

    def test_missing_fields_do_not_crash(self):
        parsed = self.api.parse_acs_event({})
        self.assertEqual(parsed['employee_no'], '')
        self.assertIsNone(parsed['punch_time'])
        self.assertIsNone(parsed['serial_no'])

    def test_user_maps_to_odoo_fields(self):
        parsed = self.api.parse_user(USER_JSON)
        self.assertEqual(parsed['employee_no'], '1')
        self.assertEqual(parsed['name'], 'rafit')
        self.assertEqual(parsed['num_of_face'], 1)
        self.assertEqual(parsed['num_of_fp'], 1)
        self.assertEqual(parsed['num_of_card'], 0)
        self.assertFalse(parsed['has_password'])
        self.assertFalse(parsed['valid_enabled'])

    def test_user_valid_window_uses_the_device_offset(self):
        """'2026-07-27T00:00:00' is bare — it must adopt the device's UTC+8."""
        parsed = self.api.parse_user(USER_JSON)
        self.assertEqual(parsed['valid_begin'], datetime(2026, 7, 26, 16, 0))

    def test_verify_mode_is_the_configured_policy(self):
        """The device reports its policy, not the method actually used."""
        parsed = self.api.parse_acs_event(AUTH_EVENT)
        self.assertEqual(parsed['verify_mode'], 'faceOrFpOrCardOrPw')


@tagged('post_install', '-at_install')
class TestHikvisionAttendanceFilter(TransactionCase):
    """One punch emits three major=5 records; only one is attendance.

    Captured live on 2026-07-27: serialNo 29/30/31 are a single authentication
    by employee '1', bracketed by anonymous door-open and door-close events.
    """

    def setUp(self):
        super().setUp()
        self.api = HikvisionISAPI('192.168.10.89', username='admin',
                                  password='secret', max_retries=0)
        self.api._tz_offset = timedelta(hours=8)

    def test_only_the_authentication_record_counts(self):
        self.assertTrue(is_attendance_event(AUTH_EVENT))
        self.assertFalse(is_attendance_event(DOOR_OPEN_EVENT))
        self.assertFalse(is_attendance_event(DOOR_CLOSE_EVENT))

    def test_non_event_majors_are_excluded(self):
        self.assertFalse(is_attendance_event(
            {"major": 3, "minor": 112, "employeeNoString": "1"}))

    def test_junk_is_excluded(self):
        for junk in ({}, None, [], "event", {"major": 5}):
            self.assertFalse(is_attendance_event(junk))

    def test_a_single_punch_yields_exactly_one_row(self):
        """The regression this guards: three rows per punch, treble hours."""
        page = {"AcsEvent": {"searchID": "x", "totalMatches": 3,
                             "responseStatusStrg": "OK", "numOfMatches": 3,
                             "InfoList": [DOOR_OPEN_EVENT, AUTH_EVENT,
                                          DOOR_CLOSE_EVENT]}}
        with patch.object(type(self.api.session), 'request',
                          return_value=_FakeResponse(page)):
            rows = list(self.api.iter_attendance_events(
                datetime(2026, 7, 1), datetime(2026, 7, 28)))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['serialNo'], 29)
        self.assertEqual(self.api.parse_acs_event(rows[0])['employee_no'], '1')

    def test_serial_no_differs_across_the_companion_events(self):
        """So deduping on serialNo alone would keep all three."""
        serials = {e['serialNo'] for e in
                   (DOOR_OPEN_EVENT, AUTH_EVENT, DOOR_CLOSE_EVENT)}
        self.assertEqual(len(serials), 3)

    def test_attendance_status_absent_on_this_firmware(self):
        """Device sends no attendanceStatus, so direction must come from Odoo."""
        self.assertNotIn('attendanceStatus', AUTH_EVENT)
        parsed = self.api.parse_acs_event(AUTH_EVENT)
        self.assertEqual(parsed['attendance_status'], 'undefined')
