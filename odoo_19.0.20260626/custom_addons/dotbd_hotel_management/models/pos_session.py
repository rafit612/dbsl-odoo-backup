# -*- coding: utf-8 -*-
from odoo import api, models


class PosSession(models.Model):
    _inherit = 'pos.session'

    @api.model
    def _load_pos_data_models(self, config):
        """Ship the hotel records the room screen needs to the client.

        Only when the shop is actually linked to a property. An unrelated
        restaurant on the same database should not be paying to download rooms
        and entitlements it will never show.
        """
        models_list = super()._load_pos_data_models(config)
        if not config.hotel_property_id:
            return models_list
        # A new list, never `+=`: mutating what the superclass returned would
        # leak our models into every other caller's copy.
        return models_list + [
            'hotel.property',
            'hotel.floor',
            'hotel.room.type',
            'hotel.room',
            'hotel.booking',
            'hotel.booking.guest',
            'hotel.entitlement',
        ]
