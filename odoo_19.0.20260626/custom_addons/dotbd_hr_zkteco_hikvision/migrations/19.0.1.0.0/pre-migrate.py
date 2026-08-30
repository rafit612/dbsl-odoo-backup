# -*- coding: utf-8 -*-
"""Backfill `vendor` when an existing database is moved onto this module.

WHO THIS IS FOR
---------------
A site already running `dotbd_hr_zk_attendance_suite` **or**
`dotbd_hr_hikvision_attendance_suite` that wants to add the other vendor's
hardware, and therefore has to switch to this combined module.

WHAT THIS SCRIPT DOES, AND WHAT IT DELIBERATELY DOES NOT
--------------------------------------------------------
It does exactly one thing: gives every pre-existing `biometric_device_details`
row a correct `vendor` value, chosen from evidence already in the database,
before the ORM adds the column with its `'zk'` default and quietly labels a
rack of Hikvision terminals as ZKTeco.

It does **not** perform the module swap itself. That is a real migration with
real data-loss risk and it is not something a `pre-migrate` hook can do
safely:

* This module and both standalone modules own the *same* model names, so
  `ir_model_data` rows for `biometric.device.details`, `daily.attendance`, the
  whole `dotbd.*` payroll engine and so on currently point at the standalone
  module. Uninstalling that module the ordinary way cascade-deletes those
  rows — and with them the devices, punches and payslips.
* The supported path is therefore: **re-home the XML IDs first, then install
  this module, then uninstall the standalone one** — never uninstall first.
  A worked procedure is below; run it on a *restored copy* of the database,
  verify the counts, and only then repeat it on production.

WHY THE BACKFILL IS EVIDENCE-BASED, NOT A FLAG
-----------------------------------------------
Asking the installer "which vendor were you on?" is one question with two
wrong answers available and no way to check. Every signal used below is a
fact already recorded by the old module's own device layer, so a database
that was genuinely on Hikvision cannot be mislabelled by someone
misremembering.
"""

import logging

_logger = logging.getLogger(__name__)


def _column_exists(cr, table, column):
    cr.execute("""
        SELECT 1 FROM information_schema.columns
        WHERE table_name = %s AND column_name = %s
    """, (table, column))
    return bool(cr.fetchone())


def _table_exists(cr, table):
    cr.execute("SELECT to_regclass(%s)", (table,))
    return cr.fetchone()[0] is not None


def migrate(cr, version):
    if not version:
        # Fresh install — nothing pre-existing to classify.
        return
    if not _table_exists(cr, 'biometric_device_details'):
        return
    if not _column_exists(cr, 'biometric_device_details', 'vendor'):
        # Odoo has not added the column yet (this hook runs before the ORM
        # sync on purpose). Add it ourselves so the UPDATEs below have
        # something to write into; the ORM will then find it already present
        # and leave the values alone instead of applying its 'zk' default.
        cr.execute("ALTER TABLE biometric_device_details ADD COLUMN vendor VARCHAR")
        _logger.info("Added biometric_device_details.vendor ahead of the ORM sync.")

    # ── Evidence 1: Hikvision-only columns that carry a value ─────────────
    # push_* columns exist only in the Hikvision schema. A non-null value in
    # any of them means that row was maintained by the Hikvision device
    # layer. Columns are checked for existence first: a ZKTeco-origin
    # database does not have them at all.
    hik_signals = [c for c in (
        'push_last_heartbeat', 'push_status', 'push_auto_registered',
        'push_configured_on', 'push_attlog_stamp', 'push_device_seen_time',
        'device_tz_raw', 'isapi_last_success',
    ) if _column_exists(cr, 'biometric_device_details', c)]
    if hik_signals:
        where = ' OR '.join('%s IS NOT NULL' % c for c in hik_signals)
        cr.execute("""
            UPDATE biometric_device_details SET vendor = 'hikvision'
            WHERE vendor IS NULL AND (%s)
        """ % where)
        _logger.info("Backfilled %s device(s) as Hikvision from %s.",
                     cr.rowcount, ', '.join(hik_signals))

    # ── Evidence 2: which raw-punch table actually holds this device's rows
    # The strongest signal there is: a device with rows in
    # hikvision_machine_attendance is a Hikvision device, full stop.
    for table, vendor in (('hikvision_machine_attendance', 'hikvision'),
                          ('zk_machine_attendance', 'zk')):
        if not _table_exists(cr, table):
            continue
        cr.execute("""
            UPDATE biometric_device_details d SET vendor = %%s
            WHERE d.vendor IS NULL
              AND EXISTS (SELECT 1 FROM %s r WHERE r.device_id = d.id)
        """ % table, (vendor,))
        if cr.rowcount:
            _logger.info("Backfilled %s device(s) as %s from %s rows.",
                         cr.rowcount, vendor, table)

    # ── Evidence 3: connection_mode, which is vendor-exclusive at the edges
    # 'adms' only ever meant ZKTeco; 'push' only ever meant Hikvision. The
    # shared 'direct'/'hybrid' values say nothing and are left alone here.
    cr.execute("""
        UPDATE biometric_device_details SET vendor = 'zk'
        WHERE vendor IS NULL AND connection_mode = 'adms'
    """)
    cr.execute("""
        UPDATE biometric_device_details SET vendor = 'hikvision'
        WHERE vendor IS NULL AND connection_mode = 'push'
    """)

    # ── Evidence 4: which module the rows came from ───────────────────────
    # Nothing above matched, so this is a 'direct'/'hybrid' device that has
    # never successfully talked to anything. Fall back to whichever
    # standalone module is installed in this database — a whole-database
    # signal, correct for every single-vendor site, which is exactly the
    # population this script serves.
    cr.execute("""
        SELECT name FROM ir_module_module
        WHERE name IN ('dotbd_hr_zk_attendance_suite',
                       'dotbd_hr_hikvision_attendance_suite')
          AND state IN ('installed', 'to upgrade', 'to remove')
    """)
    installed = {row[0] for row in cr.fetchall()}
    if installed == {'dotbd_hr_hikvision_attendance_suite'}:
        fallback = 'hikvision'
    else:
        # Both installed is impossible (each refuses the other), and neither
        # installed means the origin cannot be read from the database.
        fallback = 'zk'
    cr.execute("UPDATE biometric_device_details SET vendor = %s WHERE vendor IS NULL",
               (fallback,))
    if cr.rowcount:
        _logger.warning(
            "%s device(s) had no vendor evidence at all (never connected, "
            "'direct' or 'hybrid' mode, no punches) and were set to '%s' "
            "from the installed standalone module. CHECK THESE BY HAND on "
            "the device list before downloading attendance — a wrong vendor "
            "sends pyzk at an ISAPI terminal, or the reverse.",
            cr.rowcount, fallback)

    cr.execute("SELECT vendor, count(*) FROM biometric_device_details GROUP BY vendor")
    _logger.info("Vendor backfill result: %s", dict(cr.fetchall()))


# =============================================================================
# SWITCHING MODULES — the part this script cannot do for you
# =============================================================================
#
# Run every step against a RESTORED COPY first and compare the counts printed
# at the end against the same query on the original database.
#
# 1. Back up. Not "take a snapshot later" — back up now, and verify the dump
#    restores.
#
# 2. Re-home the shared XML IDs from the standalone module to this one, so
#    that uninstalling the standalone module later does not cascade-delete
#    the records they point at:
#
#        UPDATE ir_model_data
#           SET module = 'dotbd_hr_zkteco_hikvision'
#         WHERE module = 'dotbd_hr_zk_attendance_suite';   -- or the hikvision one
#
#    Then remove the rows that this module does not own, so nothing points at
#    a record that no longer exists:
#
#        DELETE FROM ir_model_data
#         WHERE module = 'dotbd_hr_zkteco_hikvision'
#           AND model = 'ir.ui.view'
#           AND res_id NOT IN (SELECT id FROM ir_ui_view);
#
# 3. Mark the standalone module uninstalled WITHOUT running its uninstall
#    (its records now belong to this module):
#
#        UPDATE ir_module_module SET state = 'uninstalled'
#         WHERE name IN ('dotbd_hr_zk_attendance_suite',
#                        'dotbd_hr_hikvision_attendance_suite');
#
#    This is also what gets past this module's pre_init_hook guard, which
#    refuses to install while either standalone module is present.
#
# 4. Install this module normally (-i dotbd_hr_zkteco_hikvision). The
#    migrate() above runs and backfills `vendor`.
#
# 5. Verify before trusting it:
#      * device count and vendor split on the device list
#      * raw punch counts per vendor table, against the pre-migration numbers
#      * open one device of each vendor and press Test Connection
#      * run one payslip for an employee who has punches from before the move
#
# 6. Only then point the second vendor's hardware at this database.
