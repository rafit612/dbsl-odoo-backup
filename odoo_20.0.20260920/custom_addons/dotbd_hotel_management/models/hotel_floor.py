# -*- coding: utf-8 -*-
from odoo import api, fields, models


class HotelFloor(models.Model):
    _name = 'hotel.floor'
    _description = 'Hotel Floor'
    _inherit = ['pos.load.mixin']
    _order = 'property_id, sequence, number'

    name = fields.Char(required=True)
    number = fields.Integer(
        string='Floor Number', required=True, default=1,
        help="Ground floor is 0. Basements are negative.",
    )
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    property_id = fields.Many2one(
        'hotel.property', required=True, index=True, ondelete='cascade',
    )
    company_id = fields.Many2one(
        related='property_id.company_id', store=True, index=True,
    )
    room_ids = fields.One2many('hotel.room', 'floor_id', string='Rooms')
    room_count = fields.Integer(compute='_compute_room_count')
    note = fields.Char(string='Notes')

    # --- floor plan ------------------------------------------------------
    plan_image = fields.Image(
        string='Floor Plan',
        help="Optional drawing of the floor. Rooms are positioned on top of "
             "it, so the front desk sees the building rather than a list.",
    )
    plan_width = fields.Integer(
        default=1000,
        help="Width of the plan's coordinate space. Room positions are stored "
             "against it, so the map scales to any screen without moving the "
             "rooms.",
    )
    plan_height = fields.Integer(default=600)

    _number_unique = models.Constraint(
        'unique (property_id, number)',
        'That floor number is already defined for this property.',
    )

    @api.depends('room_ids')
    def _compute_room_count(self):
        counts = dict(self.env['hotel.room']._read_group(
            [('floor_id', 'in', self.ids)],
            groupby=['floor_id'],
            aggregates=['__count'],
        ))
        for floor in self:
            floor.room_count = counts.get(floor, 0)

    @api.depends('name', 'number')
    def _compute_display_name(self):
        for floor in self:
            floor.display_name = f"{floor.name} ({floor.number})"

    # ------------------------------------------------------------------
    # POS
    # ------------------------------------------------------------------
    @api.model
    def _load_pos_data_domain(self, data):
        config = data['pos.config']
        if not config.hotel_property_id:
            return [('id', '=', False)]
        return [('property_id', '=', config.hotel_property_id.id),
                ('active', '=', True)]

    @api.model
    def _load_pos_data_fields(self, config):
        return [
            'name', 'number', 'sequence', 'property_id',
            'plan_width', 'plan_height',
        ]
