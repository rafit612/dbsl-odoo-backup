# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HotelVehicleBlock(models.Model):
    """A period during which a fleet vehicle must not be dispatched.

    The vehicle equivalent of ``hotel.room.block``, timestamped rather than
    dated: a room is sold by the night, a car is booked by the hour, so
    "under repair from 9 to 1" needs to bite exactly that window and free the
    vehicle again at 1, not block the whole day.
    """

    _name = 'hotel.vehicle.block'
    _description = 'Vehicle Block'
    _inherit = ['mail.thread']
    _order = 'date_from desc, id desc'

    name = fields.Char(compute='_compute_name', store=True)
    vehicle_id = fields.Many2one(
        'fleet.vehicle', required=True, index=True, ondelete='cascade',
        tracking=True,
    )
    property_id = fields.Many2one(
        'hotel.property', index=True, tracking=True,
        default=lambda self: self.env['hotel.property'].search([], limit=1),
        help="Which property's desk is holding the vehicle back. Informational "
             "— a vehicle can serve more than one property, so this does not "
             "restrict who can see the block.",
    )
    company_id = fields.Many2one(
        related='property_id.company_id', store=True, index=True,
    )
    date_from = fields.Datetime(required=True, tracking=True)
    date_to = fields.Datetime(
        required=True, tracking=True,
        help="When the vehicle is free again.",
    )
    reason = fields.Selection(
        [
            ('repair', 'Under repair'),
            ('maintenance', 'Scheduled maintenance'),
            ('reserved', 'Reserved (not through a guest request)'),
            ('personal_use', 'Personal / staff use'),
            ('other', 'Other'),
        ],
        default='repair', required=True, tracking=True,
    )
    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('active', 'Active'),
            ('released', 'Released'),
        ],
        default='draft', required=True, tracking=True,
        help="Only an active block hides the vehicle from availability.",
    )
    note = fields.Text()

    _dates_ordered = models.Constraint(
        'CHECK (date_to > date_from)',
        'A block must free the vehicle after it starts.',
    )

    @api.depends('vehicle_id', 'reason', 'date_from', 'date_to')
    def _compute_name(self):
        reason_labels = dict(self._fields['reason'].selection)
        for block in self:
            block.name = self.env._(
                "%(vehicle)s: %(reason)s (%(start)s to %(end)s)",
                vehicle=block.vehicle_id.display_name or '?',
                reason=reason_labels.get(block.reason, ''),
                start=block.date_from, end=block.date_to,
            )

    @api.constrains('vehicle_id', 'date_from', 'date_to', 'state')
    def _check_no_active_request(self):
        """Refuse to block a vehicle that is already committed for that window."""
        for block in self:
            if block.state != 'active':
                continue
            clashing = self.env['hotel.transport.request'].search([
                ('vehicle_id', '=', block.vehicle_id.id),
                ('state', 'in', ('draft', 'confirmed', 'dispatched')),
                ('scheduled_at', '<', block.date_to),
                ('scheduled_to', '>', block.date_from),
            ], limit=1)
            if clashing:
                raise ValidationError(self.env._(
                    "%(vehicle)s is already committed to %(ref)s during "
                    "that window. Move or cancel the request before "
                    "blocking the vehicle.",
                    vehicle=block.vehicle_id.display_name,
                    ref=clashing.name,
                ))

    def covers_period(self, date_from, date_to):
        """Whether this block actually bars a booking over ``[date_from, date_to)``."""
        self.ensure_one()
        if self.state != 'active':
            return False
        return self.date_from < date_to and self.date_to > date_from

    def action_activate(self):
        self.write({'state': 'active'})
        return True

    def action_release(self):
        self.write({'state': 'released'})
        return True
