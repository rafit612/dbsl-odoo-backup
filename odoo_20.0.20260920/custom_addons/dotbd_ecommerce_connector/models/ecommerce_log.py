# -*- coding: utf-8 -*-
"""One row per sync run, so a failed import is visible instead of silent."""
from odoo import api, fields, models


class EcommerceLog(models.Model):
    _name = 'dotbd.ecommerce.log'
    _description = 'E-commerce Sync Log'
    _order = 'create_date desc, id desc'

    name = fields.Char(required=True)
    backend_id = fields.Many2one(
        'dotbd.ecommerce.backend', string='Backend',
        required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(
        related='backend_id.company_id', store=True, index=True)
    operation = fields.Selection([
        ('test', 'Connection test'),
        ('product', 'Products'),
        ('customer', 'Customers'),
        ('order', 'Orders'),
        ('other', 'Other'),
    ], default='other', required=True)
    state = fields.Selection([
        ('running', 'Running'),
        ('done', 'Success'),
        ('warning', 'Partial'),
        ('error', 'Failed'),
    ], default='running', required=True, index=True)
    started_at = fields.Datetime(default=fields.Datetime.now, required=True)
    finished_at = fields.Datetime()
    duration = fields.Float(
        string='Duration (s)', compute='_compute_duration', store=True)
    record_count = fields.Integer(string='Records Handled')
    created_count = fields.Integer(string='Created')
    updated_count = fields.Integer(string='Updated')
    skipped_count = fields.Integer(string='Skipped')
    message = fields.Text()

    @api.depends('started_at', 'finished_at')
    def _compute_duration(self):
        for log in self:
            if log.started_at and log.finished_at:
                log.duration = (log.finished_at - log.started_at).total_seconds()
            else:
                log.duration = 0.0

    @api.model
    def start(self, backend, operation, name=None):
        return self.create({
            'name': name or '%s: %s' % (backend.display_name, operation),
            'backend_id': backend.id,
            'operation': operation,
        })

    def finish(self, state='done', message=None, counters=None):
        self.ensure_one()
        values = {
            'state': state,
            'finished_at': fields.Datetime.now(),
            'message': message,
        }
        values.update(counters or {})
        self.write(values)
        return self
