# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HotelFacilityUsage(models.Model):
    """A guest's use of the pool, gym, games room or car park.

    Interesting only because of the free allowance. A package that grants "one
    hour of pool" cannot be honoured by a flat discount: the first hour is free
    and the second is not. So usage records hours, asks the entitlement how many
    of them were covered, and bills the remainder.
    """

    _name = 'hotel.facility.usage'
    _description = 'Facility Usage'
    _inherit = ['mail.thread', 'hotel.charge.mixin', 'hotel.discount.mixin']
    _order = 'usage_date desc, id desc'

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
        domain="[('state', '=', 'checked_in')]",
    )
    room_id = fields.Many2one('hotel.room', index=True)
    guest_id = fields.Many2one('hotel.booking.guest', string='Guest')
    guest_name = fields.Char(compute='_compute_guest_name', store=True)

    amenity_id = fields.Many2one(
        'hotel.amenity', string='Facility', required=True,
        domain="[('is_chargeable', '=', True)]",
    )
    # Not `required=True`: a required stored-computed field becomes a NOT NULL
    # column, and PostgreSQL rejects the INSERT before the compute has had a
    # chance to fill it in. The constraint below enforces the same rule at a
    # point where the value actually exists.
    product_id = fields.Many2one(
        'product.product', compute='_compute_from_amenity', store=True,
        readonly=False,
    )
    charge_unit = fields.Selection(
        related='amenity_id.charge_unit', readonly=True,
    )
    usage_date = fields.Date(
        required=True, default=lambda self: fields.Date.context_today(self),
        index=True,
    )
    start_time = fields.Datetime()
    end_time = fields.Datetime()
    hours_used = fields.Float(
        compute='_compute_hours_used', store=True, readonly=False,
        help="Filled from the start and end times when both are given.",
    )
    person_count = fields.Integer(default=1, required=True)

    entitlement_id = fields.Many2one(
        'hotel.entitlement', string='Covered By', readonly=True, copy=False,
    )
    free_hours_applied = fields.Float(readonly=True, copy=False)
    billable_quantity = fields.Float(
        compute='_compute_billable', store=True,
        help="What is actually charged after the package allowance.",
    )
    price_unit = fields.Monetary(
        compute='_compute_from_amenity', store=True, readonly=False,
    )
    discount = fields.Float(string='Discount %')
    tax_ids = fields.Many2many('account.tax', string='Taxes')

    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('confirmed', 'Recorded'),
            ('cancelled', 'Cancelled'),
        ],
        default='draft', required=True, tracking=True,
    )
    note = fields.Char()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'hotel.facility.usage'
                ) or 'New'
        return super().create(vals_list)

    @api.depends('guest_id.name', 'booking_id.guest_name')
    def _compute_guest_name(self):
        for usage in self:
            usage.guest_name = usage.guest_id.name or usage.booking_id.guest_name

    @api.depends('amenity_id')
    def _compute_from_amenity(self):
        for usage in self:
            amenity = usage.amenity_id
            usage.product_id = amenity.product_id
            usage.price_unit = amenity.price or amenity.product_id.lst_price

    @api.depends('start_time', 'end_time')
    def _compute_hours_used(self):
        for usage in self:
            if usage.start_time and usage.end_time \
                    and usage.end_time > usage.start_time:
                delta = usage.end_time - usage.start_time
                usage.hours_used = delta.total_seconds() / 3600.0
            elif not usage.hours_used:
                usage.hours_used = 0.0

    @api.depends('charge_unit', 'hours_used', 'person_count', 'state',
                 'free_hours_applied', 'entitlement_id',
                 'entitlement_id.free_hours', 'entitlement_id.hours_consumed')
    def _compute_billable(self):
        """How much is actually charged, after any package allowance.

        Once the usage is confirmed the figure is derived from
        ``free_hours_applied`` - the allowance that was actually granted - and
        not from the entitlement's live remaining hours. Otherwise confirming
        the record consumes the allowance, the entitlement then reports nothing
        free left, and this same usage silently re-prices itself upward from
        1.5 hours to the full 2.5.
        """
        for usage in self:
            unit = usage.charge_unit
            if unit == 'per_hour':
                hours = usage.hours_used or 0.0
                if usage.state == 'confirmed':
                    covered = usage.free_hours_applied or 0.0
                elif usage.entitlement_id:
                    covered = min(hours, max(
                        usage.entitlement_id.free_hours
                        - usage.entitlement_id.hours_consumed, 0.0,
                    ))
                else:
                    covered = 0.0
                usage.billable_quantity = max(hours - covered, 0.0)
            elif unit == 'per_person':
                usage.billable_quantity = usage.person_count or 1
            else:
                # per_use and per_day: an entitlement covers the whole event.
                usage.billable_quantity = 0.0 if usage.entitlement_id else 1.0

    @api.depends('billable_quantity', 'price_unit', 'discount')
    def _compute_amount_total(self):
        for usage in self:
            usage.amount_total = (
                usage.billable_quantity * usage.price_unit
                * (1.0 - (usage.discount or 0.0) / 100.0)
            )

    @api.onchange('room_id')
    def _onchange_room_id(self):
        for usage in self:
            if usage.room_id and not usage.booking_id:
                usage.booking_id = usage.room_id.current_booking_id

    @api.onchange('booking_id', 'amenity_id', 'usage_date')
    def _onchange_claim_entitlement(self):
        for usage in self:
            usage._claim_entitlement()

    @api.onchange('product_id')
    def _onchange_product_id(self):
        for usage in self:
            if usage.product_id and not usage.tax_ids:
                usage.tax_ids = usage.product_id.taxes_id

    @api.constrains('product_id', 'amenity_id')
    def _check_product(self):
        for usage in self:
            if not usage.product_id:
                raise ValidationError(self.env._(
                    "%(facility)s has no service product, so the usage cannot "
                    "be billed. Set one on the amenity.",
                    facility=usage.amenity_id.name or '-',
                ))

    @api.constrains('hours_used', 'person_count')
    def _check_numbers(self):
        for usage in self:
            if usage.hours_used < 0:
                raise ValidationError(self.env._(
                    "Hours used cannot be negative."
                ))
            if usage.person_count < 1:
                raise ValidationError(self.env._(
                    "At least one person must be recorded."
                ))

    @api.constrains('discount')
    def _check_discount(self):
        for usage in self:
            if not 0.0 <= usage.discount <= 100.0:
                raise ValidationError(self.env._(
                    "A discount must be between 0 and 100 percent."
                ))

    def _claim_entitlement(self):
        Entitlement = self.env['hotel.entitlement']
        for usage in self:
            if not usage.booking_id or not usage.product_id:
                continue
            found = Entitlement.find_for_order(
                usage.booking_id, usage.product_id, usage.usage_date,
                guest=usage.guest_id or None,
            )
            usage.entitlement_id = found

    def action_confirm(self):
        """Record the usage: consume the allowance, bill any excess."""
        self._claim_entitlement()
        for usage in self:
            ent = usage.entitlement_id
            if ent:
                covered_hours = 0.0
                if usage.charge_unit == 'per_hour':
                    free_left = max(ent.free_hours - ent.hours_consumed, 0.0)
                    covered_hours = min(usage.hours_used, free_left)
                # Freeze the allowance and flip the state *before* consuming
                # it, so the billable quantity is already anchored to
                # free_hours_applied and cannot drift when the entitlement's
                # remaining hours drop to zero.
                usage.free_hours_applied = covered_hours
                usage.state = 'confirmed'
                ent.consume(
                    quantity=1.0 if usage.charge_unit != 'per_hour' else 0.0,
                    hours=covered_hours,
                    source_model=usage._name, source_id=usage.id,
                    note=usage.name,
                )
            else:
                usage.state = 'confirmed'
            if usage.billable_quantity > 0:
                usage.action_settle()
        return True

    def action_cancel(self):
        self.write({'state': 'cancelled'})
        return True

    # --- charge mixin -----------------------------------------------------
    def _charge_type(self):
        return 'facility'

    def _charge_reference(self):
        self.ensure_one()
        return self.name

    def _charge_lines(self):
        self.ensure_one()
        if self.billable_quantity <= 0:
            return []
        detail = ''
        if self.free_hours_applied:
            detail = self.env._(
                " (%(free)s h covered by the package)",
                free=round(self.free_hours_applied, 2),
            )
        return [{
            'product_id': self.product_id.id,
            'name': self.env._(
                "%(facility)s on %(date)s%(detail)s",
                facility=self.amenity_id.name, date=self.usage_date,
                detail=detail,
            ),
            'quantity': self.billable_quantity,
            'price_unit': self.price_unit,
            'discount': self.discount,
            'tax_ids': [(6, 0, self.tax_ids.ids)],
            'room_id': self.room_id.id,
            'guest_id': self.guest_id.id,
            'entitlement_id': self.entitlement_id.id,
            'charge_date': self.usage_date,
        }]
