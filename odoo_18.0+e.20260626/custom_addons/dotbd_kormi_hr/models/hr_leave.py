# -*- coding: utf-8 -*-
"""Raise Kormi app notifications from the leave model itself.

Every path — Odoo web, an internal user in the app (call_kw), a portal manager
through /kormi/api/v1/portal/leave/* — ends in hr.leave.create() or a
write({'state': ...}) (checked in the 18.0, 19.0 and 19.5 sources: approve,
validate and refuse all write the state), so hooking here covers them all.

Notifications are a side effect: any error in them is logged and swallowed,
never allowed to stop the leave itself (19.5 renamed the leave-type field and
an unguarded hook once broke every leave creation there).
"""
import logging

from odoo import api, models

_logger = logging.getLogger(__name__)


class HrLeave(models.Model):
    _inherit = 'hr.leave'

    @api.model_create_multi
    def create(self, vals_list):
        leaves = super().create(vals_list)
        pending = leaves.filtered(lambda l: l.state in ('confirm', 'validate1'))
        if pending:
            try:
                with self.env.cr.savepoint():
                    self.env['kormi.notification']._notify_leave_request(pending)
            except Exception:
                _logger.exception('kormi: leave request notification failed for %s', pending.ids)
        return leaves

    def write(self, vals):
        before = {leave.id: leave.state for leave in self} if 'state' in vals else None
        result = super().write(vals)
        if before is not None:
            Notification = self.env['kormi.notification']
            for leave in self:
                if leave.state != before.get(leave.id) and leave.state in ('validate1', 'validate', 'refuse'):
                    try:
                        with self.env.cr.savepoint():
                            Notification._notify_leave_decision(leave, leave.state)
                    except Exception:
                        _logger.exception('kormi: leave decision notification failed for %s', leave.id)
        return result
