# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain

# Statuses in which a room is physically or contractually unavailable to sell.
UNSELLABLE_STATUSES = ('occupied', 'blocked', 'out_of_order')

# Statuses a room may hold while still being sellable for a future date.
SELLABLE_STATUSES = ('available', 'ready', 'dirty', 'cleaning', 'reserved')


class HotelRoom(models.Model):
    """A physical room.

    Carries the number, the location and the live housekeeping state. Price and
    capacity belong to the room type; this record only says which room it is
    and whether it can be handed to a guest right now.
    """

    _name = 'hotel.room'
    _description = 'Hotel Room'
    _inherit = ['mail.thread', 'pos.load.mixin']
    _order = 'property_id, floor_id, sequence, name'

    name = fields.Char(
        string='Room Number', required=True, tracking=True, index=True,
    )
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    property_id = fields.Many2one(
        'hotel.property', required=True, index=True, ondelete='cascade',
    )
    company_id = fields.Many2one(
        related='property_id.company_id', store=True, index=True,
    )
    floor_id = fields.Many2one(
        'hotel.floor', string='Floor', index=True,
        domain="[('property_id', '=', property_id)]",
    )
    floor_number = fields.Integer(related='floor_id.number', store=True)
    room_type_id = fields.Many2one(
        'hotel.room.type', required=True, index=True, tracking=True,
        domain="[('property_id', '=', property_id)]",
    )
    currency_id = fields.Many2one(related='property_id.currency_id', readonly=True)

    # --- physical facts ---------------------------------------------------
    has_balcony = fields.Boolean(tracking=True)
    has_washroom = fields.Boolean(
        string='Private Washroom', default=True, tracking=True,
    )
    view_type = fields.Selection(
        [
            ('sea', 'Sea view'),
            ('hill', 'Hill view'),
            ('garden', 'Garden view'),
            ('pool', 'Pool view'),
            ('city', 'City view'),
            ('none', 'No specific view'),
        ],
        default='none',
    )
    is_smoking = fields.Boolean(string='Smoking Allowed')
    area_sqft = fields.Float(string='Area (sq ft)')
    amenity_ids = fields.Many2many(
        'hotel.amenity', string='Extra Amenities',
        help="Amenities this specific room has beyond its type. The room type's "
             "amenities always apply.",
    )
    all_amenity_ids = fields.Many2many(
        'hotel.amenity', string='All Amenities',
        compute='_compute_all_amenity_ids',
    )

    # --- live state -------------------------------------------------------
    status = fields.Selection(
        [
            ('available', 'Available'),
            ('reserved', 'Reserved'),
            ('occupied', 'Occupied'),
            ('dirty', 'Awaiting cleaning'),
            ('cleaning', 'Being cleaned'),
            ('ready', 'Ready'),
            ('blocked', 'Blocked'),
            ('out_of_order', 'Out of order'),
        ],
        default='available', required=True, tracking=True, index=True,
        help="Where the room stands right now. Reserved and occupied rooms are "
             "hidden from the booking site; the front desk can still act on "
             "them.",
    )
    current_booking_id = fields.Many2one(
        'hotel.booking', string='Current Booking', readonly=True, copy=False,
        help="Booking whose guest is in the room now.",
    )
    current_guest_name = fields.Char(
        related='current_booking_id.guest_name', string='Current Guest',
    )
    expected_departure = fields.Datetime(
        related='current_booking_id.departure', string='Departs',
    )
    housekeeping_task_ids = fields.One2many(
        'hotel.housekeeping.task', 'room_id', string='Housekeeping',
    )
    block_ids = fields.One2many('hotel.room.block', 'room_id', string='Blocks')

    # --- position on the floor plan ---------------------------------------
    # Stored against the floor's own coordinate space rather than in pixels,
    # so the map scales to a phone or a wall display without rooms drifting.
    map_x = fields.Integer(string='Map X', default=0)
    map_y = fields.Integer(string='Map Y', default=0)
    map_width = fields.Integer(string='Map Width', default=110)
    map_height = fields.Integer(string='Map Height', default=80)
    map_positioned = fields.Boolean(
        compute='_compute_map_positioned', store=True,
        help="False until somebody places the room on the plan. Unplaced "
             "rooms are parked in a tray instead of stacking up at the origin.",
    )

    # --- convenience ------------------------------------------------------
    rack_rate = fields.Monetary(related='room_type_id.rack_rate', readonly=True)
    max_occupancy = fields.Integer(
        related='room_type_id.max_occupancy', readonly=True,
    )
    kit_id = fields.Many2one(related='room_type_id.kit_id', readonly=True)

    _name_unique = models.Constraint(
        'unique (property_id, name)',
        'That room number already exists in this property.',
    )

    @api.depends('map_x', 'map_y')
    def _compute_map_positioned(self):
        for room in self:
            room.map_positioned = bool(room.map_x or room.map_y)

    @api.depends('room_type_id.amenity_ids', 'amenity_ids')
    def _compute_all_amenity_ids(self):
        for room in self:
            room.all_amenity_ids = room.room_type_id.amenity_ids | room.amenity_ids

    @api.depends('name', 'room_type_id')
    def _compute_display_name(self):
        for room in self:
            if room.room_type_id:
                room.display_name = f"{room.name} - {room.room_type_id.name}"
            else:
                room.display_name = room.name or ''

    @api.constrains('floor_id', 'property_id')
    def _check_floor_property(self):
        for room in self:
            if room.floor_id and room.floor_id.property_id != room.property_id:
                raise ValidationError(self.env._(
                    "Room %(room)s is on a floor that belongs to another "
                    "property.", room=room.name,
                ))

    @api.constrains('room_type_id', 'property_id')
    def _check_type_property(self):
        for room in self:
            if room.room_type_id.property_id != room.property_id:
                raise ValidationError(self.env._(
                    "Room %(room)s has a room type from another property.",
                    room=room.name,
                ))

    # ------------------------------------------------------------------
    # Availability
    # ------------------------------------------------------------------
    @api.model
    def _get_occupied_room_ids(self, date_from, date_to, property_id=None):
        """Room ids held by a live booking overlapping ``[date_from, date_to)``.

        Overlap is half-open on purpose: a guest departing on the 5th and
        another arriving on the 5th share no night, so the room is sellable.

        "Live" includes a booking still waiting on its deposit, as long as
        its temporary hold has not run out yet -- see
        hotel.booking.line._live_hold_domain. Without that, two guests could
        both reach "Awaiting deposit" for the same room, since neither was
        actually blocking the other.
        """
        BookingLine = self.env['hotel.booking.line']
        domain = BookingLine._live_hold_domain() \
            & Domain('date_from', '<', date_to) \
            & Domain('date_to', '>', date_from) \
            & Domain('room_id', '!=', False)
        if property_id:
            domain &= Domain('property_id', '=', property_id)
        lines = BookingLine.sudo().search_fetch(domain, ['room_id'])
        return set(lines.mapped('room_id').ids)

    @api.model
    def _get_blocked_room_ids(self, date_from, date_to, property_id=None):
        """Room ids blocked over the window, minus any unblock exception."""
        domain = Domain('date_from', '<', date_to) \
            & Domain('date_to', '>', date_from) \
            & Domain('state', '=', 'active')
        if property_id:
            domain &= Domain('property_id', '=', property_id)
        blocks = self.env['hotel.room.block'].sudo().search(domain)
        blocked = set()
        for block in blocks:
            if block.covers_period(date_from, date_to):
                blocked.add(block.room_id.id)
        return blocked

    @api.model
    def _get_available(self, property_id, date_from, date_to,
                       room_type_id=None, adults=0, children=0,
                       extra_domain=None):
        """Rooms that can be sold for the whole window.

        :param date_from: arrival date (``date``)
        :param date_to: departure date (``date``), exclusive
        :return: ``hotel.room`` recordset

        A room qualifies when it is active, not permanently unsellable, has no
        overlapping confirmed booking, is not blocked, and its type can hold the
        requested party.
        """
        if not date_from or not date_to or date_to <= date_from:
            return self.browse()

        # Only 'out_of_order' is excluded by status. An unresolved physical
        # fault is open-ended by nature and housekeeping sets it without any
        # block record, so status is the only signal. 'blocked' is deliberately
        # *not* filtered here: a block always has a hotel.room.block record,
        # which knows its dates and its release windows, and is applied below.
        domain = Domain('property_id', '=', property_id) \
            & Domain('active', '=', True) \
            & Domain('status', '!=', 'out_of_order')
        if room_type_id:
            domain &= Domain('room_type_id', '=', room_type_id)
        if adults:
            domain &= Domain('room_type_id.max_adults', '>=', adults)
        if children:
            domain &= Domain('room_type_id.max_children', '>=', children)
        if adults or children:
            domain &= Domain(
                'room_type_id.max_occupancy', '>=', (adults or 0) + (children or 0),
            )
        if extra_domain:
            domain &= Domain(extra_domain)

        candidates = self.search(domain)
        if not candidates:
            return candidates

        unavailable = self._get_occupied_room_ids(date_from, date_to, property_id)
        unavailable |= self._get_blocked_room_ids(date_from, date_to, property_id)
        return candidates.filtered(lambda r: r.id not in unavailable)

    @api.model
    def _get_available_type_counts(self, property_id, date_from, date_to,
                                   adults=0, children=0):
        """``{room_type_id: free_room_count}`` for the window.

        One call answers the whole availability page, so the website does not
        query per room type.
        """
        rooms = self._get_available(
            property_id, date_from, date_to, adults=adults, children=children,
        )
        counts = {}
        for room in rooms:
            counts[room.room_type_id.id] = counts.get(room.room_type_id.id, 0) + 1
        return counts

    def is_available(self, date_from, date_to):
        """Whether every room in ``self`` is free over the window."""
        if not self:
            return False
        unavailable = self._get_occupied_room_ids(date_from, date_to)
        unavailable |= self._get_blocked_room_ids(date_from, date_to)
        return not (set(self.ids) & unavailable)

    # ------------------------------------------------------------------
    # Status transitions
    # ------------------------------------------------------------------
    def action_set_ready(self):
        """Front desk override: declare the room clean without a full checklist.

        Kept deliberately available because in practice a supervisor eyeballs a
        room and releases it. The chatter records who did it.
        """
        for room in self:
            if room.status == 'occupied':
                raise UserError(self.env._(
                    "Room %(room)s is occupied. Check the guest out before "
                    "marking it ready.", room=room.name,
                ))
        self.write({'status': 'ready'})
        for room in self:
            room.message_post(body=self.env._(
                "Marked ready manually by %(user)s.", user=self.env.user.name,
            ))
        return True

    def action_set_dirty(self):
        self.filtered(lambda r: r.status not in ('out_of_order', 'blocked')) \
            .write({'status': 'dirty'})
        return True

    def action_set_out_of_order(self):
        for room in self:
            if room.status == 'occupied':
                raise UserError(self.env._(
                    "Room %(room)s is occupied and cannot be taken out of "
                    "order.", room=room.name,
                ))
        self.write({'status': 'out_of_order'})
        return True

    def action_set_available(self):
        self.write({'status': 'available'})
        return True

    def action_open_housekeeping(self):
        """Raise a checkout-clean task with the kit checklist prefilled."""
        self.ensure_one()
        task = self.env['hotel.housekeeping.task'].create({
            'room_id': self.id,
            'task_type': 'checkout_clean',
        })
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Housekeeping"),
            'res_model': 'hotel.housekeeping.task',
            'res_id': task.id,
            'view_mode': 'form',
        }

    # ------------------------------------------------------------------
    # Floor map
    # ------------------------------------------------------------------
    @api.model
    def save_map_positions(self, positions):
        """Persist room positions dragged on the floor map.

        :param positions: ``[{'id': int, 'map_x': int, 'map_y': int,
            'map_width': int, 'map_height': int}, ...]``

        Written one room at a time rather than as a single ``write`` because
        each carries different coordinates, but grouped into one transaction so
        a half-saved layout cannot happen.
        """
        allowed = {'map_x', 'map_y', 'map_width', 'map_height'}
        for entry in positions or []:
            room = self.browse(int(entry['id'])).exists()
            if not room:
                continue
            vals = {
                key: int(value) for key, value in entry.items()
                if key in allowed and value is not None
            }
            if vals:
                room.write(vals)
        return True

    @api.model
    def get_floor_map(self, property_id, floor_id=None):
        """Everything the map needs, in one call.

        Includes the unplaced rooms so they can be shown in a tray and dragged
        on, rather than being invisible because they sit at the origin.
        """
        domain = [('property_id', '=', int(property_id)), ('active', '=', True)]
        if floor_id:
            domain.append(('floor_id', '=', int(floor_id)))
        rooms = self.search(domain)

        floors = self.env['hotel.floor'].search([
            ('property_id', '=', int(property_id)),
        ])
        return {
            'floors': [
                {
                    'id': floor.id,
                    'name': floor.name,
                    'number': floor.number,
                    'plan_width': floor.plan_width or 1000,
                    'plan_height': floor.plan_height or 600,
                    'has_plan': bool(floor.plan_image),
                }
                for floor in floors
            ],
            'rooms': [
                {
                    'id': room.id,
                    'name': room.name,
                    'floor_id': room.floor_id.id or False,
                    'room_type': room.room_type_id.name,
                    'status': room.status,
                    'guest_name': room.current_guest_name or '',
                    'booking_id': room.current_booking_id.id or False,
                    'departure': (
                        room.expected_departure.isoformat()
                        if room.expected_departure else ''
                    ),
                    'map_x': room.map_x,
                    'map_y': room.map_y,
                    'map_width': room.map_width or 110,
                    'map_height': room.map_height or 80,
                    'positioned': room.map_positioned,
                    'has_balcony': room.has_balcony,
                    'view_type': room.view_type,
                }
                for room in rooms
            ],
        }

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
            'name', 'floor_id', 'floor_number', 'room_type_id', 'status',
            'current_booking_id', 'current_guest_name', 'property_id',
            'map_x', 'map_y', 'map_width', 'map_height', 'map_positioned',
        ]
