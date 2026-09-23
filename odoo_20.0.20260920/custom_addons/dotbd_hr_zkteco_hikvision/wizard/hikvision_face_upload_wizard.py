# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit
#
################################################################################
import base64

from odoo import fields, models, _
from odoo.exceptions import UserError

from ..models.hikvision_isapi import HikvisionError, HikvisionNotSupported, HikvisionResponseError


class HikvisionFaceUploadWizard(models.TransientModel):
    """Preview-then-confirm face upload.

    ``hr.employee.image_1920`` is never empty — Odoo fills unset photos with
    a generated placeholder avatar — so there is no reliable way to detect
    "no real photo" from the field alone. Showing the actual image and asking
    a human to confirm it really is the employee's photo is what prevents a
    placeholder cartoon from being enrolled as a biometric face template.
    """
    _name = 'hikvision.face.upload.wizard'
    _description = 'Upload Face Photo to Hikvision Device'

    employee_id = fields.Many2one('hr.employee', string='Employee', required=True)
    device_id = fields.Many2one('biometric.device.details', string='Device',
                                required=True,
                                domain=[('vendor', '=', 'hikvision'),
                                        ('connection_mode', '!=', 'push')])
    photo = fields.Image(related='employee_id.image_1920', readonly=True,
                         string='Photo to Upload')

    def action_confirm(self):
        self.ensure_one()
        employee = self.employee_id
        device = self.device_id
        if not employee.device_id_num:
            raise UserError(_('This employee has no Device User ID set.'))
        if not employee.image_1920:
            raise UserError(_('This employee has no photo at all.'))

        image_bytes = base64.b64decode(employee.image_1920)
        try:
            with device._get_isapi(timeout=30) as api:
                if not api.user_exists(employee.device_id_num):
                    api.create_user(employee.device_id_num, employee.name)
                try:
                    api.upload_face(employee.device_id_num, image_bytes,
                                    name=employee.name)
                except HikvisionResponseError as error:
                    # Verified live: the device rejects a second face for the
                    # same user rather than replacing it — delete then retry.
                    if error.sub_status == 'deviceUserAlreadyExistFace':
                        api.delete_face(employee.device_id_num)
                        api.upload_face(employee.device_id_num, image_bytes,
                                        name=employee.name)
                    else:
                        raise
        except HikvisionNotSupported as error:
            raise UserError(_(
                'This device does not support face enrolment.\n\n%s') % error)
        except HikvisionError as error:
            device._record_isapi_result(False, str(error))
            raise UserError(_('Could not enrol the face for %(employee)s.\n\n%(error)s')
                            % {'employee': employee.name, 'error': error})
        device._record_isapi_result(True)

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Face enrolled'),
                'message': _('%(employee)s\'s photo was uploaded to %(device)s.')
                          % {'employee': employee.name, 'device': device.name},
                'type': 'success',
                'sticky': False,
            }
        }
