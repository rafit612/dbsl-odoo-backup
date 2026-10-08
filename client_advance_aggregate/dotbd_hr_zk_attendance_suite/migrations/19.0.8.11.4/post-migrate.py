# -*- coding: utf-8 -*-
# Move old Shift Template <-> Employee many2many links into the new
# dotbd.shift.assignment through-model (per-employee roster date ranges).
import logging
_logger = logging.getLogger(__name__)


def migrate(cr, version):
    cr.execute("SELECT to_regclass('dotbd_shift_tpl_emp_rel')")
    if not cr.fetchone()[0]:
        return
    cr.execute("SELECT to_regclass('dotbd_shift_assignment')")
    if not cr.fetchone()[0]:
        return
    cr.execute("""
        INSERT INTO dotbd_shift_assignment
            (template_id, employee_id, company_id, create_uid, write_uid,
             create_date, write_date)
        SELECT r.tpl_id, r.emp_id, t.company_id, 1, 1, now(), now()
        FROM dotbd_shift_tpl_emp_rel r
        JOIN dotbd_shift_template t ON t.id = r.tpl_id
        WHERE NOT EXISTS (
            SELECT 1 FROM dotbd_shift_assignment a
            WHERE a.template_id = r.tpl_id AND a.employee_id = r.emp_id)
    """)
    _logger.info("dotbd: migrated %s shift->employee link(s) into assignments",
                 cr.rowcount)
