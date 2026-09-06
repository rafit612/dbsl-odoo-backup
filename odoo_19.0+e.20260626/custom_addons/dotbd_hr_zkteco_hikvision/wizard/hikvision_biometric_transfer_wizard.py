# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit
#
################################################################################
"""Copy user records + face photos from one Hikvision device's employee list
to another device, or to a brand-new one.

BETA — see the warning in the view and in BIOMETRIC_TRANSFER.md. This wizard
combines already-verified ISAPI calls (``iter_users``, ``create_user``,
``upload_face``, the ``deviceUserAlreadyExistFace`` delete-then-retry) into a
new multi-employee, multi-device batch flow. The individual calls are
verified live against a real device (see docs/ISAPI_REFERENCE.md); this exact
batch orchestration is not, hence beta.

Deliberately does NOT attempt fingerprint or card transfer:

- Fingerprint: Hikvision's ISAPI spec DOES define a download endpoint
  (``POST /ISAPI/AccessControl/FingerPrintDownload``, see
  docs/ISAPI_REFERENCE.md), but it is only *documented*, not verified against
  real hardware, and this client does not implement it. Per this module's own
  rule (CLAUDE.md: never write ISAPI code from memory/documentation alone —
  probe the live device first), we are not shipping an unverified read/write
  path for biometric data. This client only exposes ``capture_fingerprint``
  (an interactive live-touch capture) and ``delete_fingerprint``. Employees
  must re-touch the sensor on the new device (Employee -> Capture Fingerprint)
  until FingerPrintDownload is probed and verified — a real candidate for a
  future release, not a permanent limitation.
- Card: ISAPI also documents ``POST /ISAPI/AccessControl/CardInfo/Search``,
  same caveat — documented, not verified, not implemented here. The card
  number is also never persisted in Odoo today (see
  ``hikvision.card.enroll.wizard`` — a one-shot Transient field), so even once
  the read endpoint is verified, storage needs adding too. Employees must be
  re-enrolled via Employee -> Enrol Card for now.

Face is genuinely different from fingerprint here: Hikvision stores it as a
plain JPEG (``upload_face``), and Odoo already holds that same photo
(``hr.employee.image_1920``) as the source of truth. So there is no
"pull from device" step at all for face — we push directly from Odoo, which
sidesteps the algorithm-incompatibility problem the ZKTeco fingerprint
transfer has to warn about.
"""
import base64
import logging

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

from ..models.hikvision_isapi import (
    HikvisionError, HikvisionNotSupported, HikvisionResponseError,
)

_logger = logging.getLogger(__name__)


class HikvisionBiometricTransferWizard(models.TransientModel):
    _name = 'hikvision.biometric.transfer.wizard'
    _description = 'Copy Users & Face Photos Between Hikvision Devices (Beta)'

    # PHASE 4: no cross-vendor transfer, ever (CLAUDE.md rule #4) — added
    # ('vendor', '=', 'hikvision') to both domains alongside the pre-existing
    # connection_mode filter.
    source_device_id = fields.Many2one(
        'biometric.device.details', string='Copy Employee List From',
        domain=[('vendor', '=', 'hikvision'), ('connection_mode', '!=', 'push')],
        help='Optional. Reads the list of enrolled employees from this '
             "device (their employee numbers only — no biometric data is "
             "read from any device) and pre-fills the Employees field below. "
             'Leave empty and pick employees manually if you prefer.')
    target_device_id = fields.Many2one(
        'biometric.device.details', string='Target Device', required=True,
        domain=[('vendor', '=', 'hikvision'), ('connection_mode', '!=', 'push')],
        help='Device that will receive the users and face photos. Must be '
             'reachable directly (Direct/Hybrid) — a Cloud/push-only device '
             'cannot be written to on demand.')

    employee_ids = fields.Many2many(
        'hr.employee', string='Employees',
        help='Employees to copy to the target device.')

    sync_user = fields.Boolean(
        string='Create/Update User Record', default=True,
        help='Ensure each employee exists on the target device under their '
             'Device User ID and name.')
    sync_face = fields.Boolean(
        string='Push Face Photo', default=False,
        help="Uploads each employee's Odoo photo to the target device as "
             "their face template. OFF by default: Odoo auto-generates a "
             "placeholder avatar for every employee who never uploaded a "
             "real photo, and 'image_1920' is never empty because of it — "
             "there is no reliable way for this wizard to tell a real photo "
             "from a placeholder. Only enable this if you have checked that "
             "the selected employees have a real, correct photo uploaded.")

    result_summary = fields.Text(string='Result', readonly=True)

    @api.constrains('source_device_id', 'target_device_id')
    def _check_same_vendor(self):
        """The domain= on both fields above is UI-only — Odoo does not
        enforce fields.Many2one(domain=...) server-side, so a cross-vendor
        pair could otherwise reach this wizard via create()/write() without
        ever going through the form. CLAUDE.md rule #4 is "no cross-vendor
        transfer, ever" — enforce it for real here, not just as a UI hint."""
        for wiz in self:
            devices = wiz.source_device_id | wiz.target_device_id
            if devices and any(d.vendor != 'hikvision' for d in devices):
                raise ValidationError(_(
                    "Source and target must both be Hikvision devices. This "
                    "wizard only transfers between devices of the same "
                    "vendor — use the ZKTeco transfer wizard for ZKTeco "
                    "devices."))

    def action_load_from_source(self):
        """Pull the employee NUMBER list (not any biometric data) from the
        source device and match it to Odoo employees via Device User ID."""
        self.ensure_one()
        if not self.source_device_id:
            raise UserError(_("Pick a device in 'Copy Employee List From' first."))

        Employee = self.env['hr.employee'].sudo()
        matched = self.env['hr.employee']
        unmatched = []
        try:
            with self.source_device_id._get_isapi(timeout=30) as api:
                for raw in api.iter_users():
                    info = api.parse_user(raw)
                    emp = Employee.search(
                        [('device_id_num', '=', info['employee_no'])], limit=1)
                    if emp:
                        matched |= emp
                    else:
                        unmatched.append(info['employee_no'])
        except HikvisionError as error:
            raise UserError(_(
                "Could not read the employee list from '%(device)s'.\n\n%(error)s")
                % {'device': self.source_device_id.name, 'error': error})

        self.employee_ids = [(6, 0, matched.ids)]
        msg = _("Loaded %s employee(s) from '%s'.") % (
            len(matched), self.source_device_id.name)
        if unmatched:
            msg += _(
                "\n\n%s device user ID(s) on that device do not match any "
                "Odoo employee and were not added: %s"
            ) % (len(unmatched), ', '.join(unmatched[:20]))
        self.result_summary = msg
        return self._reopen()

    def _reopen(self):
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_transfer(self):
        self.ensure_one()
        if self.source_device_id and self.source_device_id == self.target_device_id:
            raise ValidationError(_(
                "Source and target device must be different."))
        if not self.employee_ids:
            raise UserError(_("Select at least one employee."))
        if not self.sync_user and not self.sync_face:
            raise UserError(_(
                "Select at least one thing to copy (User Record or Face Photo)."))

        target = self.target_device_id
        done, skipped, failed = [], [], []

        try:
            with target._get_isapi(timeout=60) as api:
                for employee in self.employee_ids:
                    pin = (employee.device_id_num or '').strip()
                    if not pin:
                        skipped.append(_("%s (no Device User ID set)") % employee.name)
                        continue

                    try:
                        exists = api.user_exists(pin)
                        if self.sync_user or self.sync_face:
                            if not exists:
                                api.create_user(pin, employee.name or pin)
                            elif self.sync_user:
                                api.modify_user(pin, name=employee.name or pin)

                        if self.sync_face:
                            # NOTE: we deliberately do NOT try to detect "no
                            # real photo" here. Odoo auto-fills image_1920 with
                            # a generated placeholder avatar for every employee
                            # who never uploaded one — confirmed on a fresh
                            # employee record — so the field is never actually
                            # empty and there is nothing reliable to check.
                            # That is exactly why sync_face defaults to False
                            # and the view warns before it is turned on.
                            image_bytes = base64.b64decode(employee.image_1920)
                            try:
                                api.upload_face(pin, image_bytes,
                                                name=employee.name or pin)
                            except HikvisionResponseError as face_err:
                                # Verified live on the single-employee
                                # Hikvision face wizard: the device rejects a
                                # second face for the same user instead of
                                # replacing it.
                                if face_err.sub_status == 'deviceUserAlreadyExistFace':
                                    api.delete_face(pin)
                                    api.upload_face(pin, image_bytes,
                                                    name=employee.name or pin)
                                else:
                                    raise

                        done.append(employee.name)
                    except HikvisionNotSupported as error:
                        failed.append("%s (%s)" % (employee.name, error))
                    except HikvisionError as error:
                        failed.append("%s (%s)" % (employee.name, error))
                        _logger.warning(
                            "Hikvision transfer failed for %s on %s: %s",
                            employee.name, target.name, error)
        except HikvisionError as error:
            target._record_isapi_result(False, str(error))
            raise UserError(_(
                "Could not reach the target device '%(device)s'.\n\n%(error)s")
                % {'device': target.name, 'error': error})

        target._record_isapi_result(not failed, '; '.join(failed) if failed else None)

        message = _("%(n)s employee(s) processed on '%(dev)s'.") % {
            'n': len(done), 'dev': target.name}
        if skipped:
            message += _("\n\nSkipped (%s):\n") % len(skipped)
            message += '\n'.join('  • %s' % s for s in skipped[:15])
        if failed:
            message += _("\n\nFailed (%s):\n") % len(failed)
            message += '\n'.join('  • %s' % s for s in failed[:15])
        message += _(
            "\n\nThis does NOT include fingerprints or cards — reading them "
            "off a device is not implemented/verified in this version. "
            "Re-enrol them individually on the target device "
            "(Employee -> Capture Fingerprint / Enrol Card).")

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Transfer Complete') if not failed else _('Transfer Finished With Errors'),
                'message': message,
                'type': 'warning' if (failed or skipped) else 'success',
                'sticky': True,
            },
        }
