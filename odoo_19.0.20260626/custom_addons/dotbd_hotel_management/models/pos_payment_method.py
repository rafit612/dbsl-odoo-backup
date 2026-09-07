# -*- coding: utf-8 -*-
from odoo import fields, models


class PosPaymentMethod(models.Model):
    _inherit = 'pos.payment.method'

    is_hotel_room_charge = fields.Boolean(
        string='Charges to a Hotel Room',
        help="Marks this as the pay-later method that bills a guest's room "
             "instead of collecting cash or card. The till hides it on any "
             "order that is not attached to a room, so it can never be used "
             "by mistake on a walk-in table or takeaway sale.",
    )

    def _load_pos_data_fields(self, config):
        fields_list = super()._load_pos_data_fields(config)
        return fields_list + ['is_hotel_room_charge']
