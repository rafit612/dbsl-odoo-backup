# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HotelRoomBlock(models.Model):
    """A period during which a room must not be sold.

    Covers maintenance and out-of-order rooms, but the case that forced the
    model is the standing hold: a resort keeps a villa permanently reserved for
    the owner or for VIPs and releases it only for specific occasions. So a
    block can be open-ended and carry exception windows that punch holes in it,
    rather than staff deleting and recreating the block every time.
    """

    _name = 'hotel.room.block'
    _description = 'Room Block'
    _inherit = ['mail.thread']
    _order = 'date_from desc, id desc'

    name = fields.Char(compute='_compute_name', store=True)
    room_id = fields.Many2one(
        'hotel.room', required=True, index=True, ondelete='cascade',
        tracking=True,
    )
    property_id = fields.Many2one(
        related='room_id.property_id', store=True, index=True,
    )
    company_id = fields.Many2one(
        related='room_id.company_id', store=True, index=True,
    )
    date_from = fields.Date(required=True, tracking=True)
    date_to = fields.Date(
        required=True, tracking=True,
        help="Last day of the block, inclusive. For a standing hold, set a date "
             "far in the future rather than leaving it empty, so reports stay "
             "bounded.",
    )
    reason = fields.Selection(
        [
            ('maintenance', 'Maintenance'),
            ('renovation', 'Renovation'),
            ('out_of_order', 'Out of order'),
            ('permanent_reserved', 'Permanently reserved'),
            ('owner_use', 'Owner use'),
            ('vip_hold', 'VIP hold'),
            ('other', 'Other'),
        ],
        default='maintenance', required=True, tracking=True,
    )
    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('active', 'Active'),
            ('released', 'Released'),
        ],
        default='draft', required=True, tracking=True,
        help="Only active blocks hide a room from availability.",
    )
    note = fields.Text()
    ical_channel_id = fields.Many2one(
        'hotel.ical.channel', string='Imported From', readonly=True, index=True,
        ondelete='cascade',
        help="Set when this block came from an external calendar rather than "
             "from a member of staff. Imported blocks are reconciled on every "
             "sync; hand-made ones are never touched.",
    )
    ical_uid = fields.Char(
        readonly=True, index=True,
        help="Identifier of the remote calendar event, so a reservation that "
             "moves updates this block instead of adding a second one.",
    )
    exception_ids = fields.One2many(
        'hotel.room.block.exception', 'block_id', string='Release Windows',
        help="Dates on which the room is sellable despite the block. Use these "
             "for the special occasions when a standing hold is opened up.",
    )
    exception_count = fields.Integer(compute='_compute_exception_count')

    _dates_ordered = models.Constraint(
        'CHECK (date_to >= date_from)',
        'A block must end on or after it starts.',
    )

    @api.depends('room_id', 'reason', 'date_from', 'date_to')
    def _compute_name(self):
        reason_labels = dict(self._fields['reason'].selection)
        for block in self:
            block.name = self.env._(
                "%(room)s: %(reason)s (%(start)s to %(end)s)",
                room=block.room_id.name or '?',
                reason=reason_labels.get(block.reason, ''),
                start=block.date_from, end=block.date_to,
            )

    @api.depends('exception_ids')
    def _compute_exception_count(self):
        for block in self:
            block.exception_count = len(block.exception_ids)

    @api.constrains('room_id', 'date_from', 'date_to', 'state')
    def _check_no_active_booking(self):
        """Refuse to block a room that is already sold for those dates."""
        for block in self:
            if block.state != 'active':
                continue
            clashing = self.env['hotel.booking.line'].search([
                ('room_id', '=', block.room_id.id),
                ('booking_state', 'in', ('confirmed', 'checked_in')),
                ('date_from', '<=', block.date_to),
                ('date_to', '>', block.date_from),
            ], limit=1)
            if clashing:
                raise ValidationError(self.env._(
                    "Room %(room)s is already booked on %(ref)s during that "
                    "period. Move or cancel the booking before blocking the "
                    "room.",
                    room=block.room_id.name,
                    ref=clashing.booking_id.name,
                ))

    def covers_period(self, date_from, date_to):
        """Whether this block actually bars selling ``[date_from, date_to)``.

        A block that overlaps the window still allows the sale if release
        windows cover every night of it.
        """
        self.ensure_one()
        if self.state != 'active':
            return False
        # No overlap at all.
        if self.date_to < date_from or self.date_from >= date_to:
            return False
        if not self.exception_ids:
            return True
        # The block bites unless every requested night sits in a release window.
        nights = (date_to - date_from).days
        for offset in range(nights):
            day = date_from + timedelta(days=offset)
            if not (self.date_from <= day <= self.date_to):
                continue  # this night is outside the block anyway
            released = any(
                exc.date_from <= day <= exc.date_to
                for exc in self.exception_ids
            )
            if not released:
                return True
        return False

    def action_activate(self):
        """Activate the block.

        The room's own status only changes when the block covers today. A
        standing hold that starts next month should not make the room look
        blocked on the board now, and an out-of-order flag set for a future
        renovation would wrongly take the room off sale for every date.
        """
        self.write({'state': 'active'})
        today = fields.Date.context_today(self)
        for block in self:
            if not (block.date_from <= today <= block.date_to):
                continue
            if block.reason in ('out_of_order', 'renovation'):
                block.room_id.status = 'out_of_order'
            else:
                block.room_id.status = 'blocked'
        return True

    def action_release(self):
        self.write({'state': 'released'})
        for block in self:
            if block.room_id.status in ('blocked', 'out_of_order'):
                # Back into circulation, but via housekeeping rather than
                # straight to sellable: nobody has looked at the room yet.
                block.room_id.status = 'dirty'
        return True

    @api.model
    def _cron_sync_room_status(self):
        """Reflect blocks that start or end today onto the room board.

        Activation only touches rooms whose block covers that day, so a block
        beginning tomorrow needs this nudge to show up.
        """
        today = fields.Date.context_today(self)
        starting = self.search([
            ('state', '=', 'active'),
            ('date_from', '<=', today),
            ('date_to', '>=', today),
        ])
        for block in starting:
            if block.room_id.status in ('available', 'ready'):
                block.room_id.status = (
                    'out_of_order'
                    if block.reason in ('out_of_order', 'renovation')
                    else 'blocked'
                )
        ending = self.search([
            ('state', '=', 'active'),
            ('date_to', '<', today),
        ])
        for block in ending:
            if block.room_id.status in ('blocked', 'out_of_order'):
                block.room_id.status = 'dirty'
        ending.write({'state': 'released'})
        return True


class HotelRoomBlockException(models.Model):
    _name = 'hotel.room.block.exception'
    _description = 'Room Block Release Window'
    _order = 'block_id, date_from'

    block_id = fields.Many2one(
        'hotel.room.block', required=True, index=True, ondelete='cascade',
    )
    name = fields.Char(string='Occasion')
    date_from = fields.Date(required=True)
    date_to = fields.Date(required=True)

    _dates_ordered = models.Constraint(
        'CHECK (date_to >= date_from)',
        'A release window must end on or after it starts.',
    )

    @api.constrains('date_from', 'date_to', 'block_id')
    def _check_inside_block(self):
        for exc in self:
            block = exc.block_id
            if exc.date_from < block.date_from or exc.date_to > block.date_to:
                raise ValidationError(self.env._(
                    "A release window must sit inside the block it belongs to "
                    "(%(start)s to %(end)s).",
                    start=block.date_from, end=block.date_to,
                ))
