from odoo import models, fields, api

class UptimeMonitorStatusLog(models.Model):
    _name = 'uptime.monitor.status.log'
    _description = 'Uptime Monitor Status Change Log'
    _order = 'timestamp desc'

    monitor_id = fields.Many2one('uptime.monitor', string='Monitor', required=True, ondelete='cascade', index=True)
    old_status = fields.Selection([
        ('0', 'Paused'),
        ('1', 'Not checked yet'),
        ('2', 'Up'),
        ('8', 'Seems down'),
        ('9', 'Down'),
    ], string='Old Status')
    new_status = fields.Selection([
        ('0', 'Paused'),
        ('1', 'Not checked yet'),
        ('2', 'Up'),
        ('8', 'Seems down'),
        ('9', 'Down'),
    ], string='New Status', required=True)
    timestamp = fields.Datetime(string='Timestamp', default=fields.Datetime.now, required=True, index=True)
    duration_seconds = fields.Integer(string='Duration in Old Status (seconds)', help='How long the monitor was in the old status')
    duration_hours = fields.Float(string='Duration in Old Status (hours)', compute='_compute_duration_hours', store=True)

    @api.depends('duration_seconds')
    def _compute_duration_hours(self):
        for record in self:
            record.duration_hours = record.duration_seconds / 3600.0 if record.duration_seconds else 0.0
