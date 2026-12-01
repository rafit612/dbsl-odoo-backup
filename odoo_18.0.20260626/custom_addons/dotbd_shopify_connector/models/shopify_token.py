# -*- coding: utf-8 -*-
"""Client-credentials access tokens, one row per store and app.

Read and written only through short separate transactions (``_read_latest``,
``_save``), never by the sync itself, so a token refresh can neither be lost
by a rolled-back sync nor collide with a sync that writes the store.
"""
import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class ShopifyToken(models.Model):
    _name = 'dotbd.shopify.token'
    _description = 'Shopify Access Token'
    _log_access = False

    store_id = fields.Many2one('dotbd.shopify.store', required=True, ondelete='cascade', index=True)
    client_id = fields.Char(required=True)
    token = fields.Char(required=True)
    expires_at = fields.Datetime(required=True)
    scope = fields.Text()

    _sql_constraints = [
        ('store_client_uniq', 'unique(store_id, client_id)',
         'One token per store and app.'),
    ]

    @api.model
    def _read_latest(self, store_id, client_id):
        """(token, expires_at, scope) as last committed, or None."""
        try:
            with self.env.registry.cursor() as cr:
                cr.execute('SELECT token, expires_at, scope FROM dotbd_shopify_token '
                           'WHERE store_id=%s AND client_id=%s', (store_id, client_id))
                row = cr.fetchone()
        except Exception:  # noqa: BLE001 - e.g. during module install
            return None
        return row

    @api.model
    def _save(self, store_id, client_id, token, expires_at, scope):
        try:
            with self.env.registry.cursor() as cr:
                cr.execute("SET LOCAL lock_timeout = '2s'")
                cr.execute("""
                    INSERT INTO dotbd_shopify_token (store_id, client_id, token, expires_at, scope)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (store_id, client_id)
                    DO UPDATE SET token = EXCLUDED.token, expires_at = EXCLUDED.expires_at, scope = EXCLUDED.scope
                """, (store_id, client_id, token, expires_at, scope))
        except Exception as exc:  # noqa: BLE001 - a store not committed yet: memory cache only
            _logger.info('Shopify store %s: token kept in memory only (%s)', store_id, str(exc).splitlines()[0])
