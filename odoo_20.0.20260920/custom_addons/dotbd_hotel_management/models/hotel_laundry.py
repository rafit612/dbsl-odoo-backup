# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class HotelLaundryService(models.Model):
    """A priced laundry service.

    Rates are genuinely mixed in practice: a shirt is priced per piece, a bag of
    mixed wash per kilo, and an express same-day service as a flat lot. All
    three live here rather than being approximated as one.
    """

    _name = 'hotel.laundry.service'
    _description = 'Laundry Service'
    _order = 'property_id, sequence, name'

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    property_id = fields.Many2one(
        'hotel.property', index=True, ondelete='cascade',
        help="Leave empty to share the service across properties.",
    )
    company_id = fields.Many2one(
        related='property_id.company_id', store=True, index=True,
    )
    currency_id = fields.Many2one(
        related='property_id.currency_id', readonly=True,
    )
    service_kind = fields.Selection(
        [
            ('wash', 'Wash'),
            ('iron', 'Press only'),
            ('wash_iron', 'Wash and press'),
            ('dry_clean', 'Dry clean'),
            ('express', 'Express'),
        ],
        default='wash_iron', required=True,
    )
    rate_mode = fields.Selection(
        [
            ('per_piece', 'Per piece'),
            ('per_kg', 'Per kilogram'),
            ('per_lot', 'Flat rate for the lot'),
        ],
        default='per_piece', required=True,
    )
    price = fields.Monetary(required=True)
    product_id = fields.Many2one(
        'product.product', required=True, domain="[('type', '=', 'service')]",
    )
    turnaround_hours = fields.Float(
        default=24.0,
        help="Promised turnaround, used to set the expected delivery time.",
    )

    _name_unique = models.Constraint(
        'unique (property_id, name)',
        'That laundry service already exists for this property.',
    )

    @api.constrains('price')
    def _check_price(self):
        if any(s.price < 0 for s in self):
            raise ValidationError(self.env._("A laundry price cannot be negative."))


class HotelLaundryOrder(models.Model):
    _name = 'hotel.laundry.order'
    _description = 'Laundry Order'
    _inherit = ['mail.thread', 'hotel.charge.mixin']
    _order = 'collected_at desc, id desc'

    name = fields.Char(
        required=True, copy=False, readonly=True, index=True, default='New',
    )
    property_id = fields.Many2one(
        'hotel.property', required=True, index=True,
        default=lambda self: self.env['hotel.property'].search([], limit=1),
    )
    company_id = fields.Many2one(
        related='property_id.company_id', store=True, index=True,
    )
    currency_id = fields.Many2one(
        related='property_id.currency_id', readonly=True,
    )
    booking_id = fields.Many2one(
        'hotel.booking', index=True, tracking=True,
        domain="[('state', 'in', ('confirmed', 'checked_in'))]",
    )
    room_id = fields.Many2one(
        'hotel.room', index=True, tracking=True,
        help="Filled from the booking. Housekeeping usually knows the room "
             "number and nothing else, so the room can also be picked first.",
    )
    guest_id = fields.Many2one('hotel.booking.guest', string='Guest')
    guest_name = fields.Char(compute='_compute_guest_name', store=True)

    line_ids = fields.One2many(
        'hotel.laundry.line', 'order_id', string='Items',
    )
    collected_at = fields.Datetime(
        default=lambda self: fields.Datetime.now(), tracking=True,
    )
    promised_at = fields.Datetime(compute='_compute_promised_at', store=True)
    delivered_at = fields.Datetime(readonly=True, copy=False)
    collected_by = fields.Many2one(
        'res.users', string='Collected By',
        default=lambda self: self.env.user,
    )
    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('collected', 'Collected'),
            ('processing', 'Processing'),
            ('ready', 'Ready'),
            ('delivered', 'Delivered'),
            ('cancelled', 'Cancelled'),
        ],
        default='draft', required=True, tracking=True, index=True,
    )
    note = fields.Text()
    piece_count = fields.Integer(compute='_compute_totals', store=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'hotel.laundry.order'
                ) or 'New'
        return super().create(vals_list)

    @api.depends('guest_id.name', 'booking_id.guest_name')
    def _compute_guest_name(self):
        for order in self:
            order.guest_name = order.guest_id.name or order.booking_id.guest_name

    @api.depends('collected_at', 'line_ids.service_id.turnaround_hours')
    def _compute_promised_at(self):
        for order in self:
            if not order.collected_at or not order.line_ids:
                order.promised_at = False
                continue
            slowest = max(
                order.line_ids.mapped('service_id.turnaround_hours') or [24.0]
            )
            order.promised_at = order.collected_at + timedelta(hours=slowest)

    @api.depends('line_ids.price_total', 'line_ids.quantity')
    def _compute_totals(self):
        for order in self:
            order.piece_count = int(sum(
                line.quantity for line in order.line_ids
                if line.service_id.rate_mode == 'per_piece'
            ))

    @api.depends('line_ids.price_total')
    def _compute_amount_total(self):
        for order in self:
            order.amount_total = sum(order.line_ids.mapped('price_total'))

    @api.onchange('booking_id')
    def _onchange_booking_id(self):
        for order in self:
            rooms = order.booking_id.room_ids
            if len(rooms) == 1:
                order.room_id = rooms
            if order.booking_id:
                order.property_id = order.booking_id.property_id

    @api.onchange('room_id')
    def _onchange_room_id(self):
        """Find the guest from the room, the way housekeeping actually works."""
        for order in self:
            if order.room_id and not order.booking_id:
                order.booking_id = order.room_id.current_booking_id

    @api.constrains('room_id', 'booking_id')
    def _check_room(self):
        for order in self:
            if order.room_id and order.booking_id \
                    and order.room_id not in order.booking_id.room_ids:
                raise ValidationError(self.env._(
                    "Room %(room)s is not part of booking %(ref)s.",
                    room=order.room_id.name, ref=order.booking_id.name,
                ))

    # --- workflow ---------------------------------------------------------
    def action_collect(self):
        for order in self:
            if not order.line_ids:
                raise UserError(self.env._(
                    "Record what was collected before confirming %(name)s.",
                    name=order.name,
                ))
        self.write({'state': 'collected'})
        return True

    def action_start_processing(self):
        self.write({'state': 'processing'})
        return True

    def action_ready(self):
        self.write({'state': 'ready'})
        return True

    def action_deliver(self):
        """Hand the laundry back and settle it the chosen way."""
        for order in self:
            if order.state not in ('ready', 'processing', 'collected'):
                raise UserError(self.env._(
                    "%(name)s is %(state)s and cannot be delivered.",
                    name=order.name, state=order.state,
                ))
        self.write({
            'state': 'delivered',
            'delivered_at': fields.Datetime.now(),
        })
        for order in self:
            if not order.is_charged:
                order.action_settle()
        return True

    def action_cancel(self):
        for order in self:
            if order.is_charged:
                raise UserError(self.env._(
                    "%(name)s has been billed. Raise a credit note rather than "
                    "cancelling it.", name=order.name,
                ))
        self.write({'state': 'cancelled'})
        return True

    # --- charge mixin -----------------------------------------------------
    def _charge_type(self):
        return 'laundry'

    def _charge_reference(self):
        self.ensure_one()
        return self.name

    def _charge_lines(self):
        self.ensure_one()
        return [
            {
                'product_id': line.service_id.product_id.id,
                'name': self.env._(
                    "%(service)s: %(item)s x %(qty)s (%(ref)s)",
                    service=line.service_id.name,
                    item=line.name or '-', qty=line.quantity, ref=self.name,
                ),
                'quantity': line.quantity,
                'price_unit': line.price_unit,
                'discount': line.discount,
                'tax_ids': [(6, 0, line.tax_ids.ids)],
                'room_id': self.room_id.id,
                'guest_id': self.guest_id.id,
                'charge_date': fields.Date.context_today(self),
            }
            for line in self.line_ids
        ]


class HotelLaundryLine(models.Model):
    _name = 'hotel.laundry.line'
    _description = 'Laundry Item'
    _inherit = ['hotel.discount.mixin']
    _order = 'order_id, id'

    order_id = fields.Many2one(
        'hotel.laundry.order', required=True, index=True, ondelete='cascade',
    )
    currency_id = fields.Many2one(related='order_id.currency_id', readonly=True)
    company_id = fields.Many2one(related='order_id.company_id', store=True)
    service_id = fields.Many2one('hotel.laundry.service', required=True)
    name = fields.Char(
        string='Item', help="What was handed over: shirt, trousers, saree.",
    )
    rate_mode = fields.Selection(related='service_id.rate_mode', readonly=True)
    quantity = fields.Float(
        default=1.0, required=True,
        help="Pieces, kilograms or lots, depending on the service rate mode.",
    )
    price_unit = fields.Monetary(
        compute='_compute_price_unit', store=True, readonly=False,
    )
    discount = fields.Float(string='Discount %')
    tax_ids = fields.Many2many('account.tax', string='Taxes')
    price_total = fields.Monetary(compute='_compute_price_total', store=True)

    _quantity_positive = models.Constraint(
        'CHECK (quantity > 0)',
        'A laundry line quantity must be greater than zero.',
    )

    @api.depends('service_id')
    def _compute_price_unit(self):
        for line in self:
            line.price_unit = line.service_id.price

    @api.onchange('service_id')
    def _onchange_service_id(self):
        for line in self:
            if line.service_id:
                line.tax_ids = line.service_id.product_id.taxes_id
                if line.service_id.rate_mode == 'per_lot':
                    line.quantity = 1.0

    @api.depends('quantity', 'price_unit', 'discount')
    def _compute_price_total(self):
        for line in self:
            line.price_total = (
                line.quantity * line.price_unit
                * (1.0 - (line.discount or 0.0) / 100.0)
            )

    @api.constrains('discount')
    def _check_discount(self):
        for line in self:
            if not 0.0 <= line.discount <= 100.0:
                raise ValidationError(self.env._(
                    "A discount must be between 0 and 100 percent."
                ))
