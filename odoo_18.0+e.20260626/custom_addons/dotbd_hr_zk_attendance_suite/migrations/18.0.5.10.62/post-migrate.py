# -*- coding: utf-8 -*-
"""
Migration: 18.0.5.10.62 (post-migrate)
Copy all existing group_payroll_access members into the new
group_dotbd_payroll_visible so existing users keep their payroll menu access
after the upgrade.
"""
import logging
logger = logging.getLogger(__name__)


def migrate(cr, version):
    # Get the new group id
    cr.execute("""
        SELECT res_id FROM ir_model_data
        WHERE module = 'dotbd_hr_zk_attendance_suite'
          AND name   = 'group_dotbd_payroll_visible'
    """)
    row = cr.fetchone()
    if not row:
        logger.warning("Migration 18.0.5.10.62: group_dotbd_payroll_visible not found — skipping")
        return
    new_group_id = row[0]

    # Get old group id
    cr.execute("""
        SELECT res_id FROM ir_model_data
        WHERE module = 'dotbd_hr_zk_attendance_suite'
          AND name   = 'group_payroll_access'
    """)
    row = cr.fetchone()
    if not row:
        logger.warning("Migration 18.0.5.10.62: group_payroll_access not found — skipping")
        return
    old_group_id = row[0]

    # Copy all members from old group → new group (ignore duplicates)
    cr.execute("""
        INSERT INTO res_groups_users_rel (gid, uid)
        SELECT %s, uid
        FROM   res_groups_users_rel
        WHERE  gid = %s
        ON CONFLICT DO NOTHING
    """, (new_group_id, old_group_id))

    logger.info(
        "Migration 18.0.5.10.62: copied %d users from group_payroll_access "
        "to group_dotbd_payroll_visible — existing payroll access preserved.",
        cr.rowcount)
