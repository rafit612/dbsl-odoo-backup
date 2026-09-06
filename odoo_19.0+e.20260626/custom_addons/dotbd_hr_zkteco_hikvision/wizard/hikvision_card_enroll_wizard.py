# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit
#
################################################################################
from odoo import fields, models, _
from odoo.exceptions import UserError

from ..models.hikvision_isapi import HikvisionError, HikvisionResponseError


class HikvisionCardEnrollWizard(models.TransientModel):
    """Attach an RFID card number to an employee's device user record.

    Card number entry has no device-side capture step — unlike face (a photo)
    or fingerprint (a live touch), the number is simply typed or scanned with a
    USB reader, so a small form is all this needs.
    """
    _name = 'hikvision.card.enroll.wizard'
    _description = 'Enrol Card on Hikvision Device'

    employee_id = fields.Many2one('hr.employee', string='Employee', required=True)
    device_id = fields.Many2one('biometric.device.details', string='Device',
                                required=True,
                                domain=[('vendor', '=', 'hikvision'),
                                        ('connection_mode', '!=', 'push')])
    card_no = fields.Char(string='Card Number', required=True,
                         help='Number printed on the card, or scan it with a '
                              'USB card reader into this field. 1-20 characters.')

    def action_enroll(self):
        self.ensure_one()
        if not self.employee_id.device_id_num:
            raise UserError(_('This employee has no Device User ID set.'))
        if len(self.card_no) > 20:
            raise UserError(_('Card number is too long (max 20 characters).'))

        try:
            with self.device_id._get_isapi(timeout=20) as api:
                if not api.user_exists(self.employee_id.device_id_num):
                    api.create_user(self.employee_id.device_id_num,
                                    self.employee_id.name)
                api.create_card(self.employee_id.device_id_num, self.card_no)
        except HikvisionResponseError as error:
            if error.sub_status == 'cardNoAlreadyExist':
                raise UserError(_(
                    'Card %s is already enrolled to a different user on this '
                    'device.') % self.card_no)
            self.device_id._record_isapi_result(False, str(error))
            raise UserError(_('Could not enrol the card.\n\n%s') % error)
        except HikvisionError as error:
            self.device_id._record_isapi_result(False, str(error))
            raise UserError(_('Could not reach %(device)s.\n\n%(error)s')
                            % {'device': self.device_id.name, 'error': error})
        self.device_id._record_isapi_result(True)

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Card enrolled'),
                'message': _('Card %(card)s linked to %(employee)s on %(device)s.')
                          % {'card': self.card_no, 'employee': self.employee_id.name,
                             'device': self.device_id.name},
                'type': 'success',
                'sticky': False,
            }
        }
