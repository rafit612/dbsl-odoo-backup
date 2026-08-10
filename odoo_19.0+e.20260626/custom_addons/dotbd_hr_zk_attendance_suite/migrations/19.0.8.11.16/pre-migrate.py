# -*- coding: utf-8 -*-
"""
Migration 19.0.8.11.16 — pre-migrate

The new UNIQUE(device_id_num, company_id) constraint on hr.employee fails
to install on databases where archived/duplicate employee records were
left holding a device_id_num that was later reassigned to their
replacement (active) record.

For every (device_id_num, company_id) group with more than one employee,
keep device_id_num on the active record (or, if none is active, the most
recently written one) and clear it on the rest. No employee records are
deleted; only the stale device mapping is cleared so it can be manually
re-linked if still needed.
"""
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return

    cr.execute("""
        SELECT device_id_num, company_id, array_agg(id ORDER BY active DESC, write_date DESC)
        FROM hr_employee
        WHERE device_id_num IS NOT NULL AND device_id_num != ''
        GROUP BY device_id_num, company_id
        HAVING count(*) > 1
    """)
    groups = cr.fetchall()

    if not groups:
        _logger.info("19.0.8.11.16 pre-migrate: no duplicate device_id_num found, nothing to do")
        return

    total_cleared = 0
    for device_id_num, company_id, ids in groups:
        keep_id = ids[0]
        clear_ids = ids[1:]
        cr.execute(
            "UPDATE hr_employee SET device_id_num = NULL WHERE id = ANY(%s)",
            (clear_ids,)
        )
        total_cleared += len(clear_ids)
        _logger.info(
            "19.0.8.11.16 pre-migrate: device_id_num=%s company_id=%s -> kept on employee %s, "
            "cleared on %s",
            device_id_num, company_id, keep_id, clear_ids
        )

    _logger.info(
        "19.0.8.11.16 pre-migrate: cleared device_id_num on %d duplicate employee record(s) "
        "across %d group(s)", total_cleared, len(groups)
    )
