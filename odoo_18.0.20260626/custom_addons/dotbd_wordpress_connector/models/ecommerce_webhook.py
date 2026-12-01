# -*- coding: utf-8 -*-
"""One row per registered WooCommerce webhook (backend, topic). Lets the
backend form show what's actually registered on the shop side, and gives a
place to react when WooCommerce disables one after too many failures.
"""
from odoo import fields, models


class EcommerceWebhook(models.Model):
    _name = 'dotbd.ecommerce.webhook'
    _description = 'E-commerce Webhook Registration'
    _order = 'backend_id, topic'

    backend_id = fields.Many2one(
        'dotbd.ecommerce.backend', string='Backend',
        required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='backend_id.company_id', store=True)
    topic = fields.Char(required=True)
    external_id = fields.Char(
        string='Shop Webhook ID', required=True,
        help="ID of this webhook on the shop side.")
    delivery_url = fields.Char()
    status = fields.Selection([
        ('active', 'Active'),
        ('paused', 'Paused'),
        ('disabled', 'Disabled'),
    ], default='active', required=True)
    failure_count = fields.Integer(default=0)
    last_checked = fields.Datetime()

    _sql_constraints = [
        ('topic_uniq', 'unique(backend_id, topic)',
         'This topic already has a webhook registered for this shop.'),
    ]

    def action_pause(self):
        """Stop this topic for now; the webhook and its settings stay on the
        shop, ready to be activated again."""
        for webhook in self:
            webhook.backend_id._woo_set_webhook_status(webhook, 'paused')

    def action_activate(self):
        for webhook in self:
            webhook.backend_id._woo_set_webhook_status(webhook, 'active')

    def action_reenable(self):
        for webhook in self:
            webhook.backend_id._woo_set_webhook_status(webhook, 'active')
