# -*- coding: utf-8 -*-
"""Append-only record of everything a portal user changed.

A non-user editing attendance is exactly what an auditor will ask about, so the
answer has to exist before they ask. Nothing in this module ever writes to or
unlinks an existing row; the ACL enforces that for everyone including admins.
"""
import json
import logging

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class KormiAuditLog(models.Model):
    _name = 'kormi.audit.log'
    _description = 'kormiDotHRM Audit Log'
    _order = 'id desc'

    user_id = fields.Many2one('res.users', required=True, index=True, readonly=True)
    employee_id = fields.Many2one('hr.employee', index=True, readonly=True,
                                  string='Target Employee')
    action = fields.Char(required=True, readonly=True, index=True)
    outcome = fields.Selection(
        [('applied', 'Applied'), ('proposed', 'Proposed'),
         ('refused', 'Refused'), ('error', 'Error')],
        required=True, default='applied', readonly=True, index=True)

    model_name = fields.Char('Model', readonly=True)
    res_id = fields.Integer('Record ID', readonly=True)

    values_before = fields.Text(readonly=True)
    values_after = fields.Text(readonly=True)
    note = fields.Char(readonly=True)

    ip = fields.Char('IP Address', readonly=True)
    device_id = fields.Many2one('kormi.device', readonly=True, ondelete='set null')
    latitude = fields.Float(digits=(10, 7), readonly=True)
    longitude = fields.Float(digits=(10, 7), readonly=True)

    logged_on = fields.Datetime(default=fields.Datetime.now, readonly=True, index=True)

    @api.model
    def _record(self, action, outcome='applied', employee=None, record=None,
                before=None, after=None, note=None, ip=None, device=None,
                latitude=None, longitude=None):
        """Write one audit row. Never raises — an audit failure must not mask
        the outcome of the operation being audited, but it is logged loudly."""
        try:
            vals = {
                'user_id': self.env.uid,
                'action': action,
                'outcome': outcome,
                'note': note,
                'ip': ip,
                'device_id': device.id if device else False,
                'latitude': latitude or 0.0,
                'longitude': longitude or 0.0,
            }
            if employee is not None:
                vals['employee_id'] = (
                    employee if isinstance(employee, int) else employee.id)
            if record is not None:
                vals['model_name'] = record._name
                vals['res_id'] = record.id
            if before is not None:
                vals['values_before'] = json.dumps(before, default=str, indent=None)
            if after is not None:
                vals['values_after'] = json.dumps(after, default=str, indent=None)
            return self.sudo().create(vals)
        except Exception:
            _logger.exception('kormi: FAILED TO WRITE AUDIT ROW for %r', action)
            return self.browse()

    def write(self, vals):
        raise UserError('Audit log entries cannot be modified.')

    def unlink(self):
        raise UserError('Audit log entries cannot be deleted.')
