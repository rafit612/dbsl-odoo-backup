# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HotelBedType(models.Model):
    _name = 'hotel.bed.type'
    _description = 'Bed Type'
    _order = 'sequence, name'

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    sleeps = fields.Integer(
        string='Sleeps', default=1, required=True,
        help="How many adults this bed accommodates. A double sleeps 2, "
             "a twin sleeps 1.",
    )
    is_extra_bed = fields.Boolean(
        help="Roll-away or draw beds added on request rather than standing in "
             "the room. These drive the extra bed charge.",
    )

    _name_unique = models.Constraint(
        'unique (name)', 'That bed type already exists.',
    )

    @api.constrains('sleeps')
    def _check_sleeps(self):
        if any(bed.sleeps < 1 for bed in self):
            raise ValidationError(self.env._("A bed must sleep at least one person."))


class HotelRoomTypeBed(models.Model):
    """The bed mix of a room type: 2 twin, or 1 double plus 1 draw bed."""

    _name = 'hotel.room.type.bed'
    _description = 'Room Type Bed'
    _order = 'room_type_id, bed_type_id'

    room_type_id = fields.Many2one(
        'hotel.room.type', required=True, index=True, ondelete='cascade',
    )
    bed_type_id = fields.Many2one('hotel.bed.type', required=True)
    quantity = fields.Integer(default=1, required=True)
    sleeps_total = fields.Integer(compute='_compute_sleeps_total', store=True)

    @api.depends('bed_type_id.sleeps', 'quantity')
    def _compute_sleeps_total(self):
        for line in self:
            line.sleeps_total = line.bed_type_id.sleeps * line.quantity

    @api.constrains('quantity')
    def _check_quantity(self):
        if any(line.quantity < 1 for line in self):
            raise ValidationError(self.env._("Bed quantity must be at least one."))
