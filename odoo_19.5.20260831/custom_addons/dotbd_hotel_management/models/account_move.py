# -*- coding: utf-8 -*-
from odoo import api, fields, models


class AccountMove(models.Model):
    _inherit = 'account.move'

    # Explicit relation tables so these are the true inverses of
    # hotel.booking.invoice_ids and hotel.folio.invoice_ids. Letting Odoo
    # generate the names would silently create two unrelated many-to-many
    # tables and the back-links would always read empty.
    hotel_booking_ids = fields.Many2many(
        'hotel.booking', relation='hotel_booking_account_move_rel',
        column1='move_id', column2='booking_id',
        string='Hotel Bookings', copy=False,
    )
    hotel_folio_ids = fields.Many2many(
        'hotel.folio', relation='hotel_folio_account_move_rel',
        column1='move_id', column2='folio_id',
        string='Hotel Folios', copy=False,
    )
    hotel_room_names = fields.Char(
        compute='_compute_hotel_info', store=True, string='Rooms',
        help="Denormalised so an accountant can find an invoice by room "
             "number, which is how hotel queries actually arrive.",
    )
    hotel_guest_name = fields.Char(compute='_compute_hotel_info', store=True)
    is_hotel_invoice = fields.Boolean(compute='_compute_hotel_info', store=True)

    @api.depends('hotel_booking_ids.room_names',
                 'hotel_booking_ids.guest_name')
    def _compute_hotel_info(self):
        for move in self:
            bookings = move.hotel_booking_ids
            move.is_hotel_invoice = bool(bookings)
            move.hotel_room_names = ", ".join(
                filter(None, bookings.mapped('room_names'))
            )
            move.hotel_guest_name = ", ".join(
                filter(None, bookings.mapped('guest_name'))
            )

    def action_view_hotel_booking(self):
        self.ensure_one()
        bookings = self.hotel_booking_ids
        if len(bookings) == 1:
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'hotel.booking',
                'res_id': bookings.id,
                'view_mode': 'form',
            }
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Bookings"),
            'res_model': 'hotel.booking',
            'view_mode': 'list,form',
            'domain': [('id', 'in', bookings.ids)],
        }
