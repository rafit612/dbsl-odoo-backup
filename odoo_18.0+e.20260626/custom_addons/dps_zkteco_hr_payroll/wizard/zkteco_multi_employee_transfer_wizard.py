# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError
from ..zk import ZK
from ..zk.finger import Finger
import base64

class ZktecoMultiEmployeeTransferWizard(models.TransientModel):
    _name = 'zkteco.multi.employee.transfer.wizard'
    _description = 'Batch Transfer Biometrics to ZKTeco Device'

    employee_ids = fields.Many2many(
        'hr.employee',
        string='Employees',
        required=True,
        default=lambda self: self.env.context.get('active_ids', [])
    )
    
    source_device_id = fields.Many2one(
        'zkteco.device.setting',
        string='Source Device',
        required=True,
        help="Select the device to fetch existing fingerprints and cards from the Odoo database."
    )
    
    target_device_id = fields.Many2one(
        'zkteco.device.setting',
        string='Target Device',
        required=True,
        help="Select the target device to push the data to."
    )
    
    # Options
    create_user_if_not_exist = fields.Boolean(
        string="Create Employee in Target Device if Not Exists", 
        default=True,
        help="If enabled, it will automatically register the employee on the target device if they don't exist."
    )
    transfer_finger = fields.Boolean(string="Transfer Fingerprints", default=True)
    transfer_card = fields.Boolean(string="Transfer RFID Cards")

    def action_transfer_multi_employees(self):
        self.ensure_one()

        if not self.employee_ids:
            raise ValidationError(_("No employees selected for transfer."))

        if not self.transfer_finger and not self.transfer_card:
            raise ValidationError(_("Please select at least one data type to transfer."))

        device_ip = self.target_device_id.zk_zkteco_device_ip_address
        device_port = self.target_device_id.zk_port
        device_password = self.target_device_id.zkteco_device_pass or 0

        zk_device = ZK(device_ip, device_port, password=device_password)

        success = []
        failed = []

        try:
            if not zk_device.connect():
                raise UserError(_("Failed to connect to device %s") % self.target_device_id.name)

            zk_device.disable_device()

            device_users = zk_device.get_users() or []

            for employee in self.employee_ids:
                try:
                    # -------------------------------
                    # 1. Resolve attend_id
                    # -------------------------------
                    attend_id = self._resolve_attend_id(employee, self.target_device_id)

                    if not str(attend_id).isdigit():
                        raise UserError(_("Invalid UID for employee %s") % employee.name)

                    uid = int(attend_id)

                    # -------------------------------
                    # 2. Ensure user exists
                    # -------------------------------
                    user_exists = any(str(u.user_id) == str(attend_id) for u in device_users)

                    if not user_exists:
                        if not self.create_user_if_not_exist:
                            raise UserError(_("User not found in device"))

                        zk_device.set_user(
                            uid=uid,
                            name=employee.name,
                            privilege=0,
                            password='',
                            user_id=str(attend_id)
                        )

                        # refresh users
                        device_users = zk_device.get_users() or []

                    # -------------------------------
                    # 3. Transfer ALL Fingerprints
                    # -------------------------------
                    if self.transfer_finger:
                        fingerprints = self.env['zkteco.device.fingerprints'].search([
                            ('employee_id', '=', employee.id),
                            ('device_id', '=', self.source_device_id.id)
                        ])

                        fingers_to_send = []

                        for fp in fingerprints:
                            if not fp.template_data:
                                continue

                            template_bytes = base64.b64decode(fp.template_data)

                            finger_index = int(fp.finger_number) if str(fp.finger_number).isdigit() else 0

                            fingers_to_send.append(
                                Finger(uid, finger_index, 1, template_bytes)
                            )

                        if fingers_to_send:
                            zk_device.save_user_template(uid, fingers_to_send)

                    # -------------------------------
                    # 4. Transfer ALL Cards
                    # -------------------------------
                    if self.transfer_card:
                        cards = self.env['zkteco.device.card'].search([
                            ('employee_id', '=', employee.id),
                            ('device_id', '=', self.source_device_id.id)
                        ])

                        for card in cards:
                            card_str = str(card.card_number)

                            if not card_str.isdigit():
                                continue

                            zk_device.set_user(
                                uid=uid,
                                name=employee.name,
                                privilege=0,
                                password='',
                                user_id=str(attend_id),
                                card=int(card_str)
                            )

                    success.append(employee.name)

                except Exception as emp_error:
                    failed.append(f"{employee.name}: {str(emp_error)}")
                    continue

            zk_device.enable_device()

        except Exception as e:
            raise UserError(_("Error: %s") % str(e))

        finally:
            try:
                zk_device.disconnect()
            except:
                pass

        # -------------------------------
        # Final Notification
        # -------------------------------
        message = _("Success: %s") % (", ".join(success) or "None")

        if failed:
            message += _("\n\nFailed:\n%s") % "\n".join(failed)

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Batch Transfer Result'),
                'message': message,
                'sticky': True,
                'type': 'success' if not failed else 'warning',
            }
        }

    def _resolve_attend_id(self, employee, target_device):
        device_user = self.env['zkteco.attendance.machine'].search([
            ('employee_id', '=', employee.id),
            ('device_id', '=', target_device.id)
        ], limit=1)

        if device_user:
            return device_user.zkteco_device_attend_id
        
        other_device_user = self.env['zkteco.attendance.machine'].search([
            ('employee_id', '=', employee.id)
        ], limit=1)
        
        if other_device_user:
            attend_id = other_device_user.zkteco_device_attend_id
        else:
            raise UserError(_("Employee '%s' is not registered on any device (no Biometric User ID found) so they cannot be transferred.") % employee.name)

        # Create mapping for the target device so future attendance sync works
        self.env['zkteco.attendance.machine'].create({
            'employee_id': employee.id,
            'device_id': target_device.id,
            'zkteco_device_attend_id': attend_id,
            'zkteco_device_username': employee.name,
        })
        return attend_id

class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    def action_open_transfer_wizard(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Batch Transfer Biometrics',
            'res_model': 'zkteco.multi.employee.transfer.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_employee_ids': [(6, 0, self.ids)]
            }
        }