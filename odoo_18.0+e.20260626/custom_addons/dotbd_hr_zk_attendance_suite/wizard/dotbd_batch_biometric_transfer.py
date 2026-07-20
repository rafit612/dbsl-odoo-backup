# -*- coding: utf-8 -*-
#
# Batch Transfer Biometrics
# -------------------------
# Independent feature: pushes fingerprint templates already stored in THIS
# module (biometric.fp.template) for the selected employees onto a target
# ZK device, in one batch. It reads only this module's own data
# (biometric.fp.template / biometric.device.details / hr.employee.device_id_num)
# and uses this module's pyzk integration, so it does not depend on or clash
# with any other module. It is separate from the existing single-device
# template download/upload wizards.
import base64
import logging

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)

try:
    from zk import ZK
    from zk.finger import Finger
    from zk.user import User
except ImportError:
    try:
        from pyzk2 import ZK
        from pyzk2.finger import Finger
        from pyzk2.user import User
    except ImportError:
        _logger.error("Neither 'pyzk' nor 'pyzk2' is installed — "
                      "Batch Transfer Biometrics is unavailable.")


class DotbdBatchBiometricTransfer(models.TransientModel):
    _name = 'dotbd.batch.biometric.transfer'
    _description = 'Batch Transfer Biometrics to ZK Device'

    employee_ids = fields.Many2many(
        'hr.employee',
        string='Employees',
        required=True,
        default=lambda self: self.env.context.get('active_ids', []),
    )
    source_device_id = fields.Many2one(
        'biometric.device.details',
        string='Source Device',
        required=True,
        help="Device whose fingerprint templates stored in Odoo will be sent.",
    )
    target_device_id = fields.Many2one(
        'biometric.device.details',
        string='Target Device',
        required=True,
        help="Device the templates will be pushed to.",
    )
    create_user_if_not_exist = fields.Boolean(
        string="Create Employee on Target if Missing",
        default=True,
        help="If the employee's user ID is not on the target device, create it "
             "first; otherwise that employee is skipped.",
    )
    transfer_finger = fields.Boolean(string="Transfer Fingerprints", default=True)

    def action_transfer(self):
        self.ensure_one()

        if not self.employee_ids:
            raise ValidationError(_("No employees selected for transfer."))
        if not self.transfer_finger:
            raise ValidationError(_("Enable 'Transfer Fingerprints' to proceed."))
        if self.source_device_id == self.target_device_id:
            raise ValidationError(_("Source and target devices must be different."))

        target = self.target_device_id
        if not target.device_ip:
            raise UserError(_("Target device '%s' has no IP address configured.") % target.name)

        # Connect to the TARGET device using this module's own helper.
        zk = ZK(
            target.device_ip,
            port=target.port_number or 4370,
            password=target._get_device_password(),
            timeout=30,
            ommit_ping=True,
        )
        conn = target.device_connect(zk)
        if not conn:
            raise UserError(
                _("Could not connect to target device '%s' (%s:%s).")
                % (target.name, target.device_ip, target.port_number)
            )

        success, failed = [], []
        Template = self.env['biometric.fp.template']

        try:
            conn.disable_device()
            device_users = conn.get_users() or []
            existing_ids = {str(u.user_id) for u in device_users}

            for employee in self.employee_ids:
                try:
                    user_id = (employee.device_id_num or '').strip()
                    if not user_id or not user_id.isdigit():
                        raise UserError(
                            _("Employee '%s' has no numeric ZK Device User ID.") % employee.name
                        )
                    uid_int = int(user_id)
                    name = (employee.name or '')[:24]

                    # Ensure the user exists on the target device.
                    if user_id not in existing_ids:
                        if not self.create_user_if_not_exist:
                            raise UserError(
                                _("User %s is not on the target device.") % user_id
                            )
                        conn.set_user(uid=uid_int, name=name, user_id=user_id)
                        existing_ids.add(user_id)

                    # Pull THIS module's stored fingerprint templates for the
                    # employee on the SOURCE device.
                    templates = Template.search([
                        ('employee_id', '=', employee.id),
                        ('device_id', '=', self.source_device_id.id),
                        ('template_type', '=', 'finger'),
                    ])

                    finger_objs = []
                    for tpl in templates:
                        if not tpl.template_data:
                            continue
                        try:
                            finger_objs.append(Finger(
                                uid=uid_int,
                                fid=tpl.finger_index or 0,
                                valid=1,
                                template=base64.b64decode(tpl.template_data),
                            ))
                        except Exception as fe:
                            _logger.warning(
                                "Batch transfer: bad template for %s fid=%s: %s",
                                employee.name, tpl.finger_index, fe)

                    if finger_objs:
                        conn.save_user_template(
                            User(uid=uid_int, name=name, privilege=0, user_id=user_id),
                            finger_objs,
                        )
                        success.append("%s (%d)" % (employee.name, len(finger_objs)))
                        _logger.info("Batch transfer: %s -> %s: %d template(s)",
                                     employee.name, target.name, len(finger_objs))
                    else:
                        failed.append(_("%s: no fingerprint templates on source device") % employee.name)

                except Exception as emp_error:
                    failed.append("%s: %s" % (employee.name, emp_error))
                    continue

            conn.enable_device()

        finally:
            try:
                conn.disconnect()
            except Exception:
                pass

        message = _("Transferred: %s") % (", ".join(success) or _("None"))
        if failed:
            message += _("\n\nSkipped / Failed:\n%s") % "\n".join(failed)

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Batch Transfer Result'),
                'message': message,
                'sticky': True,
                'type': 'success' if not failed else 'warning',
            },
        }


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    def action_open_dotbd_batch_transfer(self):
        """Open the Batch Transfer Biometrics wizard for the selected employees."""
        return {
            'type': 'ir.actions.act_window',
            'name': _('Batch Transfer Biometrics'),
            'res_model': 'dotbd.batch.biometric.transfer',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_employee_ids': [
                    (6, 0, self.env.context.get('active_ids', self.ids))
                ],
            },
        }
