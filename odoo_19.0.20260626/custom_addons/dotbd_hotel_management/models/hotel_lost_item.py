# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HotelLostItemCharge(models.Model):
    """A charge for something lost, broken or taken.

    Key cards, remotes, towels and minibar overuse. Small amounts, but they are
    the ones guests argue about, so each one is a document with a note and a
    photo rather than an unexplained line on the bill.
    """

    _name = 'hotel.lost.item.charge'
    _description = 'Lost or Damaged Item Charge'
    _inherit = ['mail.thread', 'hotel.charge.mixin', 'hotel.discount.mixin']
    _order = 'charge_date desc, id desc'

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
        'hotel.booking', index=True,
        domain="[('state', 'in', ('checked_in', 'checked_out'))]",
    )
    room_id = fields.Many2one('hotel.room', required=True, index=True)
    guest_id = fields.Many2one('hotel.booking.guest', string='Guest')

    product_id = fields.Many2one(
        'product.product', string='Item', required=True,
        help="Key card, remote control, towel, minibar item. Kept as a product "
             "so the replacement cost and stock are tracked normally.",
    )
    reason = fields.Selection(
        [
            ('lost', 'Lost'),
            ('damaged', 'Damaged'),
            ('missing', 'Missing from the room'),
            ('consumed', 'Consumed beyond the allowance'),
        ],
        default='lost', required=True,
    )
    charge_date = fields.Date(
        required=True, default=lambda self: fields.Date.context_today(self),
    )
    quantity = fields.Float(default=1.0, required=True)
    price_unit = fields.Monetary(
        compute='_compute_price_unit', store=True, readonly=False,
    )
    discount = fields.Float(
        string='Waiver %',
        help="Use to write off part of the charge as a goodwill gesture.",
    )
    tax_ids = fields.Many2many('account.tax', string='Taxes')
    description = fields.Text(required=True)
    photo = fields.Image(max_width=1920, max_height=1920)
    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('confirmed', 'Confirmed'),
            ('waived', 'Waived'),
        ],
        default='draft', required=True, tracking=True,
    )

    _quantity_positive = models.Constraint(
        'CHECK (quantity > 0)',
        'The quantity must be greater than zero.',
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'hotel.lost.item.charge'
                ) or 'New'
        return super().create(vals_list)

    @api.depends('product_id')
    def _compute_price_unit(self):
        for charge in self:
            charge.price_unit = charge.product_id.lst_price

    @api.depends('quantity', 'price_unit', 'discount')
    def _compute_amount_total(self):
        for charge in self:
            charge.amount_total = (
                charge.quantity * charge.price_unit
                * (1.0 - (charge.discount or 0.0) / 100.0)
            )

    @api.onchange('room_id')
    def _onchange_room_id(self):
        for charge in self:
            if charge.room_id and not charge.booking_id:
                charge.booking_id = charge.room_id.current_booking_id

    @api.onchange('product_id')
    def _onchange_product_id(self):
        for charge in self:
            if charge.product_id and not charge.tax_ids:
                charge.tax_ids = charge.product_id.taxes_id

    @api.constrains('discount')
    def _check_discount(self):
        for charge in self:
            if not 0.0 <= charge.discount <= 100.0:
                raise ValidationError(self.env._(
                    "A waiver must be between 0 and 100 percent."
                ))

    def action_confirm(self):
        self.write({'state': 'confirmed'})
        for charge in self:
            if not charge.is_charged:
                charge.action_settle()
        return True

    def action_waive(self):
        """Write the charge off entirely."""
        self.write({'state': 'waived', 'discount': 100.0})
        for charge in self:
            charge.message_post(body=self.env._(
                "Waived in full by %(user)s.", user=self.env.user.name,
            ))
        return True

    # --- charge mixin -----------------------------------------------------
    def _charge_type(self):
        return 'lost_item'

    def _charge_reference(self):
        self.ensure_one()
        return self.name

    def _charge_lines(self):
        self.ensure_one()
        reason_labels = dict(self._fields['reason'].selection)
        return [{
            'product_id': self.product_id.id,
            'name': self.env._(
                "%(item)s %(reason)s in room %(room)s (%(ref)s)",
                item=self.product_id.display_name,
                reason=reason_labels.get(self.reason, ''),
                room=self.room_id.name, ref=self.name,
            ),
            'quantity': self.quantity,
            'price_unit': self.price_unit,
            'discount': self.discount,
            'tax_ids': [(6, 0, self.tax_ids.ids)],
            'room_id': self.room_id.id,
            'guest_id': self.guest_id.id,
            'charge_date': self.charge_date,
        }]
