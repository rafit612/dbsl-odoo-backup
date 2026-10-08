# -*- coding: utf-8 -*-
"""Odoo 20's check-in photo, for check-ins made from the phone."""
import base64
import io

from odoo import fields
from odoo.tests.common import TransactionCase, tagged


def _tiny_jpeg():
    from PIL import Image
    buf = io.BytesIO()
    Image.new('RGB', (8, 8), (200, 30, 30)).save(buf, format='JPEG')
    return 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode()


@tagged('post_install', '-at_install')
class TestCheckinPhoto(TransactionCase):

    def test_photo_kept_only_where_odoo_has_it_and_the_company_asks(self):
        from ..controllers.portal import _store_check_in_photo
        employee = self.env['hr.employee'].create({'name': 'Photo Employee'})
        attendance = self.env['hr.attendance'].create({
            'employee_id': employee.id, 'check_in': fields.Datetime.now()})
        if 'in_image' not in attendance._fields:
            _store_check_in_photo(attendance, employee, _tiny_jpeg())  # 18/19: nothing to do
            return
        employee.company_id.attendance_capture_check_in = False
        _store_check_in_photo(attendance, employee, _tiny_jpeg())
        self.assertFalse(attendance.in_image, 'the company did not ask for pictures')
        employee.company_id.attendance_capture_check_in = True
        _store_check_in_photo(attendance, employee, 'not an image')
        self.assertFalse(attendance.in_image, 'garbage is refused as Odoo refuses it')
        _store_check_in_photo(attendance, employee, _tiny_jpeg())
        self.assertTrue(attendance.in_image)
