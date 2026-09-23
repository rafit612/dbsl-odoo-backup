# -*- coding: utf-8 -*-
"""
Migration: 19.0.2.1.12 (pre-migrate)

Remove the stale hr.payslip form inheritance that older versions installed
through post_init_hook (views/hr_payslip_views.xml).

That view added an invisible <field name="late_check_in_ids"/> to the
hr.payslip form, but no model in this addon has ever defined that field on
hr.payslip — the payroll bridge works through payslip input lines instead.
On databases with hr_payroll_community installed, opening Employee Payslips
(or a payslip inside a batch) crashed the web client with:

    "hr.payslip"."late_check_in_ids" field is undefined

The row can be in the database in two shapes, and both are cleaned here:

* WITH its xml id, on databases where the view was created successfully
  (older builds registered late_check_in_ids on hr.payslip, so it validated).
  It was written with noupdate=True, so Odoo's normal stale-data cleanup
  (_process_end) skips it and it survives every module upgrade.

* WITHOUT any xml id — an orphan. On current builds Odoo's view validation
  rejects the arch ("Field late_check_in_ids does not exist in model
  hr.payslip"), but by then the INSERT has already been sent on the same
  cursor and post_init_hook caught the error without a savepoint, so the
  ir_ui_view row stayed behind while its ir_model_data row was never written.
  It is active, so it still breaks the payslip form.
"""

import logging

logger = logging.getLogger(__name__)

MODULE = 'dotbd_hr_hikvision_attendance_suite'
XMLID = 'hr_payslip_view_form'
# every name this view has shipped under, across the ZKTeco, Hikvision and
# combined builds — none of them define late_check_in_ids on hr.payslip
VIEW_NAMES = (
    'hr.payslip.view.form.inherit.hr.zk.attendance',
    'hr.payslip.view.form.inherit.hr.hikvision.attendance',
    'hr.payslip.view.form.inherit.biometric.attendance',
)


def migrate(cr, version):
    cr.execute(
        """
        SELECT v.id
          FROM ir_ui_view v
          LEFT JOIN ir_model_data d
                 ON d.model = 'ir.ui.view' AND d.res_id = v.id
         WHERE v.model = 'hr.payslip'
           AND (v.name IN %s OR (d.module = %s AND d.name = %s))
        """,
        (VIEW_NAMES, MODULE, XMLID))
    view_ids = [row[0] for row in cr.fetchall()]

    if not view_ids:
        logger.info("19.0.2.1.12 pre: no stale hr.payslip view to remove")
        return

    # Nothing has ever inherited it, but do not leave dangling children behind.
    cr.execute("UPDATE ir_ui_view SET inherit_id = NULL WHERE inherit_id IN %s",
               (tuple(view_ids),))
    cr.execute("DELETE FROM ir_model_data "
               "WHERE model = 'ir.ui.view' AND res_id IN %s", (tuple(view_ids),))
    cr.execute("DELETE FROM ir_ui_view WHERE id IN %s", (tuple(view_ids),))
    logger.info(
        "19.0.2.1.12 pre: removed %d stale hr.payslip view(s) %s — they "
        "referenced the undefined field late_check_in_ids",
        len(view_ids), view_ids)
