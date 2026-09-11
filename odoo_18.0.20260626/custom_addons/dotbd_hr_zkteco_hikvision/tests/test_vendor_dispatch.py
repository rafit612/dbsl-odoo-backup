# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit
#
################################################################################
"""The behaviour that only exists because this module merges two vendors.

Everything here would be untestable — or meaningless — in either standalone
source module, because each of those only ever has one vendor in the
database. These are the tests that prove the merge did not quietly let one
vendor's code path run against the other vendor's device, which is the
failure mode PLAN.md flags as the most likely and least visible one in this
project: "it'll work fine for whichever vendor you tested last and silently
misbehave for the other."

Grouped by the mechanism that enforces the separation:

* :class:`TestVendorDefaults`   — a device gets its own vendor's defaults
* :class:`TestVendorDispatch`   — a method routes to its own vendor's code
* :class:`TestVendorGuards`     — the wizards refuse a cross-vendor pair
* :class:`TestVendorEnrolment`  — the employee form's enrolment actions
* :class:`TestMergedAttendance` — the one place both vendors deliberately meet
* :class:`TestCrossVendorIdCollision` — two devices, same user ID, two people
* :class:`TestCrossVendorPunchAttribution` — and the punches that follow from it
* :class:`TestPerDeviceIdentity` — the same ID meaning two people on two devices
* :class:`TestAdmsUserProvisioning` — creating/syncing a user on a ZKTeco device
* :class:`TestAdmsCommandRetry` — manually retrying a command the device rejected
"""

from datetime import datetime

from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


class VendorCase(TransactionCase):
    """Two devices, one per vendor, plus an employee mapped to both."""

    def setUp(self):
        super().setUp()
        Device = self.env['biometric.device.details']
        self.zk = Device.create({
            'name': 'ZK Terminal', 'vendor': 'zk',
            'device_ip': '10.0.0.1', 'connection_mode': 'direct',
        })
        self.hik = Device.create({
            'name': 'Hik Terminal', 'vendor': 'hikvision',
            'device_ip': '10.0.0.2', 'connection_mode': 'direct',
            'device_username': 'admin', 'device_password': 'x',
        })
        self.employee = self.env['hr.employee'].create({
            'name': 'Both Vendors', 'device_id_num': '4242'})


@tagged('post_install', '-at_install')
class TestVendorDefaults(VendorCase):
    """A device must not inherit the other vendor's defaults."""

    def test_zk_device_defaults_to_the_pyzk_port(self):
        self.assertEqual(self.zk.port_number, 4370)

    def test_hikvision_device_defaults_to_the_isapi_port(self):
        """Regression: the field default is 4370 for both vendors.

        Until create() started overriding it, a Hikvision device created from
        code, an import or the API was stored with ZKTeco's TCP port and its
        first ISAPI call went to a port nothing listens on. The form's
        onchange never fires on those paths, so the onchange alone was not a
        fix.
        """
        self.assertEqual(self.hik.port_number, 80)

    def test_an_explicit_port_always_wins(self):
        """A site on HTTPS 443 must not be silently rewritten to 80."""
        device = self.env['biometric.device.details'].create({
            'name': 'HTTPS Terminal', 'vendor': 'hikvision',
            'device_ip': '10.0.0.3', 'port_number': 443})
        self.assertEqual(device.port_number, 443)

    def test_adms_mode_is_rejected_on_a_hikvision_device(self):
        """connection_mode is one Selection shared by both vendors.

        A Selection cannot be domain-filtered per record the way a Many2one
        can, so the only thing standing between a Hikvision device and ZKTeco's
        ADMS command queue is this constraint.
        """
        with self.assertRaises(ValidationError):
            self.hik.connection_mode = 'adms'

    def test_push_mode_is_rejected_on_a_zkteco_device(self):
        with self.assertRaises(ValidationError):
            self.zk.connection_mode = 'push'


@tagged('post_install', '-at_install')
class TestVendorDispatch(VendorCase):
    """Methods that exist once but must behave per vendor."""

    def test_raw_punch_model_follows_the_vendor(self):
        self.assertEqual(self.zk._raw_attendance_model(), 'zk.machine.attendance')
        self.assertEqual(self.hik._raw_attendance_model(),
                         'hikvision.machine.attendance')

    def test_attendance_records_action_opens_the_right_table(self):
        """Two real tables with different columns — opening the wrong one
        shows an empty list and looks like lost attendance data."""
        self.assertEqual(
            self.zk.action_view_attendance_records()['res_model'],
            'zk.machine.attendance')
        self.assertEqual(
            self.hik.action_view_attendance_records()['res_model'],
            'hikvision.machine.attendance')

    def test_each_vendor_counts_only_its_own_punches(self):
        self.env['zk.machine.attendance'].create({
            'employee_id': self.employee.id, 'device_id': self.zk.id,
            'device_id_num': '4242', 'punching_time': '2026-08-01 09:00:00',
            'punch_type': '0', 'attendance_type': '1'})
        self.env['hikvision.machine.attendance'].create({
            'employee_id': self.employee.id, 'device_id': self.hik.id,
            'device_id_num': '4242', 'punching_time': '2026-08-01 09:05:00',
            'punch_type': '0', 'attendance_type': '15'})
        self.zk.invalidate_recordset()
        self.hik.invalidate_recordset()
        self.assertEqual(self.zk.device_attendance_count, 1)
        self.assertEqual(self.hik.device_attendance_count, 1)

    def test_transfer_wizard_button_opens_the_matching_vendor_wizard(self):
        self.assertEqual(
            self.zk.action_open_transfer_wizard()['res_model'],
            'dotbd.biometric.transfer.wizard')
        self.assertEqual(
            self.hik.action_open_transfer_wizard()['res_model'],
            'hikvision.biometric.transfer.wizard')

    def test_push_configuration_opens_the_hikvision_wizard(self):
        """Not a write: the wizard shows the values first, so a site whose
        Odoo cannot reach the device can still read them off the screen."""
        action = self.hik.action_configure_push()
        self.assertEqual(action['res_model'], 'hikvision.push.config.wizard')
        wizard = self.env['hikvision.push.config.wizard'].browse(action['res_id'])
        self.assertEqual(wizard.device_id, self.hik)


@tagged('post_install', '-at_install')
class TestVendorGuards(VendorCase):
    """CLAUDE.md rule #4: no cross-vendor transfer, ever.

    Every one of these asserts on ``create()`` rather than on the form,
    because a Many2one/Many2many ``domain`` is a UI hint in Odoo that
    ``create()``/``write()`` never check — a server action, an automated
    action or an API call goes straight past it.
    """

    def _second(self, vendor):
        return self.env['biometric.device.details'].create({
            'name': 'Second %s' % vendor, 'vendor': vendor,
            'device_ip': '10.0.0.9', 'connection_mode': 'direct',
            'device_username': 'admin', 'device_password': 'x'})

    def test_zk_transfer_wizard_refuses_a_hikvision_target(self):
        with self.assertRaises(ValidationError):
            self.env['dotbd.biometric.transfer.wizard'].create({
                'source_device_id': self.zk.id,
                'target_device_id': self.hik.id})

    def test_zk_transfer_wizard_accepts_two_zk_devices(self):
        wizard = self.env['dotbd.biometric.transfer.wizard'].create({
            'source_device_id': self.zk.id,
            'target_device_id': self._second('zk').id})
        self.assertTrue(wizard.id)

    def test_hikvision_transfer_wizard_refuses_a_zk_target(self):
        with self.assertRaises(ValidationError):
            self.env['hikvision.biometric.transfer.wizard'].create({
                'source_device_id': self.hik.id,
                'target_device_id': self.zk.id})

    def test_hikvision_transfer_wizard_accepts_two_hikvision_devices(self):
        wizard = self.env['hikvision.biometric.transfer.wizard'].create({
            'source_device_id': self.hik.id,
            'target_device_id': self._second('hikvision').id})
        self.assertTrue(wizard.id)

    def test_bulk_template_upload_refuses_a_hikvision_device(self):
        """A fingerprint template file is a ZKTeco data format — a Hikvision
        terminal has nowhere to put it."""
        with self.assertRaises(ValidationError):
            self.env['bulk.template.wizard'].create({
                'device_ids': [(6, 0, [self.hik.id])]})

    def test_bulk_template_upload_accepts_a_zk_device(self):
        wizard = self.env['bulk.template.wizard'].create({
            'device_ids': [(6, 0, [self.zk.id])]})
        self.assertEqual(wizard.device_ids, self.zk)

    def test_push_config_wizard_refuses_a_zk_device(self):
        """ADMS, not HTTP Host Notification, is how a ZKTeco device pushes."""
        with self.assertRaises(ValidationError):
            self.env['hikvision.push.config.wizard'].create({
                'device_id': self.zk.id, 'host': '10.0.0.32',
                'path': '/hikvision/event'})


@tagged('post_install', '-at_install')
class TestVendorEnrolment(VendorCase):
    """The employee form's enrolment actions, which are per-vendor code."""

    def test_vendor_presence_flags_reflect_the_database(self):
        self.assertTrue(self.employee.has_zk_device)
        self.assertTrue(self.employee.has_hikvision_device)

    def test_flags_are_false_when_that_vendor_has_no_device(self):
        """This is what hides the other vendor's buttons on a single-vendor
        site, so it must actually follow the data."""
        self.hik.unlink()
        employee = self.env['hr.employee'].create(
            {'name': 'ZK Only', 'device_id_num': '4243'})
        self.assertTrue(employee.has_zk_device)
        self.assertFalse(employee.has_hikvision_device)

    def test_isapi_candidates_exclude_zkteco_devices(self):
        """A ZKTeco device in 'direct' mode passes the connection_mode test
        but speaks pyzk/TCP, not ISAPI — without the vendor filter it would
        be offered as an enrolment target and fail at the first request."""
        self.assertEqual(self.employee._isapi_capable_device(), self.hik)

    def test_fingerprint_enrolment_needs_a_zk_adms_device(self):
        """A Hikvision device can also be 'hybrid', but has no ADMS queue."""
        self.hik.connection_mode = 'hybrid'
        with self.assertRaises(UserError):
            self.employee.action_enroll_fingerprint()

    def test_fingerprint_enrolment_queues_on_the_zk_device(self):
        self.zk.connection_mode = 'adms'
        action = self.employee.action_enroll_fingerprint()
        self.assertEqual(action['res_model'], 'adms.device.command')
        self.assertEqual(action['context']['default_device_id'], self.zk.id)

    def test_card_enrolment_targets_the_hikvision_device(self):
        action = self.employee.action_enroll_card()
        self.assertEqual(action['res_model'], 'hikvision.card.enroll.wizard')
        self.assertEqual(action['context']['default_device_id'], self.hik.id)

    def test_enrolment_actions_demand_a_device_user_id_first(self):
        """Both vendors attach biometrics to an existing ID on the device."""
        anonymous = self.env['hr.employee'].create({'name': 'No Device ID'})
        for action in ('action_enroll_fingerprint', 'action_enroll_card',
                       'action_upload_face_to_device'):
            with self.assertRaises(UserError, msg=action):
                getattr(anonymous, action)()


@tagged('post_install', '-at_install')
class TestMergedAttendance(VendorCase):
    """daily.attendance is the one place both vendors deliberately meet.

    Everything downstream — payslips, roster comparison, anomaly detection,
    the dashboards, the maps — reads this SQL view rather than either raw
    table, which is what makes one payroll run over mixed hardware possible.
    """

    def test_the_union_view_shows_both_vendors_punches(self):
        self.env['zk.machine.attendance'].create({
            'employee_id': self.employee.id, 'device_id': self.zk.id,
            'device_id_num': '4242', 'punching_time': '2026-08-01 09:00:00',
            'punch_type': '0', 'attendance_type': '1'})
        self.env['hikvision.machine.attendance'].create({
            'employee_id': self.employee.id, 'device_id': self.hik.id,
            'device_id_num': '4242', 'punching_time': '2026-08-01 18:00:00',
            'punch_type': '1', 'attendance_type': '15'})
        self.env.flush_all()
        rows = self.env['daily.attendance'].search(
            [('employee_id', '=', self.employee.id)])
        self.assertEqual(len(rows), 2)
        self.assertEqual(set(rows.mapped('device_id')), {self.zk, self.hik})

    def test_ids_from_the_two_tables_do_not_collide_in_the_view(self):
        """A UNION over two tables whose primary keys both start at 1 must
        not hand the view two rows with the same id — the ORM would show one
        and silently drop the other."""
        zk_rows = self.env['zk.machine.attendance'].create([{
            'employee_id': self.employee.id, 'device_id': self.zk.id,
            'device_id_num': '4242',
            'punching_time': '2026-08-02 0%s:00:00' % i,
            'punch_type': '0', 'attendance_type': '1'} for i in range(1, 4)])
        hik_rows = self.env['hikvision.machine.attendance'].create([{
            'employee_id': self.employee.id, 'device_id': self.hik.id,
            'device_id_num': '4242',
            'punching_time': '2026-08-03 0%s:00:00' % i,
            'punch_type': '0', 'attendance_type': '15'} for i in range(1, 4)])
        self.env.flush_all()
        rows = self.env['daily.attendance'].search(
            [('employee_id', '=', self.employee.id)])
        self.assertEqual(len(rows), len(zk_rows) + len(hik_rows))
        self.assertEqual(len(set(rows.ids)), len(rows))


@tagged('post_install', '-at_install')
class TestCrossVendorIdCollision(VendorCase):
    """Two independently numbered devices eventually reuse an ID.

    `hr.employee.device_id_num` is UNIQUE per company and shared by both
    vendors, so a ZKTeco terminal numbering its users 1..17 and a Hikvision
    terminal numbering its own 1..7 will both claim "12" for two different
    people. Nobody coordinates PINs across brands, so this is the normal
    case, not an edge case.

    Found on live hardware, not in review: a ZKTeco F18 (user 12 = "Md
    Junayed Hasan") and a Hikvision DS-K1T320EFWX (employeeNo 12 = "kabir")
    in one database. The importer reported the second as "Already in Odoo",
    linked it to the first one's employee, and from then on kabir's punches
    would have been recorded against Md Junayed Hasan. Neither standalone
    module can produce this, which is why seven phases of review missed it.
    """

    def test_a_different_person_on_a_taken_id_is_a_conflict(self):
        self.env['hr.employee'].create(
            {'name': 'Md Junayed Hasan', 'device_id_num': '12'})
        existing = self.env['hr.employee'].search([('device_id_num', '=', '12')])
        self.assertEqual(
            self.hik._import_line_status('kabir', existing), 'conflict')

    def test_the_same_person_on_a_taken_id_is_not_a_conflict(self):
        """Re-importing the same roster must stay quiet, or the warning is noise."""
        existing = self.env['hr.employee'].search(
            [('device_id_num', '=', self.employee.device_id_num)])
        self.assertEqual(
            self.zk._import_line_status(self.employee.name, existing), 'exists')

    def test_device_truncated_and_punctuated_names_still_match(self):
        """Devices truncate (usually to 24 chars) and drop punctuation.

        An exact comparison would report a conflict for nearly every real
        employee, and a warning that cries wolf gets clicked through.
        """
        employee = self.env['hr.employee'].create(
            {'name': 'Md. Monjurul Haque', 'device_id_num': '6'})
        existing = self.env['hr.employee'].search([('device_id_num', '=', '6')])
        for device_name in ('Md Monjurul Haque', 'MD MONJURUL HAQUE',
                            'Md. Monjurul Haq', 'md.monjurul'):
            self.assertEqual(
                self.zk._import_line_status(device_name, existing), 'exists',
                'device name %r should match %r' % (device_name, employee.name))

    def test_a_nameless_device_user_is_never_called_a_conflict(self):
        """Plenty of devices store an ID with no name at all. With nothing to
        compare, claiming a collision would be a guess."""
        existing = self.env['hr.employee'].search(
            [('device_id_num', '=', self.employee.device_id_num)])
        self.assertEqual(self.zk._import_line_status('', existing), 'exists')
        self.assertEqual(self.zk._import_line_status(None, existing), 'exists')

    def test_an_unknown_id_is_new_not_conflict(self):
        self.assertEqual(
            self.zk._import_line_status('Anybody', self.env['hr.employee']), 'new')

    def test_a_conflicting_line_is_surfaced_as_a_conflict(self):
        """Detection is the wizard's job; resolving it is
        :class:`TestPerDeviceIdentity`'s.

        This used to assert that import *refused* a conflict, which was the
        honest thing to do while the module could only drop the loser's
        punches. Now that a per-device mapping can represent "12 means two
        people on two devices", refusing would be worse than the problem —
        it sent the admin off to renumber hardware and re-enrol biometrics
        for something Odoo can express. The row is still flagged, still
        never silently merged into the other person, and now importable.
        """
        existing = self.env['hr.employee'].create(
            {'name': 'Md Junayed Hasan', 'device_id_num': '12'})
        wizard = self.env['hikvision.import.users.wizard'].create({
            'device_id': self.hik.id,
            'line_ids': [(0, 0, {
                'pin': '12', 'name': 'kabir', 'privilege': '0',
                'status': 'conflict', 'is_selected': False,
                'employee_id': existing.id,
            })],
        })
        self.assertEqual(wizard.conflict_count, 1)
        # Nothing ticked: still refuses, and still names both people.
        with self.assertRaises(UserError):
            wizard.action_import_selected()

    def test_importing_a_genuinely_new_user_still_works(self):
        """The guard must not block the ordinary path."""
        wizard = self.env['zk.import.users.wizard'].create({
            'device_id': self.zk.id,
            'line_ids': [(0, 0, {
                'pin': '8801', 'name': 'Brand New', 'privilege': '0',
                'status': 'new', 'is_selected': True,
            })],
        })
        wizard.action_import_selected()
        self.assertTrue(self.env['hr.employee'].search(
            [('device_id_num', '=', '8801')]))


@tagged('post_install', '-at_install')
class TestCrossVendorPunchAttribution(VendorCase):
    """A punch must not be attributed on the device ID alone.

    The import guard in :class:`TestCrossVendorIdCollision` stops a colliding
    user being *created*, but attendance download never went through it — it
    matched `device_id_num` directly. On live hardware that silently moved
    **158 real punches onto the wrong people**: 49 of kabir's (Hikvision
    employeeNo 12) onto Md Junayed Hasan (ZKTeco PIN 12), plus 109 for ID 1
    and 1 for ID 2 that the Hikvision terminal still held history for.

    Attendance drives payroll, so a mis-attributed punch is a mis-paid
    person. Both vendors already tell us a name — ZKTeco in the roster the
    bulk download fetches before it starts, Hikvision inline on every event —
    so the check is free.
    """

    def setUp(self):
        super().setUp()
        # 'Md Junayed Hasan' holds ID 12, as enrolled from the ZKTeco device.
        self.zk_person = self.env['hr.employee'].create(
            {'name': 'Md Junayed Hasan', 'device_id_num': '12'})

    def _punch(self, name):
        """One Hikvision event for ID 12, as the device would send it."""
        return {
            'employee_no': '12', 'name': name,
            'punch_time': datetime(2026, 8, 3, 9, 0, 0),
            'serial_no': 4242, 'major': 5, 'minor': 75, 'card_no': '',
            'door_no': 1, 'verify_mode': '', 'attendance_status': 'checkIn',
            'has_face_rect': False,
        }

    def test_a_punch_for_someone_elses_id_is_dropped(self):
        outcome = self.hik._ingest_punch(self._punch('kabir'), source='push')
        self.assertEqual(outcome, 'conflict')
        self.assertFalse(
            self.env['hikvision.machine.attendance'].search(
                [('device_id_num', '=', '12')]),
            'a punch for a colliding ID must not be stored at all')
        self.assertFalse(
            self.env['hr.attendance'].search(
                [('employee_id', '=', self.zk_person.id)]),
            "and must never reach the wrong person's attendance")

    def test_a_punch_for_the_right_person_is_stored(self):
        """The guard must not break the ordinary path."""
        outcome = self.hik._ingest_punch(
            self._punch('Md Junayed Hasan'), source='push')
        self.assertEqual(outcome, 'new')
        self.assertTrue(self.env['hikvision.machine.attendance'].search(
            [('device_id_num', '=', '12')]))

    def test_a_truncated_device_name_still_counts_as_the_right_person(self):
        """Devices truncate names. Dropping those punches would lose real
        attendance for anyone with a long name — worse than the bug."""
        employee = self.env['hr.employee'].create(
            {'name': 'Kazi Lamia Sinja Sunjida', 'device_id_num': '10'})
        row = self._punch('Kazi Lamia Sinja Sunj')
        row['employee_no'] = '10'
        self.assertEqual(
            self.hik._ingest_punch(row, source='push'), 'new')
        self.assertTrue(self.env['hikvision.machine.attendance'].search(
            [('employee_id', '=', employee.id)]))

    def test_a_nameless_punch_is_still_attributed(self):
        """Plenty of devices send an ID with no name. Refusing those would
        break every such device to guard against a collision we cannot see."""
        row = self._punch('')
        self.assertEqual(self.hik._ingest_punch(row, source='push'), 'new')

    def test_the_identity_helper_is_honest_about_what_it_knows(self):
        self.assertFalse(
            self.hik._device_identity_matches('anyone', self.env['hr.employee']),
            'no employee is not a match')
        self.assertTrue(
            self.hik._device_identity_matches('', self.zk_person),
            'no name on the device is not evidence of a collision')
        self.assertTrue(
            self.hik._device_identity_matches('MD JUNAYED HASAN', self.zk_person))
        self.assertFalse(
            self.hik._device_identity_matches('kabir', self.zk_person))


@tagged('post_install', '-at_install')
class TestPerDeviceIdentity(VendorCase):
    """The same user ID on two devices, meaning two different people.

    This is the *resolution* of the collision, not just a guard against it.
    `device_id_num` answers "what is this person's ID?", which is only the
    right question while every device shares one numbering scheme. Two
    vendors numbered independently is the normal case, so the module has to
    be able to say "12 here is this person, 12 over there is that one"
    instead of demanding the hardware be renumbered — which on a Hikvision
    terminal means re-enrolling somebody's face and fingerprints.

    Live case this models: ZKTeco F18 user 12 is *Md Junayed Hasan*,
    Hikvision DS-K1T320EFWX employeeNo 12 is *kabir*.
    """

    def setUp(self):
        super().setUp()
        self.zk_person = self.env['hr.employee'].create(
            {'name': 'Md Junayed Hasan', 'device_id_num': '12'})
        # kabir deliberately has NO device_id_num: it is unique per company
        # and already taken. He is identified on the Hikvision device by the
        # mapping alone.
        self.hik_person = self.env['hr.employee'].create({'name': 'kabir'})
        self.env['biometric.device.enrollment']._record(
            self.hik, '12', self.hik_person, 'kabir')

    def _punch(self, name, employee_no='12'):
        return {
            'employee_no': employee_no, 'name': name,
            'punch_time': datetime(2026, 8, 4, 9, 0, 0),
            'serial_no': 7777, 'major': 5, 'minor': 75, 'card_no': '',
            'door_no': 1, 'verify_mode': '', 'attendance_status': 'checkIn',
            'has_face_rect': False,
        }

    def test_the_same_id_resolves_to_a_different_person_per_device(self):
        self.assertEqual(self.hik._employee_for_device_user('12'), self.hik_person)
        self.assertEqual(self.zk._employee_for_device_user('12', 'Md Junayed Hasan'),
                         self.zk_person)

    def test_a_mapped_punch_reaches_the_mapped_person(self):
        outcome = self.hik._ingest_punch(self._punch('kabir'), source='push')
        self.assertEqual(outcome, 'new')
        raw = self.env['hikvision.machine.attendance'].search(
            [('device_id_num', '=', '12')])
        self.assertEqual(raw.employee_id, self.hik_person)
        self.assertFalse(
            self.env['hr.attendance'].search([('employee_id', '=', self.zk_person.id)]),
            'the ZKTeco person must be untouched by the Hikvision punch')

    def test_the_mapping_beats_a_matching_device_id_num(self):
        """A mapping is written from the device's own roster, so it is
        authoritative — even when device_id_num happens to agree."""
        other = self.env['hr.employee'].create(
            {'name': 'Somebody Else', 'device_id_num': '77'})
        mapped_to = self.env['hr.employee'].create({'name': 'Actually This One'})
        self.env['biometric.device.enrollment']._record(
            self.hik, '77', mapped_to, 'Actually This One')
        self.assertEqual(self.hik._employee_for_device_user('77', 'Somebody Else'),
                         mapped_to)
        self.assertNotEqual(self.hik._employee_for_device_user('77'), other)

    def test_an_unmapped_device_still_uses_device_id_num(self):
        """No mapping row is the normal case — one person, one ID, every
        device. Existing databases must keep working untouched."""
        self.assertEqual(
            self.zk._employee_for_device_user('12', 'Md Junayed Hasan'),
            self.zk_person)
        self.assertFalse(self.env['biometric.device.enrollment'].search(
            [('device_id', '=', self.zk.id)]))

    def test_one_person_may_be_mapped_on_both_devices(self):
        """Sharing an ID across devices is legitimate and common — the front
        door on one vendor, the back door on the other."""
        shared = self.env['hr.employee'].create(
            {'name': 'Badges Everywhere', 'device_id_num': '500'})
        for device in (self.zk, self.hik):
            self.env['biometric.device.enrollment']._record(
                device, '500', shared, 'Badges Everywhere')
        self.assertEqual(self.zk._employee_for_device_user('500'), shared)
        self.assertEqual(self.hik._employee_for_device_user('500'), shared)

    def test_one_device_cannot_map_one_id_to_two_people(self):
        with self.assertRaises(Exception):
            with self.env.cr.savepoint():
                self.env['biometric.device.enrollment'].create({
                    'device_id': self.hik.id, 'device_user_id': '12',
                    'employee_id': self.zk_person.id})

    def test_recording_the_same_mapping_twice_updates_it(self):
        """Re-importing a roster must not pile up rows or hit the constraint."""
        row = self.env['biometric.device.enrollment']._record(
            self.hik, '12', self.hik_person, 'kabir ahmed')
        self.assertEqual(row.name_on_device, 'kabir ahmed')
        self.assertEqual(self.env['biometric.device.enrollment'].search_count(
            [('device_id', '=', self.hik.id), ('device_user_id', '=', '12')]), 1)

    def test_importing_a_conflict_creates_a_separate_mapped_person(self):
        """The whole point: a colliding ID is importable, and neither person
        loses their attendance."""
        fresh = self.env['hr.employee'].search([('name', '=', 'kabir')])
        fresh.unlink()
        self.env['biometric.device.enrollment'].search(
            [('device_id', '=', self.hik.id)]).unlink()

        wizard = self.env['hikvision.import.users.wizard'].create({
            'device_id': self.hik.id,
            'line_ids': [(0, 0, {
                'pin': '12', 'name': 'kabir', 'privilege': '0',
                'status': 'conflict', 'is_selected': True,
                'employee_id': self.zk_person.id,
            })],
        })
        wizard.action_import_selected()

        imported = self.env['hr.employee'].search([('name', '=', 'kabir')])
        self.assertTrue(imported, 'the colliding user should now be importable')
        self.assertFalse(
            imported.device_id_num,
            'and must NOT take the device_id_num already held by the other person')
        self.assertEqual(self.hik._employee_for_device_user('12'), imported)
        self.assertEqual(self.zk._employee_for_device_user('12', 'Md Junayed Hasan'),
                         self.zk_person)


@tagged('post_install', '-at_install')
class TestAdmsUserProvisioning(VendorCase):
    """Creating a ZKTeco user record from Odoo, one employee or the whole
    roster, and not leaking across companies while doing it.

    ADMS has no "all devices" concept — each terminal keeps its own user
    table, so provisioning is inherently per-device, and every action here
    queues a command rather than writing to the device directly (the device
    only ever reads via ``/iclock/getrequest``, on its own schedule).
    """

    def setUp(self):
        super().setUp()
        self.zk.connection_mode = 'adms'
        self.other_company = self.env['res.company'].create({'name': 'Other Co'})
        self.other_zk = self.env['biometric.device.details'].create({
            'name': 'Other Co ZK', 'vendor': 'zk', 'device_ip': '10.0.0.9',
            'connection_mode': 'adms', 'company_id': self.other_company.id,
        })

    def test_sync_to_zk_device_queues_a_sync_user_command(self):
        Command = self.env['adms.device.command']
        before = Command.search_count([('device_id', '=', self.zk.id)])
        self.employee.action_sync_to_zk_device()
        after = Command.search_count([('device_id', '=', self.zk.id)])
        self.assertEqual(after, before + 1)
        cmd = Command.search(
            [('device_id', '=', self.zk.id), ('employee_id', '=', self.employee.id)],
            order='id desc', limit=1)
        self.assertEqual(cmd.command_type, 'sync_user')
        self.assertIn('DATA UPDATE USERINFO', cmd.command_body)
        self.assertIn(self.employee.device_id_num, cmd.command_body)

    def test_sync_to_zk_device_needs_a_device_user_id_first(self):
        bare = self.env['hr.employee'].create({'name': 'No PIN Yet'})
        with self.assertRaises(UserError):
            bare.action_sync_to_zk_device()

    def test_sync_to_zk_device_never_targets_another_companys_device(self):
        """The bug this closes: before the company filter, a sync command
        for this employee could be queued against a device that belongs to
        (and is only ever seen by) a completely different company."""
        self.employee.action_sync_to_zk_device()
        cross_company_commands = self.env['adms.device.command'].search([
            ('device_id', '=', self.other_zk.id),
            ('employee_id', '=', self.employee.id),
        ])
        self.assertFalse(cross_company_commands)

    def test_enrol_fingerprint_also_stays_within_company(self):
        action = self.employee.action_enroll_fingerprint()
        self.assertEqual(action['context']['default_device_id'], self.zk.id)

    def test_bulk_sync_stays_within_the_devices_own_company(self):
        """action_adms_sync_users on the device — same bug, same fix,
        checked independently of the per-employee action above."""
        cross_company_employee = self.env['hr.employee'].create({
            'name': 'Belongs To Other Co', 'device_id_num': '999',
            'company_id': self.other_company.id,
        })
        self.zk.action_adms_sync_users()
        queued_for = self.env['adms.device.command'].search([
            ('device_id', '=', self.zk.id), ('command_type', '=', 'sync_user'),
        ]).mapped('employee_id')
        self.assertIn(self.employee, queued_for)
        self.assertNotIn(cross_company_employee, queued_for)


@tagged('post_install', '-at_install')
class TestAdmsCommandRetry(VendorCase):
    """A command the device explicitly rejected (Return != 0 on
    /iclock/devicecmd) is marked 'failed' immediately and the automatic
    stale-command sweeper never touches it — it only re-queues commands
    stuck in 'sent' past a timeout, which is a different failure mode
    (lost connection) that is safe to retry unattended. An explicit
    rejection might be a real, unfixed problem, so retrying it needs a
    human decision: the Retry button.
    """

    def setUp(self):
        super().setUp()
        self.zk.connection_mode = 'adms'
        self.cmd = self.env['adms.device.command'].create({
            'device_id': self.zk.id, 'command_type': 'sync_user',
            'employee_id': self.employee.id,
        })
        self.cmd.write({
            'status': 'failed', 'dispatch_attempts': 5,
            'result': 'Return=-1',
        })

    def test_retry_resets_a_failed_command_to_pending(self):
        self.cmd.action_retry()
        self.assertEqual(self.cmd.status, 'pending')

    def test_retry_gives_a_fresh_dispatch_budget(self):
        """A command that hit _MAX_DISPATCH_ATTEMPTS via the automatic
        sweeper must not be re-failed by the very next poll after a human
        asked for a retry."""
        self.cmd.action_retry()
        self.assertEqual(self.cmd.dispatch_attempts, 0)

    def test_retry_is_counted_separately_from_dispatch_attempts(self):
        self.cmd.action_retry()
        self.assertEqual(self.cmd.manual_retries, 1)
        self.cmd.write({'status': 'failed'})
        self.cmd.action_retry()
        self.assertEqual(self.cmd.manual_retries, 2)

    def test_retry_does_nothing_to_a_command_that_is_not_failed(self):
        pending = self.env['adms.device.command'].create({
            'device_id': self.zk.id, 'command_type': 'reboot',
        })
        pending.action_retry()
        self.assertEqual(pending.status, 'pending')
        self.assertEqual(pending.manual_retries, 0)

    def test_retried_command_is_picked_up_by_the_next_getrequest_poll(self):
        """End-to-end: retry is not just a status flip, the device queue
        actually offers it again."""
        self.cmd.action_retry()
        pending = self.env['adms.device.command'].search([
            ('device_id', '=', self.zk.id), ('status', '=', 'pending'),
        ])
        self.assertIn(self.cmd, pending)

    def test_automatic_sweeper_never_touches_an_explicit_failure(self):
        """The sweeper's domain is status='sent', not status='failed' — an
        explicitly-rejected command must stay failed until a human retries
        it, not get silently re-queued by the cron."""
        self.env['adms.device.command']._cron_requeue_stale_commands()
        self.cmd.invalidate_recordset()
        self.assertEqual(self.cmd.status, 'failed')
