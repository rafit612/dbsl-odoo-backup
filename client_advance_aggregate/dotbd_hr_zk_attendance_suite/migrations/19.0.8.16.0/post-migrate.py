# -*- coding: utf-8 -*-
# Hourly overtime (19.0.8.16.0): label the overtime lines that existed before
# the upgrade, so they show a type in Overtime Approval and reach the payslip.
#
#   * dotbd_ot_type   from the rules that produced the line
#   * dotbd_rule_rate from the rate the line already carries
#   * dotbd_work_location_id from the attendance the line belongs to
#
# Also removes a broken view that older versions left on the hr.payslip form.
#
# Nothing is recomputed: durations, rates and approvals stay as they are.
# Safe to run more than once (only lines without a type are touched).
import logging

from odoo import api, SUPERUSER_ID

_logger = logging.getLogger(__name__)
BATCH = 1000


def _remove_broken_payslip_view(env):
    """Delete the hr.payslip form extension older versions left behind.

    It refers to a field (late_check_in_ids) that does not exist, which can
    stop the payslip form of the other payroll application from opening.
    """
    views = env['ir.ui.view'].with_context(active_test=False).search([
        ('model', '=', 'hr.payslip'),
        ('name', '=', 'hr.payslip.view.form.inherit.hr.zk.attendance'),
    ])
    if views:
        env['ir.model.data'].search([
            ('model', '=', 'ir.ui.view'), ('res_id', 'in', views.ids)]).unlink()
        views.unlink()
        _logger.info("dotbd: removed %s broken hr.payslip view(s)", len(views))


def migrate(cr, version):
    if not version:
        return  # fresh install: nothing to migrate
    env = api.Environment(cr, SUPERUSER_ID, {})
    _remove_broken_payslip_view(env)
    Line = env['hr.attendance.overtime.line']
    if 'dotbd_ot_type' not in Line._fields:
        return
    lines = Line.search([('dotbd_ot_type', '=', False), ('duration', '>', 0)])
    total = len(lines)
    for start in range(0, total, BATCH):
        batch = lines[start:start + BATCH]
        attendances = env['hr.attendance'].search([
            ('employee_id', 'in', batch.employee_id.ids),
            ('check_in', 'in', batch.mapped('time_start')),
        ])
        location_by_key = {
            (att.employee_id.id, att.check_in): att.dotbd_work_location_id.id
            for att in attendances}
        for line in batch:
            # written through SQL-free ORM but without the approval stamp:
            # this is a label, not a decision by a user
            line.with_context(dotbd_restore_overtime=True).write({
                'dotbd_ot_type': line.rule_ids._dotbd_overtime_type(),
                'dotbd_rule_rate': line.amount_rate,
                'dotbd_work_location_id': location_by_key.get(
                    (line.employee_id.id, line.time_start), False),
            })
        env.flush_all()
    _logger.info("dotbd: labelled %s existing overtime line(s)", total)
