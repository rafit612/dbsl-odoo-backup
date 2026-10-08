# -*- coding: utf-8 -*-
"""Delivered ticks: the newest message each member's phone has received.

Seen comes from Odoo's own ``discuss.channel.member.seen_message_id``. Odoo 20
dropped ``fetched_message_id``, the only native "received" marker, so the
module keeps this one row per member instead and uses it on every version.
"""
from odoo import api, fields, models


class KormiChatReceipt(models.Model):
    _name = 'kormi.chat.receipt'
    _description = 'kormiDotHRM Chat Delivery Receipt'

    channel_id = fields.Many2one(
        'discuss.channel', required=True, index=True, ondelete='cascade')
    partner_id = fields.Many2one(
        'res.partner', required=True, index=True, ondelete='cascade')
    delivered_message_id = fields.Integer(default=0)

    def init(self):
        # One row per member. A unique index rather than _sql_constraints,
        # which Odoo 19+ silently ignores.
        self.env.cr.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS kormi_chat_receipt_member_uniq
            ON kormi_chat_receipt (channel_id, partner_id)
        """)

    @api.model
    def _mark(self, channel, partner, message_id):
        """Raise [partner]'s delivered mark in [channel] to [message_id].
        Returns True when it moved (a tick worth broadcasting)."""
        message_id = int(message_id or 0)
        if not message_id:
            return False
        # Upsert in SQL so two phones of the same person acknowledging at
        # once cannot trip the unique index.
        self.env.cr.execute("""
            INSERT INTO kormi_chat_receipt
                (channel_id, partner_id, delivered_message_id,
                 create_uid, write_uid, create_date, write_date)
            VALUES (%s, %s, %s, %s, %s, now() at time zone 'utc',
                    now() at time zone 'utc')
            ON CONFLICT (channel_id, partner_id) DO UPDATE
               SET delivered_message_id = EXCLUDED.delivered_message_id,
                   write_date = EXCLUDED.write_date
             WHERE kormi_chat_receipt.delivered_message_id
                   < EXCLUDED.delivered_message_id
            RETURNING id
        """, (channel.id, partner.id, message_id, self.env.uid, self.env.uid))
        moved = bool(self.env.cr.fetchone())
        if moved:
            self.invalidate_model(['delivered_message_id'])
        return moved

    @api.model
    def _by_partner(self, channel):
        """{partner_id: delivered message id} for [channel]."""
        rows = self.sudo().search([('channel_id', '=', channel.id)])
        return {r.partner_id.id: r.delivered_message_id for r in rows}
