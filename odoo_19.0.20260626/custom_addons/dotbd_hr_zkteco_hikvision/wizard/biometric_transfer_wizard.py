# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit
#
################################################################################
"""Copy enrolled users + fingerprint templates from one ZKTeco device to another.

Flow: source device -> Odoo database (biometric.fp.template) -> target device.

The database is deliberately the middle step. It means the two devices never
need to be online at the same time, the templates stay available for re-use
(e.g. a replacement unit after a hardware failure), and a transfer can be
repeated without re-reading the source.

IMPORTANT — fingerprint templates are NOT a universal format. See
``_compatibility_report()`` for the checks and the honest warning shown to
the user before anything is written to a device.
"""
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
        # pyzk2 is the maintained fork on PyPI; it imports as 'pyzk2' and
        # exposes the same ZK/Finger/User classes. biometric_device_details.py
        # already falls back to it, so without this second branch a pyzk2-only
        # install had a working device layer but a silently disabled transfer
        # wizard — the log line below claimed "not installed" while the
        # library sat right there under its other name.
        from pyzk2 import ZK
        from pyzk2.finger import Finger
        from pyzk2.user import User
    except ImportError:
        ZK = None
        Finger = None
        User = None
        _logger.warning(
            "Neither 'pyzk' nor 'pyzk2' is installed — ZKTeco biometric "
            'transfer over a direct connection will be unavailable. ADMS '
            '(cloud) transfer and the whole Hikvision side still work.')


class BiometricTransferWizard(models.TransientModel):
    _name = 'dotbd.biometric.transfer.wizard'
    _description = 'Copy Users & Fingerprints Between Devices'

    # PHASE 4: no cross-vendor transfer, ever (CLAUDE.md rule #4) — a ZKTeco
    # fingerprint template is not portable to a Hikvision device (different
    # transport, different data format entirely), so both device pickers are
    # restricted to vendor='zk' at the field level, not just in the view.
    source_device_id = fields.Many2one(
        'biometric.device.details', string='Source Device', required=True,
        domain=[('vendor', '=', 'zk')],
        help='Device the fingerprint templates were originally enrolled on. '
             'Templates are read from the Odoo database — run "Pull '
             'Fingerprints to Database" on this device first if you have '
             'not already.')
    target_device_id = fields.Many2one(
        'biometric.device.details', string='Target Device', required=True,
        domain=[('vendor', '=', 'zk')],
        help='Device that will receive the users and their fingerprints.')

    employee_ids = fields.Many2many(
        'hr.employee', string='Employees',
        help='Leave empty to transfer every employee who has stored '
             'fingerprints from the source device.')

    create_user_if_missing = fields.Boolean(
        string='Create User on Target if Missing', default=True,
        help='Create the employee on the target device when they are not '
             'enrolled there yet. A device will refuse fingerprint templates '
             'for a PIN it does not know, so this is normally required.')

    overwrite_existing = fields.Boolean(
        string='Overwrite Existing Fingerprints', default=True,
        help='Replace templates already present on the target device for the '
             'same finger. Uncheck to keep whatever the target device '
             'already has.')

    # ── Informational / safety ────────────────────────────────────────────
    available_template_count = fields.Integer(
        string='Templates Found', compute='_compute_preview', readonly=True)
    available_employee_count = fields.Integer(
        string='Employees Found', compute='_compute_preview', readonly=True)
    compatibility_warning = fields.Text(
        string='Compatibility Check', compute='_compute_preview', readonly=True)
    compatibility_level = fields.Selection([
        ('ok', 'Compatible'),
        ('warn', 'Warning'),
        ('danger', 'High Risk'),
    ], compute='_compute_preview', readonly=True)

    # ── User-ID conflict check on the target device ───────────────────────
    conflict_ids = fields.One2many(
        'dotbd.biometric.transfer.conflict', 'wizard_id',
        string='User ID Conflicts')
    conflict_checked = fields.Boolean(
        string='Target Device Checked', default=False, readonly=True)
    conflict_summary = fields.Text(
        string='Conflict Summary', readonly=True)

    @api.constrains('source_device_id', 'target_device_id')
    def _check_same_vendor(self):
        """The domain= on both fields above is UI-only — Odoo does not
        enforce fields.Many2one(domain=...) server-side, so a cross-vendor
        pair could otherwise reach this wizard via create()/write() without
        ever going through the form. CLAUDE.md rule #4 is "no cross-vendor
        transfer, ever" — enforce it for real here, not just as a UI hint."""
        for wiz in self:
            devices = wiz.source_device_id | wiz.target_device_id
            if devices and any(d.vendor != 'zk' for d in devices):
                raise ValidationError(_(
                    "Source and target must both be ZKTeco devices. This "
                    "wizard only transfers between devices of the same "
                    "vendor — use the Hikvision transfer wizard for "
                    "Hikvision devices."))

    def _reset_conflicts(self):
        """Any change to what we are about to send invalidates a previous
        check — otherwise the user could resolve conflicts, change the device,
        and transfer against stale answers."""
        for wiz in self:
            wiz.conflict_ids.unlink()
            wiz.conflict_checked = False
            wiz.conflict_summary = False

    @api.onchange('source_device_id', 'target_device_id', 'employee_ids')
    def _onchange_invalidate_conflict_check(self):
        self.conflict_checked = False
        self.conflict_summary = False
        self.conflict_ids = [(5, 0, 0)]

    # ------------------------------------------------------------------
    # Preview / compatibility
    # ------------------------------------------------------------------
    def _matching_templates(self):
        """Fingerprint templates stored from the source device for the
        selected employees (or all employees when none are selected)."""
        self.ensure_one()
        if not self.source_device_id:
            return self.env['biometric.fp.template']
        domain = [
            ('device_id', '=', self.source_device_id.id),
            ('template_type', '=', 'finger'),
            ('template_data', '!=', False),
        ]
        if self.employee_ids:
            domain.append(('employee_id', 'in', self.employee_ids.ids))
        return self.env['biometric.fp.template'].sudo().search(domain)

    def _compatibility_report(self):
        """Compare the two devices and return (level, message).

        Fingerprint templates are produced by the reader's matching algorithm.
        A template captured by ZKFinger v9 is not readable by a v10 reader (and
        vice-versa) — the device usually still ACCEPTS the upload, then simply
        never matches the finger. That silent failure is the single most
        important thing to warn about here, so we are deliberately blunt.
        """
        self.ensure_one()
        src, dst = self.source_device_id, self.target_device_id
        if not src or not dst:
            return 'ok', ''

        if src == dst:
            return 'danger', _(
                "Source and target are the same device — nothing to transfer.")

        # problems  -> blocking-level risk (red)
        # notes     -> genuine concerns worth reading (amber)
        # confirmed -> positive findings; must NOT raise the severity
        problems, notes, confirmed = [], [], []

        # 1. Fingerprint algorithm version — the decisive one.
        s_fp = (src.fp_version or '').strip()
        d_fp = (dst.fp_version or '').strip()
        if s_fp and d_fp:
            if s_fp != d_fp:
                problems.append(_(
                    "Fingerprint algorithm differs: source is ZKFinger '%(s)s', "
                    "target is ZKFinger '%(d)s'. Templates from one version are "
                    "normally NOT readable by the other. The device will most "
                    "likely accept the upload without any error and then fail "
                    "to recognise the finger — employees would have to re-enrol "
                    "on the target device.",
                    s=s_fp, d=d_fp))
            else:
                confirmed.append(
                    _("Fingerprint algorithm matches (ZKFinger %s).") % s_fp)
        else:
            notes.append(_(
                "Fingerprint algorithm version is unknown for at least one "
                "device (run 'Refresh Info' on both to read it). Cannot verify "
                "template compatibility in advance."))

        # 2. Device model / platform.
        s_model = (src.device_name_from_device or src.platform or '').strip()
        d_model = (dst.device_name_from_device or dst.platform or '').strip()
        if s_model and d_model:
            if s_model != d_model:
                notes.append(_(
                    "Different device models ('%(s)s' vs '%(d)s'). This is often "
                    "fine when the fingerprint algorithm matches, but identical "
                    "models are the safest.", s=s_model, d=d_model))
            else:
                confirmed.append(_("Same device model (%s).") % s_model)

        # 3. Firmware.
        s_fw = (src.firmware_version or '').strip()
        d_fw = (dst.firmware_version or '').strip()
        if s_fw and d_fw and s_fw != d_fw:
            notes.append(_(
                "Different firmware versions ('%(s)s' vs '%(d)s').", s=s_fw, d=d_fw))

        if problems:
            body = _("NOT RECOMMENDED — this transfer is likely to fail silently:\n")
            body += '\n'.join('  • %s' % p for p in problems)
            if notes:
                body += _("\n\nAlso note:\n") + '\n'.join('  • %s' % n for n in notes)
            body += _(
                "\n\nSafest option: transfer only between devices of the same "
                "model with the same fingerprint algorithm version. If you "
                "continue anyway, verify on the target device that a few "
                "employees can actually authenticate BEFORE relying on it for "
                "live attendance.")
            return 'danger', body

        if notes:
            body = _("Please review before continuing:\n")
            body += '\n'.join('  • %s' % n for n in notes)
            if confirmed:
                body += _("\n\nChecks that passed:\n") + \
                    '\n'.join('  • %s' % c for c in confirmed)
            body += _(
                "\n\nAfter the transfer, always test a few employees on the "
                "target device before relying on it for live attendance.")
            return 'warn', body

        body = ''
        if confirmed:
            body = _("Checks that passed:\n") + \
                '\n'.join('  • %s' % c for c in confirmed) + '\n\n'
        body += _(
            "Devices look compatible. Even so, please verify a few employees "
            "on the target device before relying on it for live attendance — "
            "testing on the device is the only way to be certain.")
        return 'ok', body

    @api.depends('source_device_id', 'target_device_id', 'employee_ids')
    def _compute_preview(self):
        for wiz in self:
            templates = wiz._matching_templates()
            wiz.available_template_count = len(templates)
            wiz.available_employee_count = len(templates.mapped('employee_id'))
            level, message = wiz._compatibility_report()
            wiz.compatibility_level = level
            wiz.compatibility_warning = message

    # ------------------------------------------------------------------
    # Target-device user ID conflict check
    # ------------------------------------------------------------------
    @staticmethod
    def _names_look_same(a, b):
        """Loose name comparison — device names are truncated (usually 24
        chars), case-inconsistent and often lack punctuation, so an exact
        match would report false conflicts constantly."""
        norm = lambda s: ''.join(ch for ch in (s or '').lower() if ch.isalnum())
        na, nb = norm(a), norm(b)
        if not na or not nb:
            return False
        return na.startswith(nb) or nb.startswith(na)

    def _next_free_pin(self, taken):
        """Smallest positive PIN not used on the device and not already
        handed out during this resolution pass."""
        candidate = 1
        while str(candidate) in taken:
            candidate += 1
        return str(candidate)

    def action_check_target(self):
        """Read the target device's user list and flag every employee whose
        ZK Device User ID is already used by somebody else there.

        Writing a template onto a PIN that belongs to a different person is
        the worst outcome this tool could produce, so it is surfaced before
        anything is written rather than discovered afterwards.
        """
        self.ensure_one()
        if not self.source_device_id or not self.target_device_id:
            raise UserError(_("Choose both a source and a target device first."))
        if self.source_device_id == self.target_device_id:
            raise ValidationError(_("Source and target device must be different."))

        self._reset_conflicts()

        templates = self._matching_templates()
        employees = templates.mapped('employee_id')
        if not employees:
            self.conflict_summary = _(
                "No employees to check — no stored fingerprint templates were "
                "found for the source device.")
            self.conflict_checked = True
            return self._reopen()

        if self.target_device_id.connection_mode == 'adms':
            # A cloud device cannot be queried on demand; it only talks to us
            # when it polls. Saying "no conflicts" here would be a lie.
            self.conflict_checked = True
            self.conflict_summary = _(
                "This target is a Cloud (ADMS) device, which Odoo cannot query "
                "on demand — it only contacts the server on its own schedule. "
                "Existing user IDs therefore cannot be verified in advance.\n\n"
                "Before transferring, check on the device itself (or in its own "
                "software) that these PINs are free or already belong to the "
                "same people:\n%s"
            ) % ', '.join(sorted(
                (e.device_id_num or '?') for e in employees)[:40])
            return self._reopen()

        if globals().get('ZK') is None:
            raise UserError(_(
                "The 'pyzk' library is not installed on this server, so the "
                "target device cannot be checked."))

        device = self.target_device_id
        zk = ZK(device.device_ip, port=device.port_number, timeout=60,
                password=device._get_device_password(), ommit_ping=True)
        conn = device.device_connect(zk)
        if not conn:
            raise UserError(_(
                "Could not connect to the target device '%s' to check it.")
                % device.name)
        try:
            device_users = conn.get_users() or []
        finally:
            try:
                conn.disconnect()
            except Exception:
                pass

        by_pin = {str(u.user_id): u for u in device_users}
        taken = set(by_pin)
        Conflict = self.env['dotbd.biometric.transfer.conflict']
        conflicts = matched = missing_pin = free = 0

        for emp in employees:
            pin = (emp.device_id_num or '').strip()
            if not pin.isdigit():
                missing_pin += 1
                continue
            existing = by_pin.get(pin)
            if not existing:
                free += 1
                continue
            if self._names_look_same(existing.name, emp.name):
                matched += 1          # same person already there — fine
                continue
            conflicts += 1
            taken.add(pin)
            suggestion = self._next_free_pin(taken)
            taken.add(suggestion)
            Conflict.create({
                'wizard_id': self.id,
                'employee_id': emp.id,
                'requested_pin': pin,
                'existing_name': existing.name or _('(unnamed)'),
                'resolution': 'skip',
                'new_pin': suggestion,
            })

        self.conflict_checked = True
        parts = [_("Checked %s user(s) on '%s'.") % (len(device_users), device.name)]
        if free:
            parts.append(_("%s employee(s): user ID free.") % free)
        if matched:
            parts.append(_("%s employee(s): already enrolled there under the "
                           "same name.") % matched)
        if missing_pin:
            parts.append(_("%s employee(s) skipped: no numeric device user ID.")
                         % missing_pin)
        if conflicts:
            parts.append(_(
                "%s CONFLICT(S): the user ID is already used by a different "
                "person on the target device. Resolve each one below before "
                "transferring.") % conflicts)
        else:
            parts.append(_("No user ID conflicts found."))
        self.conflict_summary = '\n'.join(parts)
        return self._reopen()

    def action_resolve_auto(self):
        """Give every unresolved conflict the next free user ID."""
        self.ensure_one()
        pending = self.conflict_ids.filtered(lambda c: c.resolution == 'skip')
        for line in pending:
            line.resolution = 'new_pin'
        return self._reopen()

    def action_resolve_skip_all(self):
        self.ensure_one()
        self.conflict_ids.write({'resolution': 'skip'})
        return self._reopen()

    def _reopen(self):
        """Keep the dialog open after a button press."""
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    # ------------------------------------------------------------------
    # Transfer
    # ------------------------------------------------------------------
    def action_transfer(self):
        self.ensure_one()

        if self.source_device_id == self.target_device_id:
            raise ValidationError(_(
                "Source and target device must be different."))

        templates = self._matching_templates()
        if not templates:
            raise UserError(_(
                "No stored fingerprint templates found for the source device "
                "'%s'.\n\nRun 'Pull Fingerprints to Database' on the source "
                "device first, then try again.") % self.source_device_id.name)

        # Group templates per employee.
        per_employee = {}
        for tpl in templates:
            if not tpl.employee_id:
                continue
            per_employee.setdefault(tpl.employee_id, []).append(tpl)

        if not per_employee:
            raise UserError(_(
                "The stored templates are not linked to any employee, so they "
                "cannot be transferred."))

        # Apply the answers given for user-ID conflicts. Anything still marked
        # 'skip' is dropped rather than written onto somebody else's PIN.
        conflict_skips = []
        for line in self.conflict_ids:
            emp = line.employee_id
            if line.resolution == 'skip':
                per_employee.pop(emp, None)
                conflict_skips.append(_(
                    "%(emp)s (user ID %(pin)s is used by '%(other)s' on the "
                    "target — left unresolved)",
                    emp=emp.name, pin=line.requested_pin,
                    other=line.existing_name))
            elif line.resolution == 'new_pin':
                new_pin = (line.new_pin or '').strip()
                if not new_pin.isdigit():
                    raise ValidationError(_(
                        "The new user ID for %s must be a number.") % emp.name)
                # Changing device_id_num re-points the employee on EVERY device,
                # which is why the view warns the source device needs re-syncing.
                emp.sudo().device_id_num = new_pin
            # 'overwrite' -> deliberately leave the PIN as-is and let the
            # target user record be replaced.

        if not per_employee:
            raise UserError(_(
                "Every selected employee was skipped because of an unresolved "
                "user ID conflict on the target device. Resolve the conflicts "
                "listed in the wizard, then transfer again."))

        if self.target_device_id.connection_mode == 'adms':
            return self._transfer_via_adms(per_employee, conflict_skips)
        return self._transfer_via_tcp(per_employee, conflict_skips)

    def _transfer_via_adms(self, per_employee, pre_skipped=None):
        """Queue ADMS commands — a cloud/push device is not directly
        reachable, it collects its commands on the next poll."""
        self.ensure_one()
        Command = self.env['adms.device.command'].sudo()
        device = self.target_device_id
        queued = 0
        skipped = list(pre_skipped or [])

        for employee, tpls in per_employee.items():
            pin = (employee.device_id_num or '').strip()
            if not pin.isdigit():
                skipped.append(_("%s (no numeric device user ID)") % employee.name)
                continue

            # The user record must exist before the device accepts templates.
            if self.create_user_if_missing:
                Command.create({
                    'device_id': device.id,
                    'command_type': 'sync_user',
                    'employee_id': employee.id,
                })
                queued += 1

            for tpl in tpls:
                Command.create({
                    'device_id': device.id,
                    'command_type': 'sync_template',
                    'employee_id': employee.id,
                    'template_id': tpl.id,
                    'finger_index': tpl.finger_index or 0,
                })
                queued += 1

        return self._notify_result(
            title=_('Commands Queued'),
            message=_(
                "%(n)s command(s) queued for '%(dev)s'. The device will apply "
                "them the next time it contacts the server — this is not "
                "instant.\n\nTrack progress in the device's Commands list, "
                "then test a few employees on the device before relying on it.",
                n=queued, dev=device.name),
            skipped=skipped,
            sticky=True,
        )

    def _transfer_via_tcp(self, per_employee, pre_skipped=None):
        """Direct LAN transfer over the pyzk binary protocol."""
        self.ensure_one()
        if ZK is None:
            raise UserError(_(
                "The 'pyzk' Python library is not installed on the server, so "
                "a direct transfer is not possible."))

        device = self.target_device_id
        zk = ZK(device.device_ip, port=device.port_number, timeout=120,
                password=device._get_device_password(), ommit_ping=True)
        conn = device.device_connect(zk)
        if not conn:
            raise UserError(_(
                "Could not connect to the target device '%s'.") % device.name)

        done_emp, done_tpl = 0, 0
        skipped = list(pre_skipped or [])
        try:
            conn.disable_device()
            device_users = conn.get_users() or []

            for employee, tpls in per_employee.items():
                pin = (employee.device_id_num or '').strip()
                if not pin.isdigit():
                    skipped.append(_("%s (no numeric device user ID)") % employee.name)
                    continue

                try:
                    # A device stores templates against its INTERNAL uid, which
                    # is not necessarily the PIN. Resolving this wrong writes
                    # the fingerprints onto a different person.
                    existing = next(
                        (u for u in device_users if str(u.user_id) == str(pin)), None)

                    if existing:
                        uid = existing.uid
                        name = existing.name or employee.name or ''
                        privilege = existing.privilege or 0
                        password = existing.password or ''
                        group_id = str(existing.group_id or '')
                    else:
                        if not self.create_user_if_missing:
                            skipped.append(_(
                                "%s (not enrolled on target, creation disabled)")
                                % employee.name)
                            continue
                        uid = int(pin)
                        name = (employee.name or '')[:24]
                        privilege, password, group_id = 0, '', ''
                        conn.set_user(uid=uid, name=name, privilege=privilege,
                                      password=password, user_id=str(pin))
                        # Re-read so we pick up the uid the device actually used.
                        device_users = conn.get_users() or []
                        created = next(
                            (u for u in device_users if str(u.user_id) == str(pin)), None)
                        if created:
                            uid = created.uid

                    fingers = []
                    for tpl in tpls:
                        raw = tpl.template_data
                        if not raw:
                            continue
                        try:
                            payload = base64.b64decode(raw)
                        except Exception as exc:
                            _logger.warning(
                                "Transfer: bad template for %s fid=%s: %s",
                                employee.name, tpl.finger_index, exc)
                            continue
                        fingers.append(Finger(
                            uid=uid, fid=tpl.finger_index or 0, valid=1,
                            template=payload))

                    if not fingers:
                        skipped.append(_("%s (no readable template data)") % employee.name)
                        continue

                    conn.save_user_template(
                        User(uid=uid, name=name[:24], privilege=privilege,
                             password=password, group_id=group_id,
                             user_id=str(pin)),
                        fingers)
                    done_emp += 1
                    done_tpl += len(fingers)
                    _logger.info("Transfer: %s -> %s: uid=%s, %d template(s)",
                                 employee.name, device.name, uid, len(fingers))

                except Exception as exc:
                    skipped.append("%s (%s)" % (employee.name, exc))
                    _logger.warning("Transfer failed for %s on %s: %s",
                                    employee.name, device.name, exc)
        finally:
            try:
                conn.enable_device()
            except Exception:
                pass
            try:
                conn.disconnect()
            except Exception:
                pass

        return self._notify_result(
            title=_('Transfer Complete'),
            message=_(
                "%(e)s employee(s) and %(t)s fingerprint template(s) written to "
                "'%(dev)s'.\n\nNow test a few of these employees on the device "
                "— a device can accept a template and still fail to match it.",
                e=done_emp, t=done_tpl, dev=device.name),
            skipped=skipped,
        )

    def _notify_result(self, title, message, skipped=None, sticky=True):
        if skipped:
            shown = skipped[:10]
            message += _("\n\nSkipped (%s):\n") % len(skipped)
            message += '\n'.join('  • %s' % s for s in shown)
            if len(skipped) > len(shown):
                message += _("\n  … and %s more.") % (len(skipped) - len(shown))
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': title,
                'message': message,
                'type': 'warning' if skipped else 'success',
                'sticky': sticky,
            },
        }


class BiometricTransferConflict(models.TransientModel):
    """One employee whose device user ID is already taken on the target device
    by somebody else."""
    _name = 'dotbd.biometric.transfer.conflict'
    _description = 'Transfer User ID Conflict'

    wizard_id = fields.Many2one(
        'dotbd.biometric.transfer.wizard', required=True, ondelete='cascade')
    employee_id = fields.Many2one('hr.employee', string='Employee',
                                  readonly=True)
    requested_pin = fields.Char(string='User ID', readonly=True,
                                help="The employee's current ZK Device User ID.")
    existing_name = fields.Char(
        string='Already Used By', readonly=True,
        help='The name the target device shows for this user ID.')
    resolution = fields.Selection([
        ('skip', 'Skip this employee'),
        ('new_pin', 'Give a new user ID'),
        ('overwrite', 'Overwrite the user on the target'),
    ], string='Resolution', default='skip', required=True)
    new_pin = fields.Char(
        string='New User ID',
        help='Used when the resolution is "Give a new user ID". Pre-filled '
             'with the first free ID on the target device; you can change it.')

    @api.constrains('resolution', 'new_pin')
    def _check_new_pin(self):
        for line in self:
            if line.resolution == 'new_pin':
                if not (line.new_pin or '').strip().isdigit():
                    raise ValidationError(_(
                        "The new user ID for %s must be a number.")
                        % (line.employee_id.name or ''))
