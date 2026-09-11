# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit
#
################################################################################
"""User, face, card and fingerprint enrolment (Phase 5).

Every request shape here was verified against the live reference device
without ever disturbing its real enrolled data — duplicate/missing-user
errors were provoked deliberately to confirm field names, then the module
never needed to overwrite anything real. See docs/ISAPI_REFERENCE.md.
"""

from unittest.mock import MagicMock, patch

from odoo.tests import TransactionCase, tagged

from ..models.hikvision_isapi import (
    HikvisionISAPI,
    HikvisionNotSupported,
    HikvisionResponseError,
)

OK = {"statusCode": 1, "statusString": "OK", "subStatusCode": "ok"}
NOT_EXIST = {"statusCode": 6, "statusString": "Invalid Content",
             "subStatusCode": "employeeNoNotExist", "errorCode": 1610637343,
             "errorMsg": "checkEmployeeNo"}
ALREADY_EXISTS = {"statusCode": 6, "statusString": "Invalid Content",
                  "subStatusCode": "employeeNoAlreadyExist",
                  "errorCode": 1610637344, "errorMsg": "checkUser"}
FACE_ALREADY_EXISTS = {"statusCode": 6, "statusString": "Invalid Content",
                       "subStatusCode": "deviceUserAlreadyExistFace",
                       "errorCode": 1610641412, "errorMsg": "saveFacePic"}


class _FakeResponse:
    def __init__(self, body):
        import json
        self.text = json.dumps(body)
        self.status_code = 200


@tagged('post_install', '-at_install')
class TestIsapiUserCrud(TransactionCase):

    def setUp(self):
        super().setUp()
        self.api = HikvisionISAPI('10.0.0.1', username='admin',
                                  password='secret', max_retries=0)

    def _reply(self, body):
        return patch.object(type(self.api.session), 'request',
                            return_value=_FakeResponse(body))

    def test_create_user_sends_mandatory_valid_block(self):
        """Omitting Valid fails live with MessageParametersLack — never send
        a body without it."""
        captured = {}

        def _capture(method, url, **kw):
            import json
            captured['body'] = json.loads(kw['data'])
            return _FakeResponse(OK)

        with patch.object(type(self.api.session), 'request', side_effect=_capture):
            self.api.create_user('42', 'Jane Doe')
        self.assertIn('Valid', captured['body']['UserInfo'])
        self.assertTrue(captured['body']['UserInfo']['Valid']['enable'])

    def test_create_user_truncates_long_fields(self):
        captured = {}

        def _capture(method, url, **kw):
            import json
            captured['body'] = json.loads(kw['data'])
            return _FakeResponse(OK)

        with patch.object(type(self.api.session), 'request', side_effect=_capture):
            self.api.create_user('x' * 50, 'y' * 50)
        self.assertEqual(len(captured['body']['UserInfo']['employeeNo']), 32)
        self.assertEqual(len(captured['body']['UserInfo']['name']), 32)

    def test_duplicate_employee_no_raises_the_specific_error(self):
        with self._reply(ALREADY_EXISTS):
            with self.assertRaises(HikvisionResponseError) as caught:
                self.api.create_user('1', 'Existing')
        self.assertEqual(caught.exception.sub_status, 'employeeNoAlreadyExist')

    def test_modify_user_sends_only_changed_fields(self):
        captured = {}

        def _capture(method, url, **kw):
            import json
            captured['body'] = json.loads(kw['data'])
            return _FakeResponse(OK)

        with patch.object(type(self.api.session), 'request', side_effect=_capture):
            self.api.modify_user('1', name='New Name')
        self.assertEqual(captured['body']['UserInfo'],
                         {'name': 'New Name', 'employeeNo': '1'})

    def test_delete_user(self):
        captured = {}

        def _capture(method, url, **kw):
            import json
            captured['body'] = json.loads(kw['data'])
            captured['method'] = method
            return _FakeResponse(OK)

        with patch.object(type(self.api.session), 'request', side_effect=_capture):
            self.api.delete_user('1')
        self.assertEqual(captured['method'], 'PUT')
        self.assertEqual(
            captured['body']['UserInfoDelCond']['EmployeeNoList'],
            [{'employeeNo': '1'}])

    def test_user_exists_true_and_false(self):
        found = {"UserInfoSearch": {"totalMatches": 1}}
        empty = {"UserInfoSearch": {"totalMatches": 0}}
        with self._reply(found):
            self.assertTrue(self.api.user_exists('1'))
        with self._reply(empty):
            self.assertFalse(self.api.user_exists('999'))


@tagged('post_install', '-at_install')
class TestIsapiCard(TransactionCase):

    def setUp(self):
        super().setUp()
        self.api = HikvisionISAPI('10.0.0.1', username='admin',
                                  password='secret', max_retries=0)

    def _reply(self, body):
        return patch.object(type(self.api.session), 'request',
                            return_value=_FakeResponse(body))

    def test_create_card_shape(self):
        captured = {}

        def _capture(method, url, **kw):
            import json
            captured['body'] = json.loads(kw['data'])
            captured['url'] = url
            return _FakeResponse(OK)

        with patch.object(type(self.api.session), 'request', side_effect=_capture):
            self.api.create_card('1', '1234567890')
        self.assertEqual(captured['body']['CardInfo']['employeeNo'], '1')
        self.assertEqual(captured['body']['CardInfo']['cardNo'], '1234567890')
        self.assertIn('CardInfo/Record', captured['url'])

    def test_card_for_unknown_employee_raises(self):
        """Verified live: posting against a non-existent employeeNo returns
        this exact error — confirms the field shape without writing data."""
        with self._reply(NOT_EXIST):
            with self.assertRaises(HikvisionResponseError) as caught:
                self.api.create_card('999', '1234567890')
        self.assertEqual(caught.exception.sub_status, 'employeeNoNotExist')

    def test_card_number_length_is_capped(self):
        captured = {}

        def _capture(method, url, **kw):
            import json
            captured['body'] = json.loads(kw['data'])
            return _FakeResponse(OK)

        with patch.object(type(self.api.session), 'request', side_effect=_capture):
            self.api.create_card('1', '1' * 30)
        self.assertEqual(len(captured['body']['CardInfo']['cardNo']), 20)

    def test_delete_card(self):
        captured = {}

        def _capture(method, url, **kw):
            import json
            captured['body'] = json.loads(kw['data'])
            return _FakeResponse(OK)

        with patch.object(type(self.api.session), 'request', side_effect=_capture):
            self.api.delete_card('1234567890')
        self.assertEqual(
            captured['body']['CardInfoDelCond']['CardNoList'],
            [{'cardNo': '1234567890'}])


@tagged('post_install', '-at_install')
class TestIsapiFace(TransactionCase):

    def setUp(self):
        super().setUp()
        self.api = HikvisionISAPI('10.0.0.1', username='admin',
                                  password='secret', max_retries=0)

    def test_upload_face_uses_the_acs_endpoint_not_fdsetup(self):
        """FDSetUp is library management on this device class and returns
        methodNotAllowed for a face record — must use FaceDataRecord."""
        captured = {}

        def _capture(method, url, **kw):
            captured['url'] = url
            captured['method'] = method
            captured['body'] = kw.get('data')
            return _FakeResponse(OK)

        with patch.object(type(self.api.session), 'request', side_effect=_capture):
            self.api.upload_face('1', b'\xff\xd8\xfffakejpeg', name='rafit')
        self.assertIn('FaceDataRecord', captured['url'])
        self.assertNotIn('FDSetUp', captured['url'])
        self.assertEqual(captured['method'], 'POST')

    def test_upload_face_multipart_contains_fpid_as_employee_no(self):
        """FPID is the employeeNo — verified live via employeeNoNotExist."""
        captured = {}

        def _capture(method, url, **kw):
            captured['body'] = kw.get('data')
            return _FakeResponse(OK)

        with patch.object(type(self.api.session), 'request', side_effect=_capture):
            self.api.upload_face('42', b'jpegbytes', name='Jane')
        body = captured['body']
        self.assertIn(b'"FPID": "42"', body)
        self.assertIn(b'jpegbytes', body)

    def test_face_already_exists_is_a_distinct_error(self):
        """Confirms the shape is right without ever needing to actually
        overwrite a real enrolled face to prove it."""
        with patch.object(type(self.api.session), 'request',
                          return_value=_FakeResponse(FACE_ALREADY_EXISTS)):
            with self.assertRaises(HikvisionResponseError) as caught:
                self.api.upload_face('1', b'jpeg', name='rafit')
        self.assertEqual(caught.exception.sub_status, 'deviceUserAlreadyExistFace')

    def test_face_for_unknown_employee_raises(self):
        with patch.object(type(self.api.session), 'request',
                          return_value=_FakeResponse(NOT_EXIST)):
            with self.assertRaises(HikvisionResponseError) as caught:
                self.api.upload_face('999', b'jpeg')
        self.assertEqual(caught.exception.sub_status, 'employeeNoNotExist')

    def test_delete_face_shape(self):
        captured = {}

        def _capture(method, url, **kw):
            import json
            captured['body'] = json.loads(kw['data'])
            return _FakeResponse(OK)

        with patch.object(type(self.api.session), 'request', side_effect=_capture):
            self.api.delete_face('1')
        self.assertEqual(
            captured['body']['FaceDataDelCond']['FPID'], ['1'])


@tagged('post_install', '-at_install')
class TestIsapiFingerprint(TransactionCase):

    def setUp(self):
        super().setUp()
        self.api = HikvisionISAPI('10.0.0.1', username='admin',
                                  password='secret', max_retries=0)

    def test_capture_fingerprint_shape(self):
        captured = {}

        def _capture(method, url, **kw):
            import json
            captured['body'] = json.loads(kw['data'])
            captured['timeout'] = kw.get('timeout')
            return _FakeResponse(OK)

        with patch.object(type(self.api.session), 'request', side_effect=_capture):
            self.api.capture_fingerprint(finger_no=2, timeout=25)
        self.assertEqual(
            captured['body']['CaptureFingerPrintCond']['fingerNo'], 2)
        self.assertEqual(captured['timeout'], 25)

    def test_capture_not_supported_is_a_hidable_feature(self):
        not_supported = {"statusCode": 4, "statusString": "Invalid Operation",
                         "subStatusCode": "notSupport", "errorMsg": "notSupport"}
        with patch.object(type(self.api.session), 'request',
                          return_value=_FakeResponse(not_supported)):
            with self.assertRaises(HikvisionNotSupported):
                self.api.capture_fingerprint()

    def test_delete_fingerprint_specific_finger(self):
        captured = {}

        def _capture(method, url, **kw):
            import json
            captured['body'] = json.loads(kw['data'])
            return _FakeResponse(OK)

        with patch.object(type(self.api.session), 'request', side_effect=_capture):
            self.api.delete_fingerprint('1', finger_no=3)
        self.assertEqual(
            captured['body']['FingerPrintDelCond'],
            {'employeeNo': '1', 'fingerNo': 3})

    def test_delete_fingerprint_all_fingers(self):
        captured = {}

        def _capture(method, url, **kw):
            import json
            captured['body'] = json.loads(kw['data'])
            return _FakeResponse(OK)

        with patch.object(type(self.api.session), 'request', side_effect=_capture):
            self.api.delete_fingerprint('1')
        self.assertNotIn('fingerNo', captured['body']['FingerPrintDelCond'])


@tagged('post_install', '-at_install')
class TestEmployeeEnrolmentActions(TransactionCase):
    """The hr.employee-level actions: guard rails before any device call."""

    def setUp(self):
        super().setUp()
        self.employee = self.env['hr.employee'].create({'name': 'Jane Doe'})
        self.device = self.env['biometric.device.details'].create({
            'vendor': 'hikvision',
            'name': 'D', 'device_ip': '10.0.0.1', 'device_username': 'admin',
            'device_password': 'x', 'connection_mode': 'direct'})

    def test_face_upload_requires_device_id_num(self):
        with self.assertRaises(Exception) as caught:
            self.employee.action_upload_face_to_device()
        self.assertIn('Device User ID', str(caught.exception))

    def test_face_upload_opens_a_preview_wizard_not_a_direct_call(self):
        """image_1920 is never empty (Odoo fills it with a placeholder
        avatar), so a not-empty check cannot gate this — a human confirming
        the actual displayed photo is what has to gate it instead."""
        self.employee.device_id_num = '1'
        with patch.object(type(self.device), '_get_isapi') as get_api:
            action = self.employee.action_upload_face_to_device()
        get_api.assert_not_called()
        self.assertEqual(action['res_model'], 'hikvision.face.upload.wizard')
        self.assertEqual(action['context']['default_employee_id'], self.employee.id)

    def test_card_enroll_opens_wizard_with_context(self):
        self.employee.device_id_num = '1'
        action = self.employee.action_enroll_card()
        self.assertEqual(action['res_model'], 'hikvision.card.enroll.wizard')
        self.assertEqual(action['context']['default_employee_id'], self.employee.id)
        self.assertEqual(action['context']['default_device_id'], self.device.id)

    def test_no_isapi_device_is_rejected(self):
        self.device.connection_mode = 'push'
        self.employee.device_id_num = '1'
        with self.assertRaises(Exception) as caught:
            self.employee.action_enroll_card()
        self.assertIn('Direct or Hybrid', str(caught.exception))

    def test_fingerprint_capture_requires_device_id_num(self):
        with self.assertRaises(Exception):
            self.employee.action_capture_fingerprint_isapi()


@tagged('post_install', '-at_install')
class TestCardEnrollWizard(TransactionCase):

    def setUp(self):
        super().setUp()
        self.employee = self.env['hr.employee'].create(
            {'name': 'Jane', 'device_id_num': '1'})
        self.device = self.env['biometric.device.details'].create({
            'vendor': 'hikvision',
            'name': 'D', 'device_ip': '10.0.0.1', 'device_username': 'admin',
            'device_password': 'x', 'connection_mode': 'direct'})

    def test_long_card_number_is_rejected_before_any_call(self):
        wizard = self.env['hikvision.card.enroll.wizard'].create({
            'employee_id': self.employee.id, 'device_id': self.device.id,
            'card_no': '1' * 25})
        with patch.object(type(self.device), '_get_isapi') as get_api:
            with self.assertRaises(Exception):
                wizard.action_enroll()
        get_api.assert_not_called()

    def test_successful_enrolment_creates_user_first_if_needed(self):
        wizard = self.env['hikvision.card.enroll.wizard'].create({
            'employee_id': self.employee.id, 'device_id': self.device.id,
            'card_no': '1234567890'})
        fake_api = MagicMock()
        fake_api.user_exists.return_value = False
        fake_api.__enter__ = MagicMock(return_value=fake_api)
        fake_api.__exit__ = MagicMock(return_value=False)
        with patch.object(type(self.device), '_get_isapi', return_value=fake_api):
            wizard.action_enroll()
        fake_api.create_user.assert_called_once()
        fake_api.create_card.assert_called_once_with('1', '1234567890')


@tagged('post_install', '-at_install')
class TestFaceUploadWizard(TransactionCase):
    """The wizard is the actual gate against enrolling a placeholder avatar."""

    # 1x1 PNG. The upload tests need a real photo on the employee: the wizard
    # refuses to enrol someone with no image at all, and whether creating an
    # hr.employee leaves image_1920 empty differs by Odoo version (16 and
    # below leave it unset, later versions fill it in), which made these tests
    # pass or fail purely on the host version. Supplying one here pins the
    # behaviour being tested to the wizard, not to the framework.
    PHOTO = (b'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8'
             b'z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==')

    def setUp(self):
        super().setUp()
        self.employee = self.env['hr.employee'].create(
            {'name': 'Jane', 'device_id_num': '1', 'image_1920': self.PHOTO})
        self.device = self.env['biometric.device.details'].create({
            'vendor': 'hikvision',
            'name': 'D', 'device_ip': '10.0.0.1', 'device_username': 'admin',
            'device_password': 'x', 'connection_mode': 'direct'})

    def _fake_api(self, user_exists=True):
        fake_api = MagicMock()
        fake_api.user_exists.return_value = user_exists
        fake_api.__enter__ = MagicMock(return_value=fake_api)
        fake_api.__exit__ = MagicMock(return_value=False)
        return fake_api

    def test_shows_the_actual_employee_photo(self):
        wizard = self.env['hikvision.face.upload.wizard'].create({
            'employee_id': self.employee.id, 'device_id': self.device.id})
        self.assertEqual(wizard.photo, self.employee.image_1920)

    def test_confirm_creates_user_first_if_new(self):
        wizard = self.env['hikvision.face.upload.wizard'].create({
            'employee_id': self.employee.id, 'device_id': self.device.id})
        fake_api = self._fake_api(user_exists=False)
        with patch.object(type(self.device), '_get_isapi', return_value=fake_api):
            wizard.action_confirm()
        fake_api.create_user.assert_called_once_with('1', 'Jane')
        fake_api.upload_face.assert_called_once()

    def test_existing_face_is_deleted_then_reuploaded(self):
        """Verified live: a second face for the same user is rejected outright
        — a real replace must delete the old one first."""
        wizard = self.env['hikvision.face.upload.wizard'].create({
            'employee_id': self.employee.id, 'device_id': self.device.id})
        fake_api = self._fake_api(user_exists=True)
        fake_api.upload_face.side_effect = [
            HikvisionResponseError(6, sub_status='deviceUserAlreadyExistFace'),
            None,
        ]
        with patch.object(type(self.device), '_get_isapi', return_value=fake_api):
            wizard.action_confirm()
        fake_api.delete_face.assert_called_once_with('1')
        self.assertEqual(fake_api.upload_face.call_count, 2)

    def test_other_errors_are_not_swallowed_as_a_replace(self):
        wizard = self.env['hikvision.face.upload.wizard'].create({
            'employee_id': self.employee.id, 'device_id': self.device.id})
        fake_api = self._fake_api(user_exists=True)
        fake_api.upload_face.side_effect = HikvisionResponseError(
            6, sub_status='someOtherError')
        with patch.object(type(self.device), '_get_isapi', return_value=fake_api):
            with self.assertRaises(Exception):
                wizard.action_confirm()
        fake_api.delete_face.assert_not_called()

    def test_missing_device_user_id_is_rejected(self):
        self.employee.device_id_num = False
        wizard = self.env['hikvision.face.upload.wizard'].create({
            'employee_id': self.employee.id, 'device_id': self.device.id})
        with patch.object(type(self.device), '_get_isapi') as get_api:
            with self.assertRaises(Exception):
                wizard.action_confirm()
        get_api.assert_not_called()
