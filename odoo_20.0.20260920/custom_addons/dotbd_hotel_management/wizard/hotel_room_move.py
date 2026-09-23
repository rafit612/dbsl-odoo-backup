# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError


class HotelRoomMove(models.TransientModel):
    """Move a guest to a different room part-way through a stay.

    This happens for two ordinary reasons: the room they were in is not free
    for the rest of the stay, or something is wrong with it. Either way the
    booking line is split at the move date so each room is priced and billed for
    the nights it actually provided.
    """

    _name = 'hotel.room.move'
    _description = 'Move Guest to Another Room'

    line_id = fields.Many2one(
        'hotel.booking.line', required=True, readonly=True,
    )
    booking_id = fields.Many2one(related='line_id.booking_id', readonly=True)
    property_id = fields.Many2one(related='line_id.property_id', readonly=True)
    current_room_id = fields.Many2one(
        related='line_id.room_id', string='Current Room', readonly=True,
    )
    date_from = fields.Date(related='line_id.date_from', readonly=True)
    date_to = fields.Date(related='line_id.date_to', readonly=True)

    move_date = fields.Date(
        required=True,
        help="The night the guest sleeps in the new room for the first time. "
             "The original room is billed up to the night before.",
    )
    new_room_id = fields.Many2one(
        'hotel.room', string='New Room', required=True,
        domain="[('id', 'in', available_room_ids)]",
    )
    available_room_ids = fields.Many2many(
        'hotel.room', compute='_compute_available_rooms',
    )
    keep_rate = fields.Boolean(
        string='Keep the Original Rate', default=True,
        help="Charge the new room at the rate already agreed. Untick to price "
             "the remaining nights at the new room type's own rate, which is "
             "only fair when the guest asked for the upgrade.",
    )
    reason = fields.Selection(
        [
            ('unavailable', 'The original room was not free'),
            ('maintenance', 'A fault in the room'),
            ('upgrade', 'Guest upgrade'),
            ('guest_request', 'Guest asked to move'),
            ('other', 'Other'),
        ],
        default='unavailable', required=True,
    )
    note = fields.Text()

    @api.depends('move_date', 'date_to', 'property_id')
    def _compute_available_rooms(self):
        for wizard in self:
            if not (wizard.move_date and wizard.date_to and wizard.property_id):
                wizard.available_room_ids = wizard.env['hotel.room']
                continue
            wizard.available_room_ids = self.env['hotel.room']._get_available(
                wizard.property_id.id, wizard.move_date, wizard.date_to,
                adults=wizard.line_id.adults,
                children=wizard.line_id.children,
            )

    def action_move(self):
        self.ensure_one()
        line = self.line_id
        if not (line.date_from < self.move_date < line.date_to):
            raise UserError(self.env._(
                "The move date must fall inside the stay, after %(start)s and "
                "before %(end)s.",
                start=line.date_from, end=line.date_to,
            ))
        if self.new_room_id == line.room_id:
            raise UserError(self.env._(
                "The guest is already in that room."
            ))

        original_to = line.date_to
        original_rate_plan = line.rate_plan_id

        # Shorten the original line, then add the new one for the remainder.
        line.write({'date_to': self.move_date})

        new_line = line.copy({
            'date_from': self.move_date,
            'date_to': original_to,
            'room_id': self.new_room_id.id,
            'room_type_id': self.new_room_id.room_type_id.id,
            'rate_plan_id': (
                original_rate_plan.id if self.keep_rate and original_rate_plan
                else False
            ),
            'note': self.env._(
                "Moved from room %(old)s on %(date)s.",
                old=line.room_id.name, date=self.move_date,
            ),
        })

        if self.keep_rate and not original_rate_plan:
            # No plan to pin, so copy the nightly prices across verbatim.
            per_date = {n.date: n.price_unit for n in line.night_ids}
            fallback = (
                sum(per_date.values()) / len(per_date) if per_date else 0.0
            )
            for night in new_line.night_ids:
                night.price_unit = per_date.get(night.date, fallback)

        reason_labels = dict(self._fields['reason'].selection)
        self.booking_id.message_post(body=self.env._(
            "Guest moved from room %(old)s to room %(new)s on %(date)s. "
            "Reason: %(reason)s. %(note)s",
            old=line.room_id.name, new=self.new_room_id.name,
            date=self.move_date, reason=reason_labels.get(self.reason, ''),
            note=self.note or '',
        ))

        # Reflect the change on both rooms if the guest is already in house.
        if self.booking_id.state == 'checked_in':
            self.booking_id._sync_room_status()

        return {'type': 'ir.actions.act_window_close'}
