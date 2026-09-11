# -- coding: utf-8 --
from odoo import models, fields


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    helpdesk_auto_close_resolved = fields.Boolean(
        string='Auto-close Resolved Tickets',
        config_parameter='helpdesk.auto_close_resolved',
    )
    helpdesk_auto_close_days = fields.Integer(
        string='Days Before Auto-close',
        config_parameter='helpdesk.auto_close_days',
        default=7,
    )
    helpdesk_notify_on_close = fields.Boolean(
        string='Notify on Ticket Closed',
        config_parameter='helpdesk.notify_on_close',
        default=True,
        help='Send an email to the customer and to the assignee/team leader whenever a ticket is closed.',
    )

    # ── False positive / spam filtering ─────────────────────────────────────
    helpdesk_spam_filter_enabled = fields.Boolean(
        string='Filter False Positive Tickets',
        config_parameter='helpdesk.spam_filter_enabled',
        default=True,
        help='Automatically archive tickets that match the blocklist below or look like '
             'duplicate/auto-reply submissions.',
    )
    helpdesk_spam_keywords = fields.Text(
        string='Blocked Keywords/Phrases',
        config_parameter='helpdesk.spam_keywords',
        help='Comma-separated list of keywords/phrases. A ticket whose subject or '
             'description contains one of these is automatically archived '
             '(useful for out-of-office/auto-reply emails).',
    )
    helpdesk_spam_blocked_domains = fields.Text(
        string='Blocked Sender Domains',
        config_parameter='helpdesk.spam_blocked_domains',
        help='Comma-separated list of email domains. Tickets from these domains are '
             'automatically archived.',
    )
    helpdesk_spam_dedup_window_minutes = fields.Integer(
        string='Duplicate Detection Window (minutes)',
        config_parameter='helpdesk.spam_dedup_window_minutes',
        default=10,
        help='If the same customer submits a ticket with the same subject within this '
             'many minutes, the new one is automatically archived as a duplicate. Set to 0 to disable.',
    )
