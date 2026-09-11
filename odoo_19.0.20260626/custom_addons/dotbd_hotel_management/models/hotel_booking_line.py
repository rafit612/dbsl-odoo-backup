# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain

# Mirrors hotel.booking.LIVE_STATES. Kept as a local tuple rather than an
# import to avoid a load-order dependency between the two models -- every
# other availability-adjacent model in this module (vehicle/spa) does the
# same.
LIVE_STATES = ('confirmed', 'checked_in')


class HotelBookingLine(models.Model):
    """One room, for one date range, on a booking.

    Splitting the booking this way is what makes two ordinary situations
    ordinary instead of special: a guest whose room changes on the second night
    simply has two lines, and a group holding twenty rooms has twenty. Nothing
    downstream needs to know which case it is looking at.
    """

    _name = 'hotel.booking.line'
    _description = 'Booking Room Line'
    _inherit = ['hotel.discount.mixin']
    _order = 'booking_id, date_from, id'

    booking_id = fields.Many2one(
        'hotel.booking', required=True, index=True, ondelete='cascade',
    )
    # Stored so availability can be searched without joining the booking.
    booking_state = fields.Selection(
        related='booking_id.state', string='Booking Status',
        store=True, index=True,
    )
    # Same reason: lets _live_hold_domain filter a still-live deposit hold
    # without joining hotel.booking on every availability check.
    hold_expires_at = fields.Datetime(
        related='booking_id.hold_expires_at', store=True, index=True,
    )
    property_id = fields.Many2one(
        related='booking_id.property_id', store=True, index=True,
    )
    company_id = fields.Many2one(
        related='booking_id.company_id', store=True, index=True,
    )
    currency_id = fields.Many2one(
        related='booking_id.currency_id', readonly=True,
    )
    sequence = fields.Integer(default=10)

    room_type_id = fields.Many2one(
        'hotel.room.type', required=True, index=True,
        domain="[('property_id', '=', property_id)]",
    )
    room_id = fields.Many2one(
        'hotel.room', index=True,
        domain="[('property_id', '=', property_id), "
               "('room_type_id', '=', room_type_id)]",
        help="Left empty on a request that has not been allocated a specific "
             "room yet. Required before the booking can be confirmed.",
    )

    date_from = fields.Date(required=True, index=True)
    date_to = fields.Date(
        required=True, index=True,
        help="Departure date, exclusive. A one-night stay runs from the 3rd to "
             "the 4th.",
    )
    nights = fields.Integer(compute='_compute_nights', store=True)

    adults = fields.Integer(default=2, required=True)
    children = fields.Integer(default=0)
    extra_adults = fields.Integer(
        compute='_compute_extra_adults', store=True, readonly=False,
        help="Adults beyond the number the rate already covers.",
    )
    extra_beds = fields.Integer()
    waive_extra_adult = fields.Boolean(
        string='Waive Extra Adult Charge',
        help="Front desk courtesy. The occupancy still counts, but nothing is "
             "billed for the extra adult.",
    )

    rate_plan_id = fields.Many2one(
        'hotel.rate.plan', string='Forced Rate Plan',
        domain="[('room_type_id', '=', room_type_id)]",
        help="Pin every night to one plan. Leave empty to let the engine pick "
             "the best plan for each night, which is normally what you want.",
    )
    package_id = fields.Many2one(
        'hotel.package', string='Package',
        domain="[('property_id', '=', property_id)]",
    )
    night_ids = fields.One2many(
        'hotel.booking.line.night', 'line_id', string='Nightly Rates',
        help="The per-night arithmetic behind the total. Regenerated whenever "
             "the dates, room type or package change.",
    )

    # --- money -------------------------------------------------------------
    discount = fields.Float(
        string='Discount %',
        help="Extra discount on the room charge for this line, on top of "
             "whatever the rate plan already gave.",
    )
    amount_room = fields.Monetary(compute='_compute_amounts', store=True)
    amount_extra_adult = fields.Monetary(compute='_compute_amounts', store=True)
    amount_extra_bed = fields.Monetary(compute='_compute_amounts', store=True)
    amount_child = fields.Monetary(compute='_compute_amounts', store=True)
    amount_package = fields.Monetary(compute='_compute_amounts', store=True)
    amount_extra = fields.Monetary(compute='_compute_amounts', store=True)
    price_unit_avg = fields.Monetary(
        compute='_compute_amounts', store=True, string='Average Nightly Rate',
    )
    tax_ids = fields.Many2many(
        'account.tax', string='Taxes',
        domain="[('type_tax_use', '=', 'sale')]",
    )
    price_subtotal = fields.Monetary(compute='_compute_amounts', store=True)
    price_tax = fields.Monetary(compute='_compute_amounts', store=True)
    price_total = fields.Monetary(compute='_compute_amounts', store=True)

    rate_breakdown = fields.Char(
        compute='_compute_rate_breakdown',
        help="Human-readable nightly arithmetic, for quoting the guest.",
    )
    note = fields.Char()

    _dates_ordered = models.Constraint(
        'CHECK (date_to > date_from)',
        'A room line must cover at least one night.',
    )
    _occupancy_positive = models.Constraint(
        'CHECK (adults >= 1 AND children >= 0)',
        'A room line needs at least one adult.',
    )

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------
    @api.depends('date_from', 'date_to')
    def _compute_nights(self):
        for line in self:
            if line.date_from and line.date_to and line.date_to > line.date_from:
                line.nights = (line.date_to - line.date_from).days
            else:
                line.nights = 0

    @api.depends('adults', 'room_type_id.base_adults')
    def _compute_extra_adults(self):
        for line in self:
            base = line.room_type_id.base_adults or 0
            line.extra_adults = max((line.adults or 0) - base, 0)

    @api.depends('night_ids.price_unit', 'night_ids.discount', 'nights',
                 'discount', 'extra_adults', 'extra_beds', 'children',
                 'waive_extra_adult', 'room_type_id', 'package_id', 'tax_ids',
                 'booking_id.child_age_ids.age')
    def _compute_amounts(self):
        for line in self:
            rt = line.room_type_id
            nights = line.nights or 0

            # Room: the sum of the nightly rows, then the line discount.
            room_gross = sum(
                n.price_unit * (1.0 - (n.discount or 0.0) / 100.0)
                for n in line.night_ids
            )
            room = room_gross * (1.0 - (line.discount or 0.0) / 100.0)

            extra_adult = 0.0
            if not line.waive_extra_adult:
                extra_adult = (
                    (line.extra_adults or 0) * (rt.extra_adult_price or 0.0) * nights
                )
            extra_bed = (line.extra_beds or 0) * (rt.extra_bed_price or 0.0) * nights
            child = line._compute_child_amount(nights)
            package = line.package_id.price_for_stay(nights) if line.package_id else 0.0

            extra = extra_adult + extra_bed + child + package
            subtotal = room + extra

            taxes = line.tax_ids or rt.get_effective_taxes(line.company_id)
            if taxes and subtotal:
                res = taxes.compute_all(
                    subtotal, currency=line.currency_id, quantity=1.0,
                    product=rt.product_id,
                    partner=line.booking_id.partner_id or None,
                )
                subtotal_taxed = res['total_excluded']
                tax_amount = res['total_included'] - res['total_excluded']
            else:
                subtotal_taxed = subtotal
                tax_amount = 0.0

            line.amount_room = room
            line.amount_extra_adult = extra_adult
            line.amount_extra_bed = extra_bed
            line.amount_child = child
            line.amount_package = package
            line.amount_extra = extra
            line.price_subtotal = subtotal_taxed
            line.price_tax = tax_amount
            line.price_total = subtotal_taxed + tax_amount
            line.price_unit_avg = (room / nights) if nights else 0.0

    def _compute_child_amount(self, nights):
        """Nightly child charges resolved through the property's age bands."""
        self.ensure_one()
        if not self.children:
            return 0.0
        prop = self.property_id
        extra_adult_price = self.room_type_id.extra_adult_price or 0.0

        # Use the declared ages when they are available; otherwise fall back to
        # the band covering the property's free-age limit, so a quick booking
        # without ages still prices something sane rather than zero.
        ages = self.booking_id.child_age_ids.mapped('age')
        if not ages:
            ages = [prop.child_free_age_limit] * self.children
        ages = ages[:self.children]

        Policy = self.env['hotel.child.policy']
        total = 0.0
        for age in ages:
            policy = Policy.resolve_for_age(prop.id, age)
            if policy:
                total += policy.charge_per_night(extra_adult_price) * nights
        return total

    @api.depends('night_ids.price_unit', 'night_ids.date')
    def _compute_rate_breakdown(self):
        for line in self:
            if not line.night_ids:
                line.rate_breakdown = ''
                continue
            parts = [
                f"{n.date.strftime('%d %b')}: {n.price_unit:,.0f}"
                for n in line.night_ids
            ]
            line.rate_breakdown = " + ".join(parts)

    # ------------------------------------------------------------------
    # Nightly rate generation
    # ------------------------------------------------------------------
    @api.onchange('room_type_id', 'date_from', 'date_to', 'rate_plan_id',
                  'package_id')
    def _onchange_rebuild_nights(self):
        for line in self:
            line._rebuild_nights()

    def _rebuild_nights(self):
        """Regenerate the nightly rows from the pricing engine."""
        RatePlan = self.env['hotel.rate.plan']
        for line in self:
            if not (line.room_type_id and line.date_from and line.date_to):
                line.night_ids = [(5, 0, 0)]
                continue
            if line.date_to <= line.date_from:
                line.night_ids = [(5, 0, 0)]
                continue

            nightly = RatePlan.resolve_nightly_prices(
                line.room_type_id, line.date_from, line.date_to,
                booking_source=line.booking_id.booking_source,
                forced_plan=line.rate_plan_id or None,
            )
            line.night_ids = [(5, 0, 0)] + [
                (0, 0, {
                    'date': n['date'],
                    'rate_plan_id': n['rate_plan_id'],
                    'season_id': n['season_id'],
                    'price_unit': n['price_unit'],
                })
                for n in nightly
            ]

    def action_rebuild_rates(self):
        """Manual re-price, for when rate plans changed after booking."""
        self._rebuild_nights()
        return True

    # ------------------------------------------------------------------
    # Constraints
    # ------------------------------------------------------------------
    @api.constrains('room_id', 'room_type_id')
    def _check_room_matches_type(self):
        for line in self:
            if line.room_id and line.room_id.room_type_id != line.room_type_id:
                raise ValidationError(self.env._(
                    "Room %(room)s is a %(actual)s, not a %(wanted)s.",
                    room=line.room_id.name,
                    actual=line.room_id.room_type_id.name,
                    wanted=line.room_type_id.name,
                ))

    @api.constrains('adults', 'children', 'room_type_id', 'extra_beds')
    def _check_occupancy(self):
        for line in self:
            rt = line.room_type_id
            if not rt:
                continue
            if line.adults > rt.max_adults:
                raise ValidationError(self.env._(
                    "%(type)s takes at most %(max)s adults, but %(asked)s were "
                    "entered. Add another room, or a room type that holds more.",
                    type=rt.name, max=rt.max_adults, asked=line.adults,
                ))
            if line.children > rt.max_children:
                raise ValidationError(self.env._(
                    "%(type)s takes at most %(max)s children, but %(asked)s "
                    "were entered.",
                    type=rt.name, max=rt.max_children, asked=line.children,
                ))
            if line.adults + line.children > rt.max_occupancy:
                raise ValidationError(self.env._(
                    "%(type)s holds %(max)s people in total; %(asked)s were "
                    "entered.",
                    type=rt.name, max=rt.max_occupancy,
                    asked=line.adults + line.children,
                ))

    @api.constrains('discount')
    def _check_discount(self):
        for line in self:
            if not 0.0 <= line.discount <= 100.0:
                raise ValidationError(self.env._(
                    "A line discount must be between 0 and 100 percent."
                ))

    @api.constrains('package_id', 'room_type_id', 'date_from', 'date_to')
    def _check_package(self):
        for line in self:
            if not line.package_id:
                continue
            if not line.package_id.is_available_for(
                line.room_type_id, line.date_from, line.date_to,
            ):
                raise ValidationError(self.env._(
                    "Package %(pkg)s is not available for %(type)s on those "
                    "dates. Check its room types, validity window and minimum "
                    "stay.",
                    pkg=line.package_id.name, type=line.room_type_id.name,
                ))

    @api.constrains('date_from', 'date_to', 'booking_id')
    def _check_inside_stay(self):
        """A room line must sit inside the booking's own stay window."""
        for line in self:
            booking = line.booking_id
            if not (booking.arrival_date and booking.departure_date):
                continue
            if line.date_from < booking.arrival_date or line.date_to > booking.departure_date:
                raise ValidationError(self.env._(
                    "The room line %(start)s to %(end)s falls outside the stay "
                    "%(arrival)s to %(departure)s. Widen the booking dates "
                    "first.",
                    start=line.date_from, end=line.date_to,
                    arrival=booking.arrival_date,
                    departure=booking.departure_date,
                ))

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        # Nightly rows are generated server side too, so lines created by the
        # website controller or an import get priced without an onchange.
        for line in lines:
            if not line.night_ids:
                line._rebuild_nights()
        return lines

    def write(self, vals):
        res = super().write(vals)
        if {'date_from', 'date_to', 'room_type_id', 'rate_plan_id'} & set(vals):
            self._rebuild_nights()
        return res

    # ------------------------------------------------------------------
    # Folio
    # ------------------------------------------------------------------
    def _company_taxes(self, product):
        """The product's sale taxes, restricted to this line's company.

        A product may carry taxes from several companies; mixing them on one
        invoice line makes Odoo reject the whole invoice.
        """
        self.ensure_one()
        company = self.company_id or self.env.company
        return product.taxes_id.filtered(
            lambda t: not t.company_id or t.company_id == company
        )

    @api.model
    def _live_hold_domain(self):
        """Domain matching lines that genuinely hold their room right now.

        That is a confirmed or checked-in booking, or a still-pending one
        whose deposit hold has not yet run out (hotel.booking.hold_expires_at,
        set by action_request_deposit to property.booking_hold_minutes from
        the request, cleared on confirm or cancel). A pending booking whose
        hold *has* expired is deliberately excluded even though its state
        column has not caught up yet -- the recurring cron
        (hotel.booking._cron_expire_stale_holds) that would flip it to
        cancelled may not have run yet, but the room must already be
        sellable to the next request, not stuck waiting for that cron.
        """
        return Domain('booking_state', 'in', LIVE_STATES) | Domain([
            ('booking_state', '=', 'pending_payment'),
            ('hold_expires_at', '>', fields.Datetime.now()),
        ])

    def _post_to_folio(self, folio):
        """Write these room charges onto a folio.

        Room nights go on as one line per booking line rather than one per
        night, because that is how a guest reads a bill, and the nightly detail
        is still one click away on the booking.
        """
        FolioLine = self.env['hotel.folio.line']
        vals_list = []
        for line in self:
            rt = line.room_type_id
            taxes = line.tax_ids or rt.get_effective_taxes(line.company_id)

            vals_list.append({
                'folio_id': folio.id,
                'booking_id': line.booking_id.id,
                'booking_line_id': line.id,
                'room_id': line.room_id.id,
                'product_id': rt.product_id.id,
                'name': self.env._(
                    "%(type)s, room %(room)s, %(nights)s night(s): %(detail)s",
                    type=rt.name, room=line.room_id.name or '-',
                    nights=line.nights, detail=line.rate_breakdown or '',
                ),
                'quantity': 1.0,
                'price_unit': line.amount_room,
                'tax_ids': [(6, 0, taxes.ids)],
                'charge_type': 'room',
                'charge_date': line.date_from,
                'source_model': line._name,
                'source_id': line.id,
            })

            if line.amount_extra_adult and rt.extra_adult_product_id:
                vals_list.append({
                    'folio_id': folio.id,
                    'booking_id': line.booking_id.id,
                    'booking_line_id': line.id,
                    'room_id': line.room_id.id,
                    'product_id': rt.extra_adult_product_id.id,
                    'name': self.env._(
                        "Extra adult x %(n)s for %(nights)s night(s)",
                        n=line.extra_adults, nights=line.nights,
                    ),
                    'quantity': line.extra_adults * line.nights,
                    'price_unit': rt.extra_adult_price,
                    'tax_ids': [(6, 0, line._company_taxes(rt.extra_adult_product_id).ids)],
                    'charge_type': 'room',
                    'charge_date': line.date_from,
                    'source_model': line._name,
                    'source_id': line.id,
                })

            if line.amount_extra_bed and rt.extra_bed_product_id:
                vals_list.append({
                    'folio_id': folio.id,
                    'booking_id': line.booking_id.id,
                    'booking_line_id': line.id,
                    'room_id': line.room_id.id,
                    'product_id': rt.extra_bed_product_id.id,
                    'name': self.env._(
                        "Extra bed x %(n)s for %(nights)s night(s)",
                        n=line.extra_beds, nights=line.nights,
                    ),
                    'quantity': line.extra_beds * line.nights,
                    'price_unit': rt.extra_bed_price,
                    'tax_ids': [(6, 0, line._company_taxes(rt.extra_bed_product_id).ids)],
                    'charge_type': 'room',
                    'charge_date': line.date_from,
                    'source_model': line._name,
                    'source_id': line.id,
                })

            if line.amount_child:
                vals_list.extend(line._child_folio_vals(folio))

            if line.amount_package and line.package_id.product_id:
                vals_list.append({
                    'folio_id': folio.id,
                    'booking_id': line.booking_id.id,
                    'booking_line_id': line.id,
                    'room_id': line.room_id.id,
                    'product_id': line.package_id.product_id.id,
                    'name': line.package_id.name,
                    'quantity': 1.0,
                    'price_unit': line.amount_package,
                    'tax_ids': [(6, 0, line._company_taxes(line.package_id.product_id).ids)],
                    'charge_type': 'room',
                    'charge_date': line.date_from,
                    'source_model': line._name,
                    'source_id': line.id,
                })

        return FolioLine.create(vals_list) if vals_list else FolioLine

    def _child_folio_vals(self, folio):
        """One folio line per chargeable child band on this room line."""
        self.ensure_one()
        prop = self.property_id
        Policy = self.env['hotel.child.policy']
        extra_adult_price = self.room_type_id.extra_adult_price or 0.0
        ages = self.booking_id.child_age_ids.mapped('age')[:self.children]

        grouped = {}
        for age in ages:
            policy = Policy.resolve_for_age(prop.id, age)
            if not policy or policy.charge_mode == 'free':
                continue
            grouped.setdefault(policy, 0)
            grouped[policy] += 1

        vals = []
        for policy, count in grouped.items():
            product = policy.product_id or self.room_type_id.extra_adult_product_id
            if not product:
                continue
            vals.append({
                'folio_id': folio.id,
                'booking_id': self.booking_id.id,
                'booking_line_id': self.id,
                'room_id': self.room_id.id,
                'product_id': product.id,
                'name': self.env._(
                    "Child (%(band)s) x %(n)s for %(nights)s night(s)",
                    band=policy.name, n=count, nights=self.nights,
                ),
                'quantity': count * self.nights,
                'price_unit': policy.charge_per_night(extra_adult_price),
                'tax_ids': [(6, 0, self._company_taxes(product).ids)],
                'charge_type': 'room',
                'charge_date': self.date_from,
                'source_model': self._name,
                'source_id': self.id,
            })
        return vals

    # ------------------------------------------------------------------
    # Room moves
    # ------------------------------------------------------------------
    def action_split_for_room_change(self):
        """Split this line so the guest can move room part-way through.

        Opens the wizard rather than guessing the date, because the desk knows
        which night the move happens on.
        """
        self.ensure_one()
        if self.nights < 2:
            raise UserError(self.env._(
                "A one-night line cannot be split. Change the room on the line "
                "instead."
            ))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Move Guest to Another Room"),
            'res_model': 'hotel.room.move',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_line_id': self.id},
        }


class HotelBookingLineNight(models.Model):
    """One night's price on a room line.

    Exists so a quote can be shown as arithmetic rather than an average. A stay
    that straddles a weekday and a weekend rate genuinely costs two different
    amounts, and a guest quoted "6,000 plus 5,000, total 11,000" can check it.
    """

    _name = 'hotel.booking.line.night'
    _description = 'Booking Nightly Rate'
    _inherit = ['hotel.discount.mixin']
    _order = 'line_id, date'

    line_id = fields.Many2one(
        'hotel.booking.line', required=True, index=True, ondelete='cascade',
    )
    booking_id = fields.Many2one(
        related='line_id.booking_id', store=True, index=True,
    )
    currency_id = fields.Many2one(related='line_id.currency_id', readonly=True)
    date = fields.Date(required=True, index=True)
    weekday = fields.Char(compute='_compute_weekday')
    rate_plan_id = fields.Many2one('hotel.rate.plan', readonly=True)
    season_id = fields.Many2one('hotel.season', readonly=True)
    price_unit = fields.Monetary(required=True)
    discount = fields.Float(
        string='Discount %',
        help="Override for a single night, for the rare case where one night "
             "is negotiated separately.",
    )
    price_after_discount = fields.Monetary(
        compute='_compute_price_after_discount', store=True,
    )

    _date_unique = models.Constraint(
        'unique (line_id, date)',
        'That night is already priced on this room line.',
    )

    @api.depends('date')
    def _compute_weekday(self):
        for night in self:
            night.weekday = night.date.strftime('%a') if night.date else ''

    @api.depends('price_unit', 'discount')
    def _compute_price_after_discount(self):
        for night in self:
            night.price_after_discount = (
                night.price_unit * (1.0 - (night.discount or 0.0) / 100.0)
            )

    @api.constrains('discount')
    def _check_discount(self):
        for night in self:
            if not 0.0 <= night.discount <= 100.0:
                raise ValidationError(self.env._(
                    "A nightly discount must be between 0 and 100 percent."
                ))
