# -*- coding: utf-8 -*-
import hashlib
import secrets

from odoo import api, fields, models
from odoo.exceptions import UserError


def _hash_key(raw_key):
    return hashlib.sha256(raw_key.encode()).hexdigest()


class HotelChannelPartner(models.Model):
    """A third-party site or system allowed to call the booking API.

    Deliberately not ``res.partner``: an OTA or a booking aggregator is a
    system credential, not a billing contact, and giving it its own model
    keeps the API key away from anywhere res.partner is exposed (contacts
    list, invoicing, the portal). ``property_ids`` scopes exactly which
    properties a given partner may see or book -- a channel manager selling
    for one property must not be able to enumerate another's rates just
    because it holds a valid key.
    """

    _name = 'hotel.channel.partner'
    _description = 'Booking API Partner'
    _order = 'name'

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    property_ids = fields.Many2many(
        'hotel.property', required=True,
        help="Properties this partner may search and book through the API.",
    )
    contact_name = fields.Char()
    contact_email = fields.Char()
    contact_phone = fields.Char()
    notes = fields.Text()

    api_key_hash = fields.Char(readonly=True, copy=False)
    api_key_preview = fields.Char(
        readonly=True, copy=False,
        help="Last 4 characters only -- enough to tell keys apart in a list, "
             "not enough to reconstruct one.",
    )
    key_created_at = fields.Datetime(readonly=True, copy=False)

    booking_ids = fields.One2many(
        'hotel.booking', 'channel_partner_id', string='Bookings',
    )
    booking_count = fields.Integer(compute='_compute_booking_count')

    def _compute_booking_count(self):
        counts = self.env['hotel.booking']._read_group(
            [('channel_partner_id', 'in', self.ids)],
            ['channel_partner_id'], ['__count'],
        )
        by_partner = {partner.id: count for partner, count in counts}
        for rec in self:
            rec.booking_count = by_partner.get(rec.id, 0)

    def action_view_bookings(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Bookings via %(name)s", name=self.name),
            'res_model': 'hotel.booking',
            'view_mode': 'list,form',
            'domain': [('channel_partner_id', '=', self.id)],
            'context': {'default_channel_partner_id': self.id},
        }

    def action_generate_api_key(self):
        """Issue a new key, replacing any previous one for this partner.

        The raw key is shown exactly once, in the wizard this returns --
        only the hash is kept afterwards, the same trade-off Odoo's own
        ``res.users.apikeys`` makes: a leaked database dump gives an
        attacker nothing usable.
        """
        self.ensure_one()
        raw_key = secrets.token_urlsafe(32)
        self.write({
            'api_key_hash': _hash_key(raw_key),
            'api_key_preview': raw_key[-4:],
            'key_created_at': fields.Datetime.now(),
        })
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("New API Key"),
            'res_model': 'hotel.channel.partner.key.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_partner_id': self.id,
                'default_raw_key': raw_key,
            },
        }

    def action_revoke_api_key(self):
        self.write({
            'api_key_hash': False,
            'api_key_preview': False,
            'key_created_at': False,
        })

    @api.model
    def _authenticate(self, raw_key):
        """Return the partner for ``raw_key``, or an empty recordset.

        Never raises: an API controller decides what an unmatched key means
        (401 vs. a generic error), this only answers whether one matches.
        """
        if not raw_key:
            return self.browse()
        partner = self.sudo().search([
            ('api_key_hash', '=', _hash_key(raw_key)),
            ('active', '=', True),
        ], limit=1)
        return partner

    def _check_property(self, property_id):
        self.ensure_one()
        if property_id not in self.property_ids.ids:
            raise UserError(self.env._(
                "This API key is not authorised for that property."
            ))
