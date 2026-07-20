# -*- coding: utf-8 -*-
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2024 DOTSPRIME SYSTEM LLP
#    Email : sales@dotsprime.com / dotsprime@gmail.com
########################################################

import base64
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from ..zk import ZK
from ..zk.finger import Finger

class ZktecoFingerprintTransferWizard(models.TransientModel):
    """
    Wizard to select a ZKTeco device and transfer selected fingerprints for an employee.
    """
    _name = 'zkteco.fingerprint.transfer.wizard'
    _description = 'Transfer Employee Fingerprints to Device'

    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        required=True,
        readonly=True,
        default=lambda self: self.env.context.get('active_id')
    )

    device_id = fields.Many2one(
        'zkteco.device.setting',
        string='Target Device',
        required=True,
        help='Select the device to transfer fingerprints to.'
    )

    # Options
    create_user_if_not_exist = fields.Boolean(
        string="Create Employee in Target Device if Not Exists", 
        default=True,
        help="If checked, the employee will be newly created on the device if absent. Otherwise an error is raised."
    )
    transfer_finger = fields.Boolean(string="Transfer Fingerprints", default=True)
    transfer_card = fields.Boolean(string="Transfer RFID Cards")

    fingerprint_ids = fields.Many2many(
        'zkteco.device.fingerprints',
        relation='zkteco_fp_transfer_rel',
        string='Select Fingerprints to Transfer',
        domain="[('employee_id', '=', employee_id)]",
        help='Select whichever existing templates you want to send to the target device.'
    )

    card_ids = fields.Many2many(
        'zkteco.device.card',
        relation='zkteco_card_transfer_rel',
        string='Select RFID Cards to Transfer',
        domain="[('employee_id', '=', employee_id)]",
    )

    def action_transfer_fingerprints(self):
        self.ensure_one()

        if not self.transfer_finger and not self.transfer_card:
            raise ValidationError(_("Please select at least one data type to transfer (Fingerprint or Card)."))
        
        if self.transfer_finger and not self.fingerprint_ids:
            raise ValidationError(_("Please select at least one fingerprint to transfer."))
            
        if self.transfer_card and not self.card_ids:
            raise ValidationError(_("Please select at least one RFID card to transfer."))

        # 1. Ensure the employee has a device user mapped for the target device
        # If not mapped, we create a new random/next attend ID or simply fail.
        # It's better to fetch their attend ID. We can check if they are mapped to this device.
        device_user = self.env['zkteco.attendance.machine'].search([
            ('employee_id', '=', self.employee_id.id),
            ('device_id', '=', self.device_id.id)
        ], limit=1)

        # Let's try to get their attend ID from ANY device to reuse, or fallback to emp_id or generate.
        attend_id = False
        if device_user:
            attend_id = device_user.zkteco_device_attend_id
        else:
            # Let's see if they are registered on any other device
            other_device_user = self.env['zkteco.attendance.machine'].search([
                ('employee_id', '=', self.employee_id.id)
            ], limit=1)
            
            if other_device_user:
                attend_id = other_device_user.zkteco_device_attend_id
            
            if not attend_id:
                raise UserError(_("The employee is not registered on any device (no Biometric User ID found) and cannot be transferred. Please sync employee to the device first."))

            # Creating the mapping for the target device
            device_user = self.env['zkteco.attendance.machine'].create({
                'employee_id': self.employee_id.id,
                'device_id': self.device_id.id,
                'zkteco_device_attend_id': attend_id,
                'zkteco_device_username': self.employee_id.name,
            })

        # 2. Connect to device
        zk_zkteco_device_ip_address = self.device_id.zk_zkteco_device_ip_address
        zk_prot = self.device_id.zk_prot
        device_ip = zk_zkteco_device_ip_address
        device_port = zk_prot
        device_password = self.device_id.zkteco_device_pass or 0

        zk_device = ZK(device_ip, device_port, password=device_password)
        try:
            connection_result = zk_device.connect()
            if not connection_result:
                raise UserError(_("Failed to connect to the selected device."))
            
            # Disable device while uploading
            zk_device.disable_device()

            # Ensure user exists on device (so set template works)
            uid = int(attend_id) if str(attend_id).isdigit() else 0
            
            device_users = zk_device.get_users()
            user_exists = any(str(u.user_id) == str(attend_id) for u in device_users) if device_users else False
            
            if not user_exists:
                if self.create_user_if_not_exist:
                    zk_device.set_user(
                        uid=uid,
                        name=self.employee_id.name,
                        privilege=0,
                        password='',
                        user_id=str(attend_id)
                    )
                else:
                    raise UserError(_("User '%s' is not available in the target device. Please enable 'Create Employee' option or register them first.") % self.employee_id.name)

            # 3. Build Finger objects and send to device
            if self.transfer_finger:
                fingers_to_send = []
                for fp in self.fingerprint_ids:
                    if not fp.template_data:
                        continue
                    template_bytes = base64.b64decode(fp.template_data)
                    finger_num_str = str(fp.finger_number)
                    finger_index = int(finger_num_str) if finger_num_str.isdigit() else 0
                    # Finger(uid, fid, valid, template)
                    finger_obj = Finger(uid, finger_index, 1, template_bytes)
                    fingers_to_send.append(finger_obj)
    
                if fingers_to_send:
                    zk_device.save_user_template(uid, fingers_to_send)
                    
            # 4. Transfer Card
            if self.transfer_card:
                if self.card_ids:
                    card_record = self.card_ids[0]
                    card_str = str(card_record.card_number)
                    card_num = int(card_str) if card_str.isdigit() else 0
                    if card_num:
                        # Extract exact existing details to avoid firmware rejection
                        user_obj = next((u for u in device_users if str(u.user_id) == str(attend_id)), None)
                        
                        c_uid = user_obj.uid if user_obj else uid
                        c_name = user_obj.name if user_obj else self.employee_id.name
                        c_priv = user_obj.privilege if user_obj else 0
                        c_pwd = user_obj.password if user_obj else ''
                        c_grp = user_obj.group_id if user_obj else ''

                        try:
                            zk_device.set_user(
                                uid=c_uid,
                                name=c_name,
                                privilege=c_priv,
                                password=c_pwd,
                                group_id=str(c_grp),
                                user_id=str(attend_id),
                                card=card_num
                            )
                        except Exception as e:
                            raise UserError(_("The device rejected the RFID card update (%s).") % str(e))

            # Re-enable device
            zk_device.enable_device()
            
        except Exception as e:
            raise UserError(_("Error transferring fingerprints: %s") % str(e))
        finally:
            if zk_device.is_connect:
                try:
                    zk_device.disconnect()
                except:
                    pass

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Success'),
                'message': _('Fingerprints successfully transferred to %s.') % self.device_id.name,
                'type': 'success',
                'sticky': False,
            }
        }
