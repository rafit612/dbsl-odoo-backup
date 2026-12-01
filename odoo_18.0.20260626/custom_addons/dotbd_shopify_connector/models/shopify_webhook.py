# -*- coding: utf-8 -*-
"""One row per Shopify webhook topic the store sends to Odoo.

Shopify has no "paused" subscription, so Pause deletes the subscription on
Shopify and keeps this row (topic, settings) in Odoo; Activate creates it
again. Nothing has to be set up twice.
"""
from odoo import _, fields, models

from ..tools.shopify_api import ShopifyError

SUBSCRIPTION_CREATE = """
mutation($topic: WebhookSubscriptionTopic!, $sub: WebhookSubscriptionInput!) {
  webhookSubscriptionCreate(topic: $topic, webhookSubscription: $sub) {
    webhookSubscription { id } userErrors { field message } } }"""
SUBSCRIPTION_DELETE = """
mutation($id: ID!) { webhookSubscriptionDelete(id: $id) { deletedWebhookSubscriptionId userErrors { field message } } }"""


class ShopifyWebhook(models.Model):
    _name = 'dotbd.shopify.webhook'
    _description = 'Shopify Webhook'
    _order = 'store_id, topic'

    store_id = fields.Many2one('dotbd.shopify.store', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='store_id.company_id', store=True)
    topic = fields.Char(required=True, help="GraphQL topic, e.g. ORDERS_CREATE.")
    name = fields.Char(compute='_compute_name')
    subscription_gid = fields.Char(string='Shopify Subscription', readonly=True)
    address = fields.Char(readonly=True)
    state = fields.Selection([('active', 'Active'), ('paused', 'Paused')], default='active', required=True)
    last_received = fields.Datetime(readonly=True)

    _sql_constraints = [
        ('topic_uniq', 'unique(store_id, topic)',
         'This topic is already set up for the store.'),
    ]

    def _compute_name(self):
        for hook in self:
            hook.name = (hook.topic or '').lower().replace('_', '/', 1)

    def _subscribe(self):
        for hook in self:
            client = hook.store_id._client()
            address = hook.store_id._webhook_address()
            result = client.mutate(SUBSCRIPTION_CREATE, {
                'topic': hook.topic, 'sub': {'uri': address, 'format': 'JSON'}}, 'webhookSubscriptionCreate')
            hook.write({'subscription_gid': result['webhookSubscription']['id'], 'address': address,
                        'state': 'active'})

    def _unsubscribe(self):
        for hook in self.filtered('subscription_gid'):
            try:
                hook.store_id._client().mutate(SUBSCRIPTION_DELETE, {'id': hook.subscription_gid},
                                               'webhookSubscriptionDelete')
            except ShopifyError as exc:
                if 'not exist' not in str(exc).lower() and 'not found' not in str(exc).lower():
                    raise
            hook.subscription_gid = False

    def action_pause(self):
        self._unsubscribe()
        self.write({'state': 'paused'})
        return self.store_id._notify(_('Webhook paused'), _('%s webhook(s) paused on Shopify.', len(self)))

    def action_activate(self):
        self._subscribe()
        return self.store_id._notify(_('Webhook active'), _('%s webhook(s) active again.', len(self)))

    def unlink(self):
        for hook in self.filtered('subscription_gid'):
            try:
                hook._unsubscribe()
            except ShopifyError:
                pass
        return super().unlink()
