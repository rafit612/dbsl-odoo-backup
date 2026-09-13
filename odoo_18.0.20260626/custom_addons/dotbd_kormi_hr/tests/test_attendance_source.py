# -*- coding: utf-8 -*-
"""Check-in / check-out source labels shown in the app's attendance details."""
from datetime import datetime, timedelta

from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestAttendanceSource(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.employee = cls.env['hr.employee'].create({'name': 'Kormi Source Employee'})
        cls.start = datetime(2026, 3, 2, 9, 0)

    def _attendance(self, days=0, **vals):
        check_in = self.start + timedelta(days=days)
        return self.env['hr.attendance'].create({
            'employee_id': self.employee.id, 'check_in': check_in,
            'check_out': check_in + timedelta(hours=8), **vals})

    def test_kormi_app(self):
        rec = self._attendance()
        rec.sudo().write({'kormi_source': 'mobile'})
        rec.invalidate_recordset(['kormi_in_source', 'kormi_out_source'])
        self.assertEqual(rec.kormi_in_source, 'Kormi app')
        self.assertEqual(rec.kormi_out_source, 'Kormi app')

    def test_offline_side(self):
        rec = self._attendance(days=1)
        rec.sudo().write({'kormi_source': 'mobile_offline', 'kormi_in_offline': True})
        rec.invalidate_recordset(['kormi_in_source', 'kormi_out_source'])
        self.assertEqual(rec.kormi_in_source, 'Kormi app (offline)')

    def test_modes(self):
        rec = self._attendance(days=2)
        # 18.0/19.0 in_mode is a selection; the suites make it free text.
        rec.sudo().write({'in_mode': 'kiosk', 'out_mode': 'manual'})
        rec.invalidate_recordset(['kormi_in_source', 'kormi_out_source'])
        self.assertEqual(rec.kormi_in_source, 'Kiosk')
        self.assertEqual(rec.kormi_out_source, 'Manual entry')

    def test_open_attendance_has_no_out_source(self):
        rec = self.env['hr.attendance'].create({
            'employee_id': self.employee.id, 'check_in': self.start + timedelta(days=3)})
        self.assertTrue(rec.kormi_in_source)
        self.assertFalse(rec.kormi_out_source)
