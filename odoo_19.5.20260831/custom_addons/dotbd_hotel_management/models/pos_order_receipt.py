# -*- coding: utf-8 -*-
from odoo import models


class PosOrderReceipt(models.AbstractModel):
    """Room details on the receipt and the kitchen ticket.

    Kept in step with the JavaScript generator of the same name, which is what
    the till itself uses; this path serves re-prints from the back office.
    """

    _inherit = 'pos.order.receipt'

    def _get_common_extra_data(self):
        data = super()._get_common_extra_data()
        if self.config_id.hotel_property_id:
            data.update({
                'hotel_room_name': self.hotel_room_id.name or False,
                'hotel_guest_name': self.hotel_booking_id.guest_name or False,
                'hotel_charge_to_room': self.hotel_charge_to_room,
            })
        return data
