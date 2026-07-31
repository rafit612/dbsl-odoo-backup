# -*- coding: utf-8 -*-
# Backfill the new punch_date / punch_time columns on hikvision_machine_attendance for existing raw
# punch rows. These are stored `compute` fields (Punch Date / Punch Time,
# split out of Punching Time for the Raw Biometric Data list/export — see
# Crescent Syndicate report), so Odoo already recomputes them for every
# existing row as part of this same upgrade. This migration is a defensive
# safety net only: if any row was somehow left NULL (e.g. a compute error on
# a corrupt punching_time that got swallowed), it backfills it directly in UTC
# so the column is never left blank. It does not touch payroll.
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return

    cr.execute("SELECT to_regclass('hikvision_machine_attendance')")
    if not cr.fetchone()[0]:
        return

    cr.execute("""
        SELECT COUNT(*) FROM hikvision_machine_attendance
        WHERE punching_time IS NOT NULL AND punch_date IS NULL
    """)
    missing = cr.fetchone()[0]
    if not missing:
        _logger.info(
            "dotbd_hr_hikvision_attendance_suite %s post-migrate: punch_date/punch_time already "
            "populated for all rows, nothing to backfill.", version)
        return

    _logger.warning(
        "dotbd_hr_hikvision_attendance_suite %s post-migrate: %d row(s) missing punch_date after the "
        "normal compute pass — backfilling in UTC as a fallback.",
        version, missing)
    cr.execute("""
        UPDATE hikvision_machine_attendance
        SET punch_date = punching_time::date,
            punch_time = to_char(punching_time, 'HH24:MI:SS')
        WHERE punching_time IS NOT NULL AND punch_date IS NULL
    """)
    _logger.info("dotbd_hr_hikvision_attendance_suite %s post-migrate: backfilled %d row(s).",
                 version, cr.rowcount)
