# -*- coding: utf-8 -*-
# Copyright 2026 Dot BD Solutions Limited
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0).
"""Per-user cache for AI report tools.

Aggregations like weekly_digest, ar_aging, inventory_valuation are heavy
to compute and rarely change minute-to-minute. We cache them per user
(so ACL never leaks) and per call key (so different params don't collide).
"""
import json
import logging
from datetime import timedelta

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class MessengerAiReportCache(models.Model):
    _name = 'messenger.ai.report.cache'
    _description = 'AI Report Cache (per user, expiring)'
    _order = 'expires_at desc'
    _rec_name = 'key'

    user_id = fields.Many2one(
        'res.users', required=True, ondelete='cascade', index=True,
        default=lambda self: self.env.user)
    key = fields.Char(required=True, index=True,
                      help='Cache key — usually "<tool_name>:<param-hash>".')
    payload = fields.Text(help='JSON-serialised tool result.')
    expires_at = fields.Datetime(required=True, index=True)
    created_at = fields.Datetime(default=lambda s: fields.Datetime.now())

    _sql_constraints = [
        ('uniq_user_key',
         'unique(user_id, key)',
         'Cache key already exists for this user.'),
    ]

    # ── Public API ─────────────────────────────────────────────────────
    @api.model
    def get_cached(self, key):
        """Return parsed payload if a fresh cache hit exists, else None."""
        now = fields.Datetime.now()
        rec = self.sudo().search([
            ('user_id', '=', self.env.uid),
            ('key', '=', key),
            ('expires_at', '>', fields.Datetime.to_string(now)),
        ], limit=1)
        if not rec or not rec.payload:
            return None
        try:
            return json.loads(rec.payload)
        except Exception:
            _logger.warning('Bad cache payload for %s', key)
            rec.sudo().unlink()
            return None

    @api.model
    def store(self, key, value, ttl_seconds):
        """Persist the JSON-encodable value under (user, key) with a TTL."""
        try:
            payload = json.dumps(value, default=str)
        except Exception:
            _logger.warning('Skipping uncacheable result for %s', key)
            return
        now = fields.Datetime.now()
        # Replace-on-conflict: simple delete-then-create (no upsert in ORM)
        self.sudo().search([
            ('user_id', '=', self.env.uid), ('key', '=', key),
        ]).unlink()
        self.sudo().create({
            'user_id': self.env.uid,
            'key': key,
            'payload': payload,
            'expires_at': fields.Datetime.to_string(
                now + timedelta(seconds=int(ttl_seconds))),
        })

    @api.model
    def gc(self):
        """Cron-friendly: delete all expired entries."""
        cutoff = fields.Datetime.to_string(fields.Datetime.now())
        expired = self.sudo().search([('expires_at', '<', cutoff)])
        n = len(expired)
        if n:
            expired.unlink()
            _logger.info('Pruned %s expired AI cache entries', n)
        return n
