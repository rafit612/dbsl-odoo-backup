from odoo import models, fields, api
from datetime import timedelta

class UptimeMonitorIncident(models.Model):
    _name = 'uptime.monitor.incident'
    _description = 'Uptime Monitor Incident'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'start_time desc'
    _rec_name = 'display_name'

    monitor_id = fields.Many2one('uptime.monitor', string='Monitor', required=True, ondelete='cascade', index=True, tracking=True)
    start_time = fields.Datetime(string='Incident Start', required=True, index=True, tracking=True)
    end_time = fields.Datetime(string='Incident End', index=True, tracking=True)
    duration_seconds = fields.Integer(string='Duration (seconds)', compute='_compute_duration', store=True)
    duration_minutes = fields.Float(string='Duration (minutes)', compute='_compute_duration', store=True)
    duration_hours = fields.Float(string='Duration (hours)', compute='_compute_duration', store=True)
    duration_display = fields.Char(string='Duration', compute='_compute_duration_display')

    status = fields.Selection([
        ('ongoing', 'Ongoing'),
        ('resolved', 'Resolved'),
    ], string='Status', compute='_compute_status', store=True, default='ongoing', tracking=True)

    severity = fields.Selection([
        ('minor', 'Minor (< 5 min)'),
        ('moderate', 'Moderate (5-30 min)'),
        ('major', 'Major (30-60 min)'),
        ('critical', 'Critical (> 1 hour)'),
    ], string='Severity', compute='_compute_severity', store=True)

    display_name = fields.Char(string='Incident', compute='_compute_display_name', store=True)
    notes = fields.Text(string='Notes')

    # Related fields for easier filtering
    monitor_name = fields.Char(related='monitor_id.name', string='Monitor Name', store=True)
    monitor_url = fields.Char(related='monitor_id.url', string='Monitor URL', store=True)

    @api.depends('end_time')
    def _compute_status(self):
        for record in self:
            record.status = 'resolved' if record.end_time else 'ongoing'

    @api.depends('start_time', 'end_time')
    def _compute_duration(self):
        for record in self:
            if record.start_time and record.end_time:
                delta = record.end_time - record.start_time
                record.duration_seconds = int(delta.total_seconds())
                record.duration_minutes = delta.total_seconds() / 60.0
                record.duration_hours = delta.total_seconds() / 3600.0
            elif record.start_time and not record.end_time:
                # Ongoing incident - calculate current duration
                delta = fields.Datetime.now() - record.start_time
                record.duration_seconds = int(delta.total_seconds())
                record.duration_minutes = delta.total_seconds() / 60.0
                record.duration_hours = delta.total_seconds() / 3600.0
            else:
                record.duration_seconds = 0
                record.duration_minutes = 0.0
                record.duration_hours = 0.0

    @api.depends('duration_minutes', 'status')
    def _compute_severity(self):
        for record in self:
            if record.status == 'ongoing':
                record.severity = 'critical'
            elif record.duration_minutes < 5:
                record.severity = 'minor'
            elif record.duration_minutes < 30:
                record.severity = 'moderate'
            elif record.duration_minutes < 60:
                record.severity = 'major'
            else:
                record.severity = 'critical'

    @api.depends('duration_seconds', 'duration_minutes', 'duration_hours')
    def _compute_duration_display(self):
        for record in self:
            if record.duration_seconds < 60:
                record.duration_display = f"{record.duration_seconds}s"
            elif record.duration_minutes < 60:
                record.duration_display = f"{record.duration_minutes:.1f} min"
            else:
                hours = int(record.duration_hours)
                minutes = int((record.duration_hours - hours) * 60)
                record.duration_display = f"{hours}h {minutes}m"

    @api.depends('monitor_id', 'start_time', 'status')
    def _compute_display_name(self):
        for record in self:
            if record.monitor_id and record.start_time:
                status_label = '🔴 Ongoing' if record.status == 'ongoing' else '✅ Resolved'
                record.display_name = f"{record.monitor_id.name} - {status_label} ({record.start_time.strftime('%Y-%m-%d %H:%M')})"
            else:
                record.display_name = 'New Incident'

    def action_view_monitor(self):
        """View the related monitor"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Monitor',
            'res_model': 'uptime.monitor',
            'res_id': self.monitor_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_resolve(self):
        """Manually resolve an incident"""
        self.ensure_one()
        if not self.end_time:
            self.end_time = fields.Datetime.now()
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Incident Resolved',
                    'message': f'Incident for {self.monitor_id.name} marked as resolved',
                    'type': 'success',
                    'sticky': False,
                }
            }

    def action_add_note(self):
        """Open wizard to add notes to incident"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Add Incident Note',
            'res_model': 'uptime.monitor.incident',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    @api.model
    def create_incident(self, monitor_id, start_time=None):
        """Helper method to create incident from status change"""
        if not start_time:
            start_time = fields.Datetime.now()

        # Check if there's already an ongoing incident for this monitor
        existing = self.search([
            ('monitor_id', '=', monitor_id),
            ('status', '=', 'ongoing')
        ], limit=1)

        if existing:
            return existing

        return self.create({
            'monitor_id': monitor_id,
            'start_time': start_time,
        })

    @api.model
    def resolve_incident(self, monitor_id, end_time=None):
        """Helper method to resolve incident when monitor comes back up"""
        if not end_time:
            end_time = fields.Datetime.now()

        # Find ongoing incident for this monitor
        incident = self.search([
            ('monitor_id', '=', monitor_id),
            ('status', '=', 'ongoing')
        ], limit=1)

        if incident:
            incident.write({'end_time': end_time})
            return incident
        return False

    @api.model
    def get_incident_statistics(self, monitor_ids=None, days=30):
        """Get incident statistics for dashboard"""
        domain = [('start_time', '>=', fields.Datetime.now() - timedelta(days=days))]
        if monitor_ids:
            domain.append(('monitor_id', 'in', monitor_ids))

        incidents = self.search(domain)

        total_incidents = len(incidents)
        ongoing_incidents = len(incidents.filtered(lambda i: i.status == 'ongoing'))
        resolved_incidents = len(incidents.filtered(lambda i: i.status == 'resolved'))

        # Calculate MTTR (Mean Time To Resolution)
        resolved = incidents.filtered(lambda i: i.status == 'resolved')
        if resolved:
            mttr_minutes = sum(resolved.mapped('duration_minutes')) / len(resolved)
        else:
            mttr_minutes = 0

        # Count by severity
        severity_counts = {
            'minor': len(incidents.filtered(lambda i: i.severity == 'minor')),
            'moderate': len(incidents.filtered(lambda i: i.severity == 'moderate')),
            'major': len(incidents.filtered(lambda i: i.severity == 'major')),
            'critical': len(incidents.filtered(lambda i: i.severity == 'critical')),
        }

        return {
            'total_incidents': total_incidents,
            'ongoing_incidents': ongoing_incidents,
            'resolved_incidents': resolved_incidents,
            'mttr_minutes': mttr_minutes,
            'mttr_display': f"{mttr_minutes:.1f} min" if mttr_minutes < 60 else f"{mttr_minutes/60:.1f} hours",
            'severity_counts': severity_counts,
        }
