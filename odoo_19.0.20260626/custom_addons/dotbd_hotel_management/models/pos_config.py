# -*- coding: utf-8 -*-
from odoo import api, fields, models


class PosConfig(models.Model):
    _inherit = 'pos.config'

    hotel_property_id = fields.Many2one(
        'hotel.property', string='Hotel Property',
        help="Link this shop to a property to enable the room screen and "
             "room charging.",
    )
    # The flags below default on so that a shop which *is* linked to a
    # property behaves usefully out of the box. They are deliberately
    # meaningless without `hotel_property_id`, and there is no constraint
    # tying them together: a validation here would make it impossible to
    # create an ordinary, unrelated point of sale in any database where this
    # module happens to be installed.
    hotel_allow_room_charge = fields.Boolean(
        string='Allow Charging to Room', default=True,
        help="A resort with several outlets rarely wants them all posting to "
             "the room bill. Leave this off for a bar or a shop that must be "
             "settled on the spot. Has no effect until a hotel property is set.",
    )
    hotel_show_room_screen = fields.Boolean(
        string='Show Room Screen', default=True,
        help="Adds a room button to the point of sale navigation, listing "
             "rooms by floor with occupancy. Has no effect until a hotel "
             "property is set.",
    )
    hotel_require_room_on_order = fields.Boolean(
        string='Require a Room or Guest',
        help="Force every order to be attached to a room or a guest. Suitable "
             "for in-room dining, not for a walk-in restaurant. Has no effect "
             "until a hotel property is set.",
    )
    hotel_apply_entitlements = fields.Boolean(
        string='Apply Guest Entitlements', default=True,
        help="Automatically discount items a guest's package already covers, "
             "such as a complimentary breakfast.",
    )
    hotel_print_room_on_receipt = fields.Boolean(
        string='Print Room Number', default=True,
        help="Shows the room number on the customer receipt and the kitchen "
             "ticket.",
    )
    hotel_charge_department = fields.Selection(
        [
            ('restaurant', 'Restaurant & bar'),
            ('laundry', 'Laundry'),
            ('spa', 'Spa & Wellness'),
            ('activity', 'Activities & Tickets'),
            ('misc', 'Other'),
        ],
        string='Bill Charge Type', default='restaurant', required=True,
        help="Which department a charge from this shop appears under on the "
             "guest's bill and the check-out settlement report — a laundry "
             "till posting under 'Restaurant & bar' would misfile every "
             "charge it ever sends to a room.",
    )
    hotel_features_active = fields.Boolean(
        compute='_compute_hotel_features_active',
        help="True when this shop is linked to a property, which is what "
             "actually switches the hotel behaviour on.",
    )

    @api.depends('hotel_property_id')
    def _compute_hotel_features_active(self):
        for config in self:
            config.hotel_features_active = bool(config.hotel_property_id)

    def _get_hotel_charge_product_map(self):
        """Products this shop may post to a room, keyed by id.

        Currently every product is allowed; the method exists so a future
        restriction has one place to live.
        """
        self.ensure_one()
        return {}
