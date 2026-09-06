# -*- coding: utf-8 -*-
from odoo import models, fields, api


class MessengerSecurityEvent(models.Model):
    """Logs tampering / integrity signals reported by the mobile app.

    Examples of events captured:
      - APK signature mismatch  (app was repacked & resigned)
      - Rooted / jailbroken device
      - Mock-location enabled (driver is faking GPS)
      - Untrusted installer source (sideloaded outside Play Store)
      - Debugger attached at runtime

    Managers can review these to spot drivers using tampered apps.
    """
    _name = 'messenger.security.event'
    _description = 'Messenger App Security Event'
    _order = 'create_date desc'
    _rec_name = 'reason'

    user_id = fields.Many2one('res.users', string='User',
                              default=lambda self: self.env.user,
                              required=True, ondelete='cascade')
    employee_id = fields.Many2one('hr.employee', string='Employee',
                                  compute='_compute_employee', store=True)
    reason = fields.Char(string='Trigger',
                         help='What was happening when the report fired '
                              '(startup, trip_start, login, …)')

    signature_valid = fields.Boolean(string='Signature Valid', default=True)
    signature_sha = fields.Char(string='APK Signature SHA-256')
    installer = fields.Char(string='Installer Package')
    trusted_installer = fields.Boolean(string='Installed from Play Store')

    is_rooted = fields.Boolean(string='Rooted / Jailbroken')
    is_mock_location = fields.Boolean(string='Mock Location Enabled')
    is_dev_mode = fields.Boolean(string='Developer Mode On')
    is_debugger_attached = fields.Boolean(string='Debugger Attached')

    # ── AI guardrail signals ───────────────────────────────────────────
    is_ai_injection = fields.Boolean(
        string='AI Prompt-Injection Attempt',
        help='Set when the AI input sanitizer detected a jailbreak / '
             'role-override / "ignore previous instructions" pattern.')
    is_ai_secret_leak = fields.Boolean(
        string='AI Secret Redacted',
        help='Set when the AI redactor scrubbed a token-shaped string '
             'from a tool result or final answer.')
    is_ai_rate_limit = fields.Boolean(
        string='AI Rate Limit Hit',
        help='Set when a user exceeded the per-minute AI call limit.')

    severity = fields.Selection([
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
        ('critical', 'Critical'),
    ], compute='_compute_severity', store=True)

    raw = fields.Text(string='Raw Payload')

    @api.depends('user_id')
    def _compute_employee(self):
        for rec in self:
            rec.employee_id = self.env['hr.employee'].search(
                [('user_id', '=', rec.user_id.id)], limit=1)

    @api.depends('signature_valid', 'is_rooted', 'is_mock_location',
                 'is_debugger_attached', 'is_dev_mode',
                 'is_ai_injection', 'is_ai_secret_leak',
                 'is_ai_rate_limit')
    def _compute_severity(self):
        for rec in self:
            if not rec.signature_valid:
                rec.severity = 'critical'
            elif rec.is_ai_injection:
                rec.severity = 'high'
            elif rec.is_rooted and rec.is_mock_location:
                rec.severity = 'high'
            elif rec.is_rooted or rec.is_mock_location:
                rec.severity = 'medium'
            elif rec.is_debugger_attached:
                rec.severity = 'medium'
            elif rec.is_ai_secret_leak:
                rec.severity = 'medium'
            elif rec.is_ai_rate_limit:
                rec.severity = 'low'
            elif rec.is_dev_mode:
                rec.severity = 'low'
            else:
                rec.severity = 'low'
