# -*- coding: utf-8 -*-
from odoo import fields, models


class HotelRoomTypeVideo(models.Model):
    """One video slide for a room type's gallery.

    A separate child model rather than reusing the mixin's single
    ``video_url`` directly, because a room's own gallery slider mixes
    several videos with several photos — a walkthrough and a drone shot of
    the property, say — where the other places ``hotel.video.mixin`` is used
    (the property page, one spa treatment, one activity) only ever need one.
    """

    _name = 'hotel.room.type.video'
    _description = 'Room Type Video'
    _inherit = ['hotel.video.mixin']
    _order = 'room_type_id, sequence, id'

    room_type_id = fields.Many2one(
        'hotel.room.type', required=True, index=True, ondelete='cascade',
    )
    sequence = fields.Integer(default=10)
    name = fields.Char(string='Caption')
