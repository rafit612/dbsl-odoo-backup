# -*- coding: utf-8 -*-
from odoo import fields, models


class HotelChannelPartnerKeyWizard(models.TransientModel):
    """Shows a freshly generated API key exactly once.

    Nothing stores ``raw_key`` beyond this transient record's normal
    lifetime -- the partner record itself only ever holds the hash.
    """

    _name = 'hotel.channel.partner.key.wizard'
    _description = 'New Booking API Key'

    partner_id = fields.Many2one('hotel.channel.partner', required=True)
    raw_key = fields.Char(readonly=True)
