# -*- coding: utf-8 -*-
import uuid
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain
from odoo.tools import float_round

LIVE_STATES = ('confirmed', 'checked_in')


class HotelBooking(models.Model):
    """A reservation.

    Deliberately not one room and one date range. A booking holds a set of
    lines, each line being one room for one date range, which is what makes the
    two awkward real cases work without special code: a guest who has to change
    room mid-stay because the first room was not free for the second night, and
    a company reserving twenty-five rooms for fifty people on one account.
    """

    _name = 'hotel.booking'
    _description = 'Hotel Booking'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'pos.load.mixin',
                'hotel.discount.mixin', 'portal.mixin',
                'hotel.notification.mixin']
    _order = 'arrival desc, id desc'

    name = fields.Char(
        required=True, copy=False, readonly=True, index=True, default='New',
    )
    property_id = fields.Many2one(
        'hotel.property', required=True, index=True, tracking=True,
        default=lambda self: self.env['hotel.property'].search([], limit=1),
    )
    company_id = fields.Many2one(
        related='property_id.company_id', store=True, index=True,
    )
    currency_id = fields.Many2one(related='property_id.currency_id', readonly=True)
    active = fields.Boolean(default=True)

    # --- who ---------------------------------------------------------------
    partner_id = fields.Many2one(
        'res.partner', string='Billed To', index=True, tracking=True,
        help="Contact the invoice is issued to. For a corporate booking this is "
             "the company; the guest staying is on the guest list.",
    )
    guest_name = fields.Char(required=True, tracking=True)
    guest_mobile = fields.Char(
        index=True, tracking=True,
        help="Used to find the booking at the front desk and in the point of "
             "sale, and to authenticate a cancellation request from the "
             "website.",
    )
    guest_email = fields.Char(index=True, tracking=True)
    guest_address = fields.Char()
    guest_city = fields.Char()
    guest_zip = fields.Char()
    guest_country_id = fields.Many2one('res.country', string='Country')
    guest_nid = fields.Char(string='ID / Passport Number')
    guest_dob = fields.Date(string='Date of Birth')

    booking_source = fields.Selection(
        [
            ('website', 'Website'),
            ('phone', 'Phone'),
            ('walk_in', 'Walk in'),
            ('corporate', 'Corporate'),
            ('agent', 'Travel agent'),
            ('ota', 'Online travel agency'),
            ('other', 'Other'),
        ],
        default='phone', required=True, tracking=True,
    )
    channel_partner_id = fields.Many2one(
        'hotel.channel.partner', string='Booked Via', readonly=True,
        copy=False, index=True,
        help="Set when this booking was created through the booking API by "
             "a third-party site or channel, rather than the property's own "
             "website or front desk.",
    )
    corporate_partner_id = fields.Many2one(
        'res.partner', string='Corporate Account',
        domain="[('is_company', '=', True)]",
        help="Set for a corporate account. The guest's bill can then be "
             "settled against the company rather than the individual guest.",
    )
    is_group_booking = fields.Boolean(
        tracking=True,
        help="Marks a block booking. Group bookings expect a guest roster and "
             "are usually settled on one invoice.",
    )
    group_size = fields.Integer(
        help="Head count the group declared, for comparison against the roster.",
    )

    # --- when --------------------------------------------------------------
    arrival = fields.Datetime(
        required=True, tracking=True, index=True,
        default=lambda self: fields.Datetime.now(),
    )
    departure = fields.Datetime(required=True, tracking=True, index=True)
    arrival_date = fields.Date(
        compute='_compute_stay_dates', store=True, index=True,
    )
    departure_date = fields.Date(
        compute='_compute_stay_dates', store=True, index=True,
    )
    nights = fields.Integer(compute='_compute_stay_dates', store=True)
    actual_checkin = fields.Datetime(readonly=True, copy=False)
    actual_checkout = fields.Datetime(readonly=True, copy=False)
    expected_arrival_time = fields.Float(
        help="Time the guest said they would arrive, for the arrivals list.",
    )
    arrival_flight = fields.Char()

    # --- how many ----------------------------------------------------------
    adults = fields.Integer(default=2, required=True, tracking=True)
    children = fields.Integer(default=0, tracking=True)
    child_age_ids = fields.One2many(
        'hotel.booking.child', 'booking_id', string='Children Ages',
        help="One row per child. Ages drive the child policy band, so a family "
             "with a four-year-old and a twelve-year-old is billed correctly.",
    )

    # --- what --------------------------------------------------------------
    line_ids = fields.One2many(
        'hotel.booking.line', 'booking_id', string='Rooms', copy=True,
    )
    guest_ids = fields.One2many(
        'hotel.booking.guest', 'booking_id', string='Guest List',
    )
    entitlement_ids = fields.One2many(
        'hotel.entitlement', 'booking_id', string='Entitlements',
    )
    folio_id = fields.Many2one(
        'hotel.folio', string='Guest Bill', readonly=True, copy=False,
    )
    room_ids = fields.Many2many(
        'hotel.room', string='Assigned Rooms',
        compute='_compute_room_ids', store=True,
    )
    room_names = fields.Char(compute='_compute_room_ids', store=True)
    room_count = fields.Integer(compute='_compute_room_ids', store=True)

    # --- state -------------------------------------------------------------
    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('pending_payment', 'Awaiting deposit'),
            ('confirmed', 'Confirmed'),
            ('checked_in', 'Checked in'),
            ('checked_out', 'Checked out'),
            ('done', 'Settled'),
            ('cancel_requested', 'Cancellation requested'),
            ('cancelled', 'Cancelled'),
            ('no_show', 'No show'),
        ],
        default='draft', required=True, tracking=True, index=True,
        copy=False,
        help="A website booking waits in 'Awaiting deposit' until the advance "
             "clears, which is when the room is actually held.",
    )

    # --- money -------------------------------------------------------------
    global_discount = fields.Float(
        string='Global Discount %', tracking=True,
        help="Applied on top of any line discount. Capped by the ceiling on "
             "the user taking the booking.",
    )
    amount_room = fields.Monetary(compute='_compute_amounts', store=True)
    amount_extra = fields.Monetary(
        compute='_compute_amounts', store=True,
        help="Extra adults, extra beds, children and package supplements.",
    )
    amount_untaxed = fields.Monetary(compute='_compute_amounts', store=True)
    amount_tax = fields.Monetary(compute='_compute_amounts', store=True)
    amount_total = fields.Monetary(
        compute='_compute_amounts', store=True, tracking=True,
    )
    deposit_percent = fields.Float(
        tracking=True,
        help="Share of the total needed to hold the reservation. Defaults from "
             "the property and can be overridden per booking.",
    )
    deposit_amount = fields.Monetary(compute='_compute_deposit', store=True)
    amount_paid = fields.Monetary(compute='_compute_paid', store=True)
    balance_due = fields.Monetary(compute='_compute_paid', store=True)
    deposit_paid = fields.Boolean(compute='_compute_paid', store=True)

    invoice_ids = fields.Many2many(
        'account.move', relation='hotel_booking_account_move_rel',
        column1='booking_id', column2='move_id',
        string='Invoices', copy=False,
    )
    invoice_count = fields.Integer(compute='_compute_invoice_count')

    # --- cancellation ------------------------------------------------------
    cancel_reason = fields.Text()
    cancel_requested_on = fields.Datetime(readonly=True, copy=False)
    cancel_requested_by = fields.Selection(
        [('guest', 'Guest'), ('hotel', 'Hotel')], readonly=True, copy=False,
    )
    refund_percent = fields.Float(
        help="Share of the deposit returned. Decided case by case, which is why "
             "a cancellation request only moves to 'Cancellation requested' and "
             "waits for a human.",
    )
    refund_amount = fields.Monetary(readonly=True, copy=False)
    cancelled_on = fields.Datetime(
        readonly=True, copy=False,
        help="When the cancellation was actually confirmed, as opposed to "
             "cancel_requested_on which only marks when a request came in "
             "and may never be followed through.",
    )

    # --- temporary hold ------------------------------------------------------
    hold_expires_at = fields.Datetime(
        readonly=True, copy=False,
        help="Set when the deposit is requested, to property.booking_hold_"
             "minutes from now. Until this passes, the room is genuinely held "
             "against every other booking, the same as a confirmed one -- see "
             "hotel.room._get_occupied_room_ids. Cleared once the booking is "
             "confirmed or cancelled, since the hold no longer means anything "
             "either way.",
    )
    hold_expired = fields.Boolean(
        default=False, copy=False,
        help="True when this booking was cancelled automatically because its "
             "deposit hold ran out before payment arrived, rather than by a "
             "guest or staff decision. Drives the dashboard's expired-holds "
             "count and its own list filter.",
    )

    # --- misc --------------------------------------------------------------
    # Provided by portal.mixin; redeclared only to keep it off the eyes of
    # staff who have no reason to see a guest's access link.
    access_token = fields.Char(
        copy=False, groups='dotbd_hotel_management.group_hotel_front_desk',
        help="Authenticates the guest on the public booking pages without a "
             "portal login.",
    )
    remarks = fields.Text(string='Guest Remarks')
    internal_note = fields.Text()
    user_id = fields.Many2one(
        'res.users', string='Taken By', default=lambda self: self.env.user,
        tracking=True,
    )
    late_checkout_charged = fields.Boolean(readonly=True, copy=False)

    @api.model
    def _hotel_discount_fields(self):
        return ('global_discount',)

    def _compute_access_url(self):
        super()._compute_access_url()
        for booking in self:
            booking.access_url = f'/my/bookings/{booking.id}'

    _deposit_percent_range = models.Constraint(
        'CHECK (deposit_percent >= 0 AND deposit_percent <= 100)',
        'The deposit percentage must be between 0 and 100.',
    )
    _adults_positive = models.Constraint(
        'CHECK (adults >= 1)',
        'A booking needs at least one adult.',
    )

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------
    @api.depends('arrival', 'departure')
    def _compute_stay_dates(self):
        for booking in self:
            if booking.arrival and booking.departure:
                booking.arrival_date = booking.arrival.date()
                booking.departure_date = booking.departure.date()
                booking.nights = max(
                    (booking.departure.date() - booking.arrival.date()).days, 0,
                )
            else:
                booking.arrival_date = False
                booking.departure_date = False
                booking.nights = 0

    @api.depends('line_ids.room_id')
    def _compute_room_ids(self):
        for booking in self:
            rooms = booking.line_ids.room_id
            booking.room_ids = rooms
            booking.room_names = ", ".join(rooms.mapped('name'))
            booking.room_count = len(rooms)

    @api.depends('line_ids.price_subtotal', 'line_ids.price_tax',
                 'line_ids.price_total', 'line_ids.amount_extra',
                 'global_discount')
    def _compute_amounts(self):
        for booking in self:
            lines = booking.line_ids
            room = sum(lines.mapped('amount_room'))
            extra = sum(lines.mapped('amount_extra'))
            untaxed = sum(lines.mapped('price_subtotal'))
            tax = sum(lines.mapped('price_tax'))

            factor = 1.0 - (booking.global_discount or 0.0) / 100.0
            booking.amount_room = room * factor
            booking.amount_extra = extra * factor
            booking.amount_untaxed = untaxed * factor
            booking.amount_tax = tax * factor
            booking.amount_total = (untaxed + tax) * factor

    @api.depends('amount_total', 'deposit_percent')
    def _compute_deposit(self):
        for booking in self:
            percent = booking.deposit_percent or 0.0
            booking.deposit_amount = float_round(
                booking.amount_total * percent / 100.0, precision_digits=2,
            )

    @api.depends('invoice_ids.payment_state', 'invoice_ids.amount_total',
                 'invoice_ids.amount_residual', 'invoice_ids.state',
                 'amount_total', 'deposit_amount')
    def _compute_paid(self):
        for booking in self:
            posted = booking.invoice_ids.filtered(
                lambda m: m.state == 'posted' and m.move_type == 'out_invoice'
            )
            credits = booking.invoice_ids.filtered(
                lambda m: m.state == 'posted' and m.move_type == 'out_refund'
            )
            paid = sum(m.amount_total - m.amount_residual for m in posted)
            paid -= sum(m.amount_total - m.amount_residual for m in credits)
            booking.amount_paid = paid
            booking.balance_due = booking.amount_total - paid
            booking.deposit_paid = bool(
                booking.deposit_amount
                and paid >= booking.deposit_amount - 0.01
            )

    @api.depends('invoice_ids')
    def _compute_invoice_count(self):
        for booking in self:
            booking.invoice_count = len(booking.invoice_ids)

    # ------------------------------------------------------------------
    # Onchange / defaults
    # ------------------------------------------------------------------
    @api.onchange('property_id')
    def _onchange_property_id(self):
        for booking in self:
            if booking.property_id:
                if not booking.deposit_percent:
                    booking.deposit_percent = booking.property_id.deposit_percent
                booking._align_stay_times()

    @api.onchange('arrival', 'departure')
    def _onchange_stay(self):
        self._align_stay_times()

    def _align_stay_times(self):
        """Snap the clock part of arrival and departure to the property policy.

        Staff type dates, not times. The property says check-in is 2 PM and
        check-out is noon, so that is what the booking should say unless someone
        deliberately edits it.
        """
        for booking in self:
            prop = booking.property_id
            if not prop:
                continue
            if booking.arrival:
                booking.arrival = booking._with_time(booking.arrival, prop.checkin_time)
            if booking.departure:
                booking.departure = booking._with_time(
                    booking.departure, prop.checkout_time,
                )

    @staticmethod
    def _with_time(value, float_hour):
        hours = int(float_hour)
        minutes = int(round((float_hour - hours) * 60))
        return value.replace(hour=min(hours, 23), minute=min(minutes, 59),
                             second=0, microsecond=0)

    @api.onchange('children')
    def _onchange_children(self):
        """Keep the child age rows in step with the declared child count."""
        for booking in self:
            current = len(booking.child_age_ids)
            target = max(booking.children or 0, 0)
            if target > current:
                for _ in range(target - current):
                    booking.child_age_ids = [(0, 0, {'age': 0})]
            elif target < current:
                # Drop the trailing rows.
                to_drop = booking.child_age_ids[target:]
                booking.child_age_ids -= to_drop

    # ------------------------------------------------------------------
    # Constraints
    # ------------------------------------------------------------------
    @api.constrains('arrival', 'departure')
    def _check_stay(self):
        for booking in self:
            if booking.arrival and booking.departure:
                if booking.departure <= booking.arrival:
                    raise ValidationError(self.env._(
                        "Departure must be after arrival."
                    ))
                if booking.departure.date() == booking.arrival.date():
                    raise ValidationError(self.env._(
                        "A stay must cover at least one night. For a day-use "
                        "booking, record it as a venue booking instead."
                    ))

    @api.constrains('children', 'child_age_ids')
    def _check_children(self):
        for booking in self:
            if booking.children and len(booking.child_age_ids) != booking.children:
                raise ValidationError(self.env._(
                    "%(count)s children were declared but %(rows)s ages were "
                    "entered. The age of each child decides how they are "
                    "charged, so all of them are needed.",
                    count=booking.children, rows=len(booking.child_age_ids),
                ))

    @api.constrains('global_discount')
    def _check_global_discount(self):
        for booking in self:
            if not 0.0 <= booking.global_discount <= 100.0:
                raise ValidationError(self.env._(
                    "The global discount must be between 0 and 100 percent."
                ))

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                prop = self.env['hotel.property'].browse(vals.get('property_id'))
                prefix = (prop.code or 'HB') if prop else 'HB'
                seq = self.env['ir.sequence'].next_by_code('hotel.booking') or '/'
                vals['name'] = f"{prefix}/{seq}"
            if not vals.get('access_token'):
                vals['access_token'] = uuid.uuid4().hex
            if not vals.get('deposit_percent'):
                prop = self.env['hotel.property'].browse(vals.get('property_id'))
                vals['deposit_percent'] = prop.deposit_percent if prop else 0.0
        return super().create(vals_list)

    def copy_data(self, default=None):
        default = dict(default or {})
        vals_list = super().copy_data(default)
        for vals in vals_list:
            vals['name'] = 'New'
            vals['access_token'] = uuid.uuid4().hex
        return vals_list

    @api.ondelete(at_uninstall=False)
    def _unlink_except_live(self):
        for booking in self:
            if booking.state not in ('draft', 'cancelled'):
                raise UserError(self.env._(
                    "%(name)s is %(state)s and cannot be deleted. Cancel it "
                    "instead, so the folio and invoices stay auditable.",
                    name=booking.name, state=booking.state,
                ))

    # ------------------------------------------------------------------
    # Availability guard
    # ------------------------------------------------------------------
    def _check_rooms_available(self):
        """Refuse to confirm a booking whose rooms are already sold.

        Called at confirm and check-in rather than on every write, because a
        draft is allowed to be speculative.
        """
        for booking in self:
            for line in booking.line_ids:
                if not line.room_id:
                    raise UserError(self.env._(
                        "Assign a room to the %(type)s line before confirming "
                        "%(name)s.",
                        type=line.room_type_id.name, name=booking.name,
                    ))
                occupied = self.env['hotel.room']._get_occupied_room_ids(
                    line.date_from, line.date_to, booking.property_id.id,
                )
                blocked = self.env['hotel.room']._get_blocked_room_ids(
                    line.date_from, line.date_to, booking.property_id.id,
                )
                # Ignore this booking's own hold on the room.
                own = self.env['hotel.booking.line'].search([
                    ('booking_id', '=', booking.id),
                    ('room_id', '=', line.room_id.id),
                ])
                if line.room_id.id in occupied and len(own) <= 1:
                    BookingLine = self.env['hotel.booking.line']
                    other = BookingLine.search(
                        BookingLine._live_hold_domain() & Domain([
                            ('room_id', '=', line.room_id.id),
                            ('booking_id', '!=', booking.id),
                            ('date_from', '<', line.date_to),
                            ('date_to', '>', line.date_from),
                        ]), limit=1,
                    )
                    if other:
                        raise UserError(self.env._(
                            "Room %(room)s is already held by %(ref)s from "
                            "%(start)s to %(end)s.",
                            room=line.room_id.name,
                            ref=other.booking_id.name,
                            start=other.date_from, end=other.date_to,
                        ))
                if line.room_id.id in blocked:
                    raise UserError(self.env._(
                        "Room %(room)s is blocked for part of that period.",
                        room=line.room_id.name,
                    ))

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------
    def action_request_deposit(self):
        """Move a draft to awaiting-deposit and raise the deposit invoice."""
        for booking in self:
            if booking.state != 'draft':
                raise UserError(self.env._(
                    "Only a draft booking can be sent for deposit."
                ))
            if not booking.line_ids:
                raise UserError(self.env._(
                    "Add at least one room before asking for a deposit."
                ))
        self._check_rooms_available()
        self.write({'state': 'pending_payment'})
        for booking in self:
            minutes = booking.property_id.booking_hold_minutes or 30
            booking.hold_expires_at = fields.Datetime.now() + timedelta(minutes=minutes)
            booking._ensure_folio()
            if booking.deposit_amount:
                booking._create_deposit_invoice()
            booking.message_post(body=self.env._(
                "Deposit requested. Rooms %(rooms)s are held until "
                "%(expires)s (%(minutes)s minutes) or until the deposit "
                "clears, whichever comes first.",
                rooms=booking.room_names or '-',
                expires=booking.hold_expires_at, minutes=minutes,
            ))
            booking._hotel_send_notification(
                'hold_created', booking.property_id,
                email_to=booking.guest_email, mobile_to=booking.guest_mobile,
            )
        return True

    def action_confirm(self):
        """Hold the rooms.

        The deposit is not forced here: a walk-in paying cash at the desk and a
        corporate account on credit both legitimately confirm without an online
        advance. The website path goes through ``action_request_deposit`` and is
        confirmed by the payment callback.
        """
        for booking in self:
            if booking.state not in ('draft', 'pending_payment'):
                raise UserError(self.env._(
                    "%(name)s cannot be confirmed from %(state)s.",
                    name=booking.name, state=booking.state,
                ))
            if not booking.line_ids:
                raise UserError(self.env._(
                    "Add at least one room before confirming."
                ))
        self._check_rooms_available()
        self.write({'state': 'confirmed', 'hold_expires_at': False})
        for booking in self:
            booking._ensure_folio()
            booking._generate_entitlements()
            booking._sync_room_status()
            booking.message_post(body=self.env._(
                "Confirmed. Rooms %(rooms)s held from %(start)s to %(end)s.",
                rooms=booking.room_names or '-',
                start=booking.arrival_date, end=booking.departure_date,
            ))
            booking._hotel_send_notification(
                'booking_confirmed', booking.property_id,
                email_to=booking.guest_email, mobile_to=booking.guest_mobile,
            )
        return True

    def action_check_in(self):
        for booking in self:
            if booking.state != 'confirmed':
                raise UserError(self.env._(
                    "%(name)s must be confirmed before check-in.",
                    name=booking.name,
                ))
            not_ready = booking.line_ids.room_id.filtered(
                lambda r: r.status in ('dirty', 'cleaning', 'out_of_order')
            )
            if not_ready:
                raise UserError(self.env._(
                    "These rooms are not ready yet: %(rooms)s. Have "
                    "housekeeping release them, or mark them ready manually.",
                    rooms=", ".join(not_ready.mapped('name')),
                ))
        self._check_rooms_available()
        now = fields.Datetime.now()
        self.write({'state': 'checked_in', 'actual_checkin': now})
        for booking in self:
            booking._ensure_folio()
            booking._generate_entitlements()
            booking._post_room_charges()
            booking._sync_room_status()
            # A guest walking around the property with a room key needs a
            # real contact to exist before they ever reach a till: charging
            # anything to their room (restaurant, laundry) uses a pay-later
            # payment method, and Odoo's POS refuses to validate one of
            # those without a customer on the order. Without this, a guest
            # who never triggered a deposit invoice (paid cash, corporate
            # booking skipped) would leave the front desk with no partner
            # record at all, and the first till to try charging their room
            # would be stuck.
            booking._get_invoice_partner()
        return True

    def action_check_out(self):
        """Open the checkout wizard, which is where the money is settled."""
        self.ensure_one()
        if self.state != 'checked_in':
            raise UserError(self.env._(
                "%(name)s is not checked in.", name=self.name,
            ))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Check Out"),
            'res_model': 'hotel.check.out',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_booking_id': self.id},
        }

    def _do_check_out(self, checkout_time=None):
        """Perform the checkout itself. Called by the wizard."""
        now = checkout_time or fields.Datetime.now()
        for booking in self:
            if booking.state != 'checked_in':
                raise UserError(self.env._(
                    "%(name)s is not checked in.", name=booking.name,
                ))
            booking.actual_checkout = now
            booking._apply_late_checkout()
            booking.state = 'checked_out'
            # The room is dirty until housekeeping says otherwise.
            for room in booking.line_ids.room_id:
                room.status = 'dirty'
                room.current_booking_id = False
            if not self.env.context.get('hotel_skip_housekeeping'):
                booking._open_housekeeping_tasks()
            booking._expire_entitlements()
        return True

    def action_no_show(self):
        for booking in self:
            if booking.state != 'confirmed':
                raise UserError(self.env._(
                    "Only a confirmed booking can be marked as a no show."
                ))
        self.write({'state': 'no_show'})
        for booking in self:
            booking._release_room_status()
            booking._expire_entitlements()
        return True

    def action_request_cancellation(self, reason=None, by='hotel'):
        """Record a cancellation request without deciding the refund.

        The refund is a judgement call the hotel makes on the phone, so the
        request parks here and a human resolves it through the cancel wizard.
        """
        for booking in self:
            if booking.state in ('cancelled', 'checked_out', 'done'):
                raise UserError(self.env._(
                    "%(name)s can no longer be cancelled.", name=booking.name,
                ))
        self.write({
            'state': 'cancel_requested',
            'cancel_reason': reason,
            'cancel_requested_on': fields.Datetime.now(),
            'cancel_requested_by': by,
        })
        for booking in self:
            booking.message_post(body=self.env._(
                "Cancellation requested by the %(who)s. Reason: %(reason)s",
                who=by, reason=reason or self.env._("not given"),
            ))
            booking.activity_schedule(
                'mail.mail_activity_data_todo',
                summary=self.env._("Review cancellation and decide the refund"),
                user_id=booking.user_id.id or self.env.uid,
            )
        return True

    def action_open_cancel_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Cancel Booking"),
            'res_model': 'hotel.booking.cancel',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_booking_id': self.id},
        }

    def action_reset_to_draft(self):
        for booking in self:
            if booking.state not in ('cancelled', 'no_show', 'pending_payment'):
                raise UserError(self.env._(
                    "%(name)s cannot go back to draft from %(state)s.",
                    name=booking.name, state=booking.state,
                ))
        self.write({'state': 'draft'})
        for booking in self:
            booking._release_room_status()
        return True

    # ------------------------------------------------------------------
    # Room status
    # ------------------------------------------------------------------
    def _sync_room_status(self):
        """Reflect the booking state onto its rooms.

        For a checked-in guest the room the guest is actually in is the one
        whose line covers today. Early check-ins are legitimate and common, so
        when no line covers today the first line's room is used rather than
        leaving a room reading "ready" while somebody is asleep in it.
        """
        today = fields.Date.context_today(self)
        for booking in self:
            if booking.state == 'checked_in':
                current = booking.line_ids.filtered(
                    lambda l: l.room_id and l.date_from <= today < l.date_to
                )
                if not current:
                    current = booking.line_ids.filtered('room_id')[:1]
                for line in current:
                    line.room_id.status = 'occupied'
                    line.room_id.current_booking_id = booking.id
                continue

            if booking.state == 'confirmed':
                for line in booking.line_ids:
                    if line.room_id and line.room_id.status in ('available', 'ready'):
                        line.room_id.status = 'reserved'

    def _release_room_status(self):
        for booking in self:
            for room in booking.line_ids.room_id:
                if room.current_booking_id == booking:
                    room.current_booking_id = False
                if room.status == 'reserved':
                    room.status = 'available'

    def _open_housekeeping_tasks(self):
        Task = self.env['hotel.housekeeping.task']
        for booking in self:
            for room in booking.line_ids.room_id:
                Task.create({
                    'room_id': room.id,
                    'task_type': 'checkout_clean',
                    'booking_id': booking.id,
                })

    # ------------------------------------------------------------------
    # Folio, charges, entitlements
    # ------------------------------------------------------------------
    def _ensure_folio(self):
        Folio = self.env['hotel.folio']
        for booking in self:
            if not booking.folio_id:
                booking.folio_id = Folio.create({
                    'booking_id': booking.id,
                    'partner_id': (
                        booking.corporate_partner_id.id or booking.partner_id.id
                    ),
                })
        return self.mapped('folio_id')

    def _post_room_charges(self):
        """Write the nightly room charges onto the folio, once."""
        for booking in self:
            folio = booking._ensure_folio()
            existing = folio.line_ids.filtered(lambda l: l.charge_type == 'room')
            if existing:
                continue
            booking.line_ids._post_to_folio(folio)

    def _generate_entitlements(self):
        """(Re)build the entitlement rows implied by the booked packages."""
        self.env['hotel.entitlement'].generate_for_bookings(self)

    def _expire_entitlements(self):
        self.entitlement_ids.filtered(
            lambda e: e.state in ('available', 'partially_used')
        ).write({'state': 'expired'})

    def _entitlement_vals(self):
        """Expand the booked packages into entitlement rows.

        Walks each room line, each inclusion on its package, and each date the
        inclusion's day rule grants. Where the guest roster is filled in, rows
        are cut per person so the door list carries names; where it is not, one
        room-level row carries the head count instead. Both shapes are useful:
        a small hotel never types the roster, a corporate group always does.
        """
        self.ensure_one()
        vals = []
        for line in self.line_ids:
            package = line.package_id
            if not package:
                continue

            # Guests already assigned to this room, if anyone bothered.
            line_guests = self.guest_ids.filtered(
                lambda g, l=line: g.booking_line_id == l
                or (l.room_id and g.room_id == l.room_id)
            )

            for pkg_line in package.line_ids:
                dates = pkg_line.applicable_dates(line.date_from, line.date_to)
                if not dates:
                    continue

                # 'per_stay' and 'once' grant one row for the whole stay.
                if pkg_line.day_rule == 'once' or pkg_line.qty_basis == 'per_stay':
                    dates = dates[:1]

                per_person = pkg_line.qty_basis in (
                    'per_person', 'per_adult', 'per_child',
                )

                for service_date in dates:
                    if per_person and line_guests:
                        for guest in self._guests_for_basis(
                            line_guests, pkg_line.qty_basis,
                        ):
                            vals.append(self._one_entitlement_vals(
                                line, pkg_line, service_date,
                                guest=guest, quantity=pkg_line.quantity,
                            ))
                    else:
                        quantity = pkg_line.entitlement_quantity(
                            line.adults, line.children, line.nights,
                        )
                        if quantity <= 0:
                            continue
                        vals.append(self._one_entitlement_vals(
                            line, pkg_line, service_date,
                            guest=None, quantity=quantity,
                        ))
        return vals

    @staticmethod
    def _guests_for_basis(guests, basis):
        if basis == 'per_adult':
            return guests.filtered(lambda g: not g.is_child)
        if basis == 'per_child':
            return guests.filtered(lambda g: g.is_child)
        return guests

    def _one_entitlement_vals(self, line, pkg_line, service_date,
                              guest=None, quantity=1.0):
        self.ensure_one()
        return {
            'booking_id': self.id,
            'booking_line_id': line.id,
            'guest_id': guest.id if guest else False,
            'room_id': (guest.room_id.id if guest and guest.room_id
                        else line.room_id.id),
            'product_id': pkg_line.product_id.id,
            'name': pkg_line.name or pkg_line.product_id.display_name,
            'service_date': service_date,
            'qty_allowed': quantity,
            'discount_percent': pkg_line.discount_percent,
            'free_hours': pkg_line.free_hours,
            'source_package_line_id': pkg_line.id,
            'note': pkg_line.note,
        }

    # ------------------------------------------------------------------
    # Late checkout
    # ------------------------------------------------------------------
    def _apply_late_checkout(self):
        """Bill an overstay past the grace period.

        Guests are routinely told to "wait a moment" at checkout and then handed
        one bill with the overstay and the laundry on it. Both are folio lines,
        so that bill is just the folio.
        """
        for booking in self:
            prop = booking.property_id
            if prop.late_checkout_mode == 'none' or booking.late_checkout_charged:
                continue
            if not booking.actual_checkout or not booking.departure:
                continue

            due = booking._with_time(booking.departure, prop.checkout_time)
            overstay_hours = (booking.actual_checkout - due).total_seconds() / 3600.0
            billable = overstay_hours - (prop.late_checkout_grace_hours or 0.0)
            if billable <= 0:
                continue

            nightly = (
                sum(booking.line_ids.mapped('amount_room'))
                / max(booking.nights, 1)
                / max(len(booking.line_ids), 1)
            )
            rooms = max(len(booking.line_ids), 1)

            if prop.late_checkout_mode == 'hourly':
                units = -(-billable // 1)  # ceil
                price = prop.late_checkout_rate
                label = self.env._(
                    "Late checkout: %(h)s hour(s) past %(grace)s h grace",
                    h=int(units), grace=prop.late_checkout_grace_hours,
                )
            elif prop.late_checkout_mode == 'half_day':
                if billable <= prop.late_checkout_half_day_hours:
                    units = 1
                    price = nightly * prop.late_checkout_half_day_factor
                    label = self.env._("Late checkout: half day")
                else:
                    units = 1
                    price = nightly
                    label = self.env._("Late checkout: full day")
            else:  # full_day
                units = 1
                price = nightly
                label = self.env._("Late checkout: full extra night")

            product = prop.late_checkout_product_id
            if not product:
                raise UserError(self.env._(
                    "A late checkout charge is due on %(name)s but no late "
                    "checkout product is configured on %(prop)s.",
                    name=booking.name, prop=prop.name,
                ))

            folio = booking._ensure_folio()
            self.env['hotel.folio.line'].create({
                'folio_id': folio.id,
                'product_id': product.id,
                'name': label,
                'quantity': units * rooms,
                'price_unit': price,
                'charge_type': 'late_checkout',
                'charge_date': fields.Date.context_today(booking),
                'room_id': booking.line_ids[:1].room_id.id or False,
                'source_model': booking._name,
                'source_id': booking.id,
            })
            booking.late_checkout_charged = True
            booking.message_post(body=self.env._(
                "Late checkout charged: %(label)s.", label=label,
            ))

    # ------------------------------------------------------------------
    # Invoicing
    # ------------------------------------------------------------------
    def _create_deposit_invoice(self):
        """Invoice the advance needed to hold the room."""
        self.ensure_one()
        prop = self.property_id
        product = prop.deposit_product_id
        if not product:
            raise UserError(self.env._(
                "Configure a deposit product on %(prop)s before asking for an "
                "advance.", prop=prop.name,
            ))
        partner = self._get_invoice_partner()
        move = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': partner.id,
            'invoice_origin': self.name,
            'invoice_date': fields.Date.context_today(self),
            # The property may quote in a currency the company does not use;
            # Odoo converts on posting.
            'currency_id': self.currency_id.id,
            'invoice_line_ids': [(0, 0, {
                'product_id': product.id,
                'name': self.env._(
                    "Deposit (%(pct)s%%) for booking %(ref)s -- room(s) "
                    "%(rooms)s, %(start)s to %(end)s",
                    pct=int(self.deposit_percent), ref=self.name,
                    rooms=self.room_names or self.env._("not yet assigned"),
                    start=self.arrival_date, end=self.departure_date,
                ),
                'quantity': 1.0,
                'price_unit': self.deposit_amount,
                # No taxes. The deposit is a percentage of amount_total, which
                # is already tax-inclusive, so taxing it again would charge the
                # guest tax twice on the same money. The tax is accounted for
                # in full on the final invoice.
                'tax_ids': [(5, 0, 0)],
            })],
        })
        self.invoice_ids = [(4, move.id)]
        return move

    def _get_invoice_partner(self):
        """Who the invoice goes to.

        A corporate booking bills the company; otherwise the named payer; and
        failing both, a contact is created from the guest details so a phone
        booking taken in thirty seconds still produces a valid invoice.
        """
        self.ensure_one()
        if self.corporate_partner_id:
            return self.corporate_partner_id
        if self.partner_id:
            return self.partner_id
        partner = self.env['res.partner'].create({
            'name': self.guest_name,
            'phone': self.guest_mobile,
            'email': self.guest_email,
            'street': self.guest_address,
            'city': self.guest_city,
            'zip': self.guest_zip,
            'country_id': self.guest_country_id.id or False,
        })
        self.partner_id = partner
        return partner

    def action_create_final_invoice(self):
        """Sweep every unbilled folio charge into one invoice."""
        moves = self.env['account.move']
        for booking in self:
            folio = booking._ensure_folio()
            move = folio.action_create_invoice()
            if move:
                moves |= move
        return moves

    def action_view_invoices(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Invoices"),
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.invoice_ids.ids)],
        }

    def _kit_item_display_qty(self, item, line):
        """The room amenities slip's own printed quantity for one kit item.

        Kept as a Python method rather than arithmetic inline in the QWeb
        template: report expressions run through a restricted evaluator, and
        the scaling decision (whether, and by how much) is exactly the kind
        of thing worth a docstring and a unit test rather than a one-liner
        nobody can safely change.
        """
        self.ensure_one()
        if item.item_type != 'consumable' or not self.property_id.kit_scale_with_guests:
            return item.quantity
        base = line.room_type_id.base_adults or 1
        guests = (line.adults or 0) + (line.children or 0)
        if guests <= base:
            return item.quantity
        return item.quantity * guests / base

    def _charge_type_groups(self):
        """Folio charges grouped by department, for the checkout settlement
        report — a guest disputing "restaurant 4,500" wants that number on
        its own line, not buried in an undifferentiated list.
        """
        self.ensure_one()
        folio = self.folio_id
        lines = folio.line_ids if folio else self.env['hotel.folio.line']
        selection = dict(lines._fields['charge_type'].selection)
        groups = []
        for key in selection:
            group_lines = lines.filtered(lambda l, k=key: l.charge_type == k)
            if group_lines:
                groups.append({
                    'label': selection[key],
                    'lines': group_lines,
                    'subtotal': sum(group_lines.mapped('price_total')),
                })
        return groups

    def _checkout_settlement_payments(self):
        """Split what was already paid from what settled at checkout.

        The split is by which invoice a payment actually reconciled
        against — the deposit invoice versus the folio's own final
        invoice(s) — not by comparing timestamps, which would get the
        answer wrong for a walk-in whose deposit and final bill are both
        paid within the same minute at the desk.
        """
        self.ensure_one()
        final_invoices = self.folio_id.invoice_ids if self.folio_id \
            else self.env['account.move']
        deposit_invoices = self.invoice_ids - final_invoices
        return {
            'deposit_payments': deposit_invoices.matched_payment_ids.sorted('date'),
            'final_payments': final_invoices.matched_payment_ids.sorted('date'),
        }

    def action_view_folio(self):
        self.ensure_one()
        folio = self._ensure_folio()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Guest Bill"),
            'res_model': 'hotel.folio',
            'res_id': folio.id,
            'view_mode': 'form',
        }

    # ------------------------------------------------------------------
    # Website helpers
    # ------------------------------------------------------------------
    def _get_payment_link_values(self):
        """Values for the generic ``/payment/pay`` route."""
        self.ensure_one()
        return {
            'reference': self.name,
            'amount': self.deposit_amount or self.amount_total,
            'currency_id': self.currency_id.id,
            'partner_id': self._get_invoice_partner().id,
            'company_id': self.company_id.id,
        }

    @api.model
    def _find_for_guest(self, reference, contact):
        """Locate a booking from the details a guest can be expected to know.

        Used by the public cancellation page. Matching on the reference *and* a
        contact detail keeps a guessed reference from exposing someone else's
        reservation.
        """
        if not reference or not contact:
            return self.browse()
        contact = contact.strip()
        return self.sudo().search([
            ('name', '=', reference.strip()),
            '|', ('guest_mobile', '=', contact), ('guest_email', '=ilike', contact),
        ], limit=1)

    # ------------------------------------------------------------------
    # Cron
    # ------------------------------------------------------------------
    @api.model
    def _cron_expire_stale_holds(self):
        """Release and archive a booking whose deposit hold ran out.

        The room stopped being held for this booking (see
        hotel.booking.line._live_hold_domain) the instant hold_expires_at
        passed, whether or not this cron has run yet -- this only catches
        the booking record itself up to that reality: cancel it, release
        any room-status hold, and archive it so it stops cluttering the
        ordinary booking list while still being visible (Filters > Archived)
        as a real log of what was requested and when.
        """
        stale = self.search([
            ('state', '=', 'pending_payment'),
            ('hold_expires_at', '!=', False),
            ('hold_expires_at', '<', fields.Datetime.now()),
        ])
        for booking in stale:
            booking._expire_hold()
        return True

    def _expire_hold(self):
        """Cancel and archive one booking whose deposit hold has expired."""
        self.ensure_one()
        unpaid = self.invoice_ids.filtered(lambda m: m.state == 'draft')
        if unpaid:
            unpaid.button_cancel()
        minutes = self.property_id.booking_hold_minutes or 30
        self.message_post(body=self.env._(
            "Deposit hold expired after %(minutes)s minutes with no payment. "
            "Rooms %(rooms)s released and this booking archived.",
            minutes=minutes, rooms=self.room_names or '-',
        ))
        self.write({
            'state': 'cancelled',
            'hold_expired': True,
            'hold_expires_at': False,
            'cancel_reason': self.env._(
                "Automatically cancelled: the %(minutes)s-minute deposit "
                "hold expired before payment was received.", minutes=minutes,
            ),
            'cancelled_on': fields.Datetime.now(),
        })
        self._release_room_status()
        self._expire_entitlements()
        self.active = False

    @api.model
    def _cron_flag_no_shows(self):
        """Flag confirmed bookings whose arrival day has passed."""
        cutoff = fields.Date.context_today(self)
        stale = self.search([
            ('state', '=', 'confirmed'),
            ('arrival_date', '<', cutoff),
        ])
        for booking in stale:
            booking.activity_schedule(
                'mail.mail_activity_data_todo',
                summary=self.env._("Guest did not arrive. Confirm no show?"),
                user_id=booking.user_id.id or self.env.uid,
            )
        return True

    # ------------------------------------------------------------------
    # POS
    # ------------------------------------------------------------------
    @api.model
    def _load_pos_data_domain(self, data):
        config = data['pos.config']
        if not config.hotel_property_id:
            return [('id', '=', False)]
        return [
            ('property_id', '=', config.hotel_property_id.id),
            ('state', '=', 'checked_in'),
        ]

    @api.model
    def _load_pos_data_fields(self, config):
        # Every relational field listed here must point at a model the POS
        # also loads, or the client cannot resolve the relation and dies with
        # "Cannot read properties of undefined (reading 'map')" while building
        # its data graph. folio_id is deliberately absent: hotel.folio is not
        # shipped to the till, and it is not needed there — charging to the
        # room is resolved server side when the order is saved.
        return [
            'name', 'guest_name', 'guest_mobile', 'partner_id', 'state',
            'arrival', 'departure', 'room_ids', 'room_names',
            'adults', 'children', 'property_id', 'balance_due',
        ]


class HotelBookingChild(models.Model):
    """One child on a booking, with the age that decides the charge."""

    _name = 'hotel.booking.child'
    _description = 'Booking Child'
    _order = 'booking_id, id'

    booking_id = fields.Many2one(
        'hotel.booking', required=True, index=True, ondelete='cascade',
    )
    name = fields.Char(string='Child Name')
    age = fields.Integer(required=True, default=0)
    policy_id = fields.Many2one(
        'hotel.child.policy', compute='_compute_policy', store=True,
        string='Policy Band',
    )
    charge_note = fields.Char(compute='_compute_policy', store=True)

    _age_valid = models.Constraint(
        'CHECK (age >= 0 AND age < 25)',
        'A child age must be between 0 and 24.',
    )

    @api.depends('age', 'booking_id.property_id')
    def _compute_policy(self):
        Policy = self.env['hotel.child.policy']
        for child in self:
            prop = child.booking_id.property_id
            policy = Policy.resolve_for_age(prop.id, child.age) if prop else Policy
            child.policy_id = policy
            if not policy:
                child.charge_note = self.env._(
                    "No policy band covers age %(age)s", age=child.age,
                )
            elif policy.charge_mode == 'free':
                child.charge_note = self.env._("No charge")
            elif policy.charge_mode == 'as_adult':
                child.charge_note = self.env._("Charged as an adult")
            else:
                child.charge_note = policy.name
