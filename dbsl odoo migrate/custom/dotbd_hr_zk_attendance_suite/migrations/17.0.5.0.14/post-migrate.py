# -*- coding: utf-8 -*-
"""Post-migration for the device-to-device biometric transfer feature.

Two jobs, both defensive:

1. Report how much of the new ``biometric.fp.template`` store is actually
   usable for a transfer. Templates are only transferable when they are linked
   to an employee AND to the device they came from, so orphans are counted and
   logged rather than silently ignored.

2. Repair the menu that the raw punch log hangs off. Earlier builds shipped
   that menuitem inside the raw-log view file, which the manifest loads BEFORE
   the file defining its parent menu — a fresh install failed outright, and an
   upgraded database could be left with the menu detached. Odoo recreates the
   menu from the corrected data file during this same upgrade, so here we only
   verify and log, and clear a dangling parent if one is found.

Nothing here writes to payroll or attendance data.
"""
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return

    _logger.info("dotbd biometric-transfer post-migrate: start (from %s)", version)

    # ── 1. Template store health ────────────────────────────────────────────
    cr.execute("SELECT to_regclass('biometric_fp_template')")
    if cr.fetchone()[0]:
        cr.execute("SELECT COUNT(*) FROM biometric_fp_template")
        total = cr.fetchone()[0]

        cr.execute("""
            SELECT COUNT(*) FROM biometric_fp_template
            WHERE template_type = 'finger'
              AND template_data IS NOT NULL
              AND employee_id IS NOT NULL
              AND device_id IS NOT NULL
        """)
        transferable = cr.fetchone()[0]

        cr.execute("""
            SELECT COUNT(*) FROM biometric_fp_template
            WHERE template_type = 'finger'
              AND template_data IS NOT NULL
              AND (employee_id IS NULL OR device_id IS NULL)
        """)
        orphans = cr.fetchone()[0]

        _logger.info(
            "dotbd biometric-transfer: %d stored template(s); %d ready to "
            "transfer; %d not transferable (missing employee or source device).",
            total, transferable, orphans)
        if orphans:
            _logger.warning(
                "dotbd biometric-transfer: %d fingerprint template(s) cannot be "
                "transferred because they are not linked to both an employee and "
                "a source device. Re-run 'Pull Fingerprints to Database' on the "
                "device after setting each employee's ZK Device User ID.",
                orphans)
        if total == 0:
            _logger.info(
                "dotbd biometric-transfer: no templates stored yet — run 'Pull "
                "Fingerprints to Database' on a device before using 'Copy Users "
                "to Another Device'.")

    # ── 2. Raw punch log menu sanity ────────────────────────────────────────
    # (menu id moved from the view file into the menus file; Odoo reloads both
    #  in this upgrade, so we only detect a leftover broken state.)
    cr.execute("""
        SELECT res_id FROM ir_model_data
        WHERE module = 'dotbd_hr_zk_attendance_suite'
          AND name = 'menu_zk_machine_attendance'
          AND model = 'ir.ui.menu'
    """)
    row = cr.fetchone()
    if row:
        cr.execute("""
            SELECT m.parent_id, p.id
            FROM ir_ui_menu m
            LEFT JOIN ir_ui_menu p ON p.id = m.parent_id
            WHERE m.id = %s
        """, (row[0],))
        found = cr.fetchone()
        if found and found[0] and not found[1]:
            # parent_id points at a menu that no longer exists
            cr.execute(
                "UPDATE ir_ui_menu SET parent_id = NULL WHERE id = %s", (row[0],))
            _logger.warning(
                "dotbd biometric-transfer: 'Raw Punch Log' menu had a dangling "
                "parent; cleared it so the menu tree stays valid.")
        else:
            _logger.info("dotbd biometric-transfer: raw punch log menu OK.")

    _logger.info("dotbd biometric-transfer post-migrate: done")
