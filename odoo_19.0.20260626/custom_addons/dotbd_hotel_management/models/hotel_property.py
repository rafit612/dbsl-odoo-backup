# -*- coding: utf-8 -*-
import logging

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


class HotelProperty(models.Model):
    """One hotel or resort.

    Kept as a first-class record rather than a set of company settings because
    a single operator commonly runs several properties under one brand and one
    company, with different check-in times, deposit rules and rate calendars.
    """

    _name = 'hotel.property'
    _description = 'Hotel Property'
    _inherit = ['mail.thread', 'pos.load.mixin', 'hotel.video.mixin']
    _order = 'sequence, name'

    name = fields.Char(required=True, tracking=True)
    code = fields.Char(
        required=True, tracking=True,
        help="Short code used as a prefix on booking and bill numbers.",
    )
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company', required=True, index=True,
        default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency', required=True,
        default=lambda self: self.env.company.currency_id,
        help="Currency this property quotes and bills in. Defaults to the "
             "company's. Set it differently for a resort that sells in a "
             "foreign currency; invoices still convert to the company currency "
             "the way any other Odoo document does.",
    )
    company_currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id', readonly=True,
        string='Company Currency',
    )
    is_foreign_currency = fields.Boolean(
        compute='_compute_is_foreign_currency',
        help="True when the property bills in something other than the "
             "company currency, which is worth knowing before reading a "
             "revenue report.",
    )
    partner_id = fields.Many2one(
        'res.partner', string='Address',
        help="Contact record holding the property address, phone and email. "
             "Used on reservation forms and invoices.",
    )
    image_1920 = fields.Image(string='Photo', max_width=1920, max_height=1920)

    # --- stay times -------------------------------------------------------
    # Stored as float hours (14.5 == 2:30 PM) to match Odoo's float_time widget.
    checkin_time = fields.Float(
        string='Check-in Time', default=14.0, required=True,
        help="Earliest time a guest may occupy the room, as a 24h clock value. "
             "2 PM is 14.0.",
    )
    checkout_time = fields.Float(
        string='Check-out Time', default=12.0, required=True,
        help="Time by which the room must be vacated. Noon is 12.0.",
    )

    # --- late checkout ----------------------------------------------------
    late_checkout_grace_hours = fields.Float(
        default=1.0,
        help="Free grace period after the check-out time before any late "
             "charge applies.",
    )
    late_checkout_mode = fields.Selection(
        [
            ('none', 'Never charge'),
            ('hourly', 'Per hour started'),
            ('half_day', 'Half day slabs'),
            ('full_day', 'Full extra night'),
        ],
        default='hourly', required=True,
        help="How an overstay past the grace period is billed.",
    )
    late_checkout_rate = fields.Float(
        string='Late Checkout Rate',
        help="Charge per hour for hourly mode. Half day and full day modes use "
             "a fraction of the room's nightly rate instead.",
    )
    late_checkout_half_day_factor = fields.Float(
        default=0.5,
        help="Fraction of the nightly rate charged for a half-day overstay.",
    )
    late_checkout_half_day_hours = fields.Float(
        default=6.0,
        help="Overstay beyond this many hours is billed as a full night rather "
             "than a half day.",
    )
    late_checkout_product_id = fields.Many2one(
        'product.product', string='Late Checkout Product',
        domain="[('type', '=', 'service')]",
    )

    # --- deposit ----------------------------------------------------------
    deposit_percent = fields.Float(
        string='Deposit %', default=50.0, required=True,
        help="Share of the total collected to hold a reservation. The balance "
             "is due on arrival. Packages may override this.",
    )
    deposit_product_id = fields.Many2one(
        'product.product', string='Deposit Product',
        domain="[('type', '=', 'service')]",
        help="Service product used on the deposit invoice line.",
    )
    booking_hold_minutes = fields.Integer(
        string='Deposit Hold (minutes)', default=30, required=True,
        help="How long a website booking waits in 'Awaiting deposit' before "
             "the room is released back to sale and the booking is "
             "automatically cancelled and archived. A room is only actually "
             "held from the moment the deposit is requested until this "
             "window runs out or the deposit clears, whichever comes first. "
             "This is also the window a guest who books by phone or "
             "WhatsApp instead of paying online has to actually call in "
             "and be confirmed.",
    )
    whatsapp_number = fields.Char(
        string='WhatsApp Number',
        help="Country code and digits only, no spaces or a leading '+' "
             "(e.g. 8801810025181). Shown on the booking confirmation page "
             "as a 'Message us on WhatsApp' button so a guest holding a "
             "room can confirm it by chat instead of paying online. Leave "
             "empty to hide that button.",
    )

    # --- guest notifications -----------------------------------------------
    # Two master switches plus one pair of switches per event, rather than
    # one flag per event only: "turn everything off" or "turn everything on"
    # has to be a single click, but a property that wants a confirmation
    # text without a payment-receipt text (say) still needs that finer
    # control. hotel.notification.mixin reads both together -- a per-event
    # switch does nothing while its channel's master switch is off.
    notify_email_enabled = fields.Boolean(
        string='Email Notifications', default=True,
        help="Master switch for every guest notification email this "
             "property sends. Off stops all of them regardless of the "
             "switches below.",
    )
    notify_sms_enabled = fields.Boolean(
        string='SMS Notifications', default=False,
        help="Master switch for every guest notification SMS this property "
             "sends. Off by default: SMS needs IAP credits or a configured "
             "gateway, so a fresh install should not start texting guests "
             "until that is set up. Off stops all of them regardless of "
             "the switches below.",
    )
    notify_hold_created_email = fields.Boolean(
        string='Room Held, Awaiting Confirmation (Email)', default=True,
        help="A website booking was just requested and its room held "
             "temporarily. Carries the pay-online link plus the property's "
             "phone and WhatsApp number so a guest who would rather call "
             "or message than pay online knows to, before the hold "
             "expires.",
    )
    notify_hold_created_sms = fields.Boolean(
        string='Room Held, Awaiting Confirmation (SMS)', default=True,
    )
    notify_booking_confirmed_email = fields.Boolean(
        string='Booking Confirmed (Email)', default=True,
        help="A room booking's rooms are actually held.",
    )
    notify_booking_confirmed_sms = fields.Boolean(
        string='Booking Confirmed (SMS)', default=True,
    )
    notify_payment_received_email = fields.Boolean(
        string='Payment Received (Email)', default=True,
        help="A deposit or balance payment cleared, with a link to the "
             "paid invoice.",
    )
    notify_payment_received_sms = fields.Boolean(
        string='Payment Received (SMS)', default=True,
    )
    notify_checkout_email = fields.Boolean(
        string='Checkout Complete (Email)', default=True,
        help="A guest checked out, with a link to the final settlement "
             "and its invoice.",
    )
    notify_checkout_sms = fields.Boolean(
        string='Checkout Complete (SMS)', default=True,
    )
    notify_spa_confirmed_email = fields.Boolean(
        string='Spa Booking Confirmed (Email)', default=True,
    )
    notify_spa_confirmed_sms = fields.Boolean(
        string='Spa Booking Confirmed (SMS)', default=True,
    )
    notify_activity_confirmed_email = fields.Boolean(
        string='Activity Ticket Confirmed (Email)', default=True,
    )
    notify_activity_confirmed_sms = fields.Boolean(
        string='Activity Ticket Confirmed (SMS)', default=True,
    )
    notify_vehicle_confirmed_email = fields.Boolean(
        string='Transport Request Confirmed (Email)', default=True,
    )
    notify_vehicle_confirmed_sms = fields.Boolean(
        string='Transport Request Confirmed (SMS)', default=True,
    )

    # --- policy text shown on the website and the reservation form --------
    cancellation_policy = fields.Html(
        help="Shown to the guest before they confirm, and printed on the "
             "reservation form.",
    )
    terms_and_conditions = fields.Html()
    child_free_age_limit = fields.Integer(
        default=5,
        help="Informational summary for the website. The billing rules live on "
             "the child policy bands.",
    )

    # --- room kit -----------------------------------------------------------
    kit_scale_with_guests = fields.Boolean(
        string='Scale Kit Quantities With Guest Count',
        help="A room booked for 4 guests gets consumable kit items (water, "
             "toiletries, tea) scaled up from the room type's base occupancy, "
             "not just the flat quantity on the kit template. Off by default: "
             "a two-bottle allowance is a deliberate choice on many "
             "properties, not an oversight to silently correct.",
    )

    # --- relations --------------------------------------------------------
    floor_ids = fields.One2many('hotel.floor', 'property_id', string='Floors')
    room_ids = fields.One2many('hotel.room', 'property_id', string='Rooms')
    room_type_ids = fields.One2many(
        'hotel.room.type', 'property_id', string='Room Types',
    )
    season_ids = fields.One2many('hotel.season', 'property_id', string='Seasons')
    package_ids = fields.One2many('hotel.package', 'property_id', string='Packages')
    venue_ids = fields.One2many('hotel.venue', 'property_id', string='Venues')
    pos_config_ids = fields.One2many(
        'pos.config', 'hotel_property_id', string='Point of Sale Shops',
    )

    # --- counts for the configuration screen ------------------------------
    room_count = fields.Integer(compute='_compute_counts')
    room_type_count = fields.Integer(compute='_compute_counts')
    available_room_count = fields.Integer(compute='_compute_counts')

    website_published = fields.Boolean(
        string='Published', default=True,
        help="Unpublish to take the whole property off the booking site while "
             "keeping it usable at the front desk.",
    )
    website_show_packages = fields.Boolean(
        string='Show Packages Online', default=True,
        help="Show the Packages page on the website. Individual packages "
             "can still be hidden one by one from their own record.",
    )
    website_sell_spa = fields.Boolean(
        string='Sell Spa Online', default=True,
        help="Show the spa menu on the website and let a visitor book and "
             "pay for a treatment online, guest or not. Individual "
             "treatments can still be hidden one by one from their own "
             "record.",
    )
    website_sell_activities = fields.Boolean(
        string='Sell Activities Online', default=True,
        help="Show rides, water park and activity tickets on the website "
             "and let a visitor buy and pay for them online, guest or not. "
             "Individual activities can still be hidden one by one from "
             "their own record.",
    )
    spa_service_ids = fields.One2many(
        'hotel.spa.service', 'property_id', string='Spa Services',
    )
    activity_ticket_type_ids = fields.One2many(
        'hotel.activity.ticket.type', 'property_id', string='Activities',
    )

    _code_unique = models.Constraint(
        'unique (company_id, code)',
        'Another property in this company already uses that code.',
    )

    # (charge department, shop name suffix, apply entitlements) -- the same
    # four outlets the demo property gets in demo/hotel_demo.xml, so a real
    # property ends up looking like the demo one instead of a single
    # unlabelled generic till. Laundry gets no entitlements because a
    # complimentary wash is not a package inclusion the way a spa treatment
    # or an activity commonly is.
    _POS_DEPARTMENT_TEMPLATES = [
        ('restaurant', "Restaurant & Bar", True),
        ('laundry', "Laundry", False),
        ('spa', "Spa & Wellness", True),
        ('activity', "Activities & Tickets", True),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        properties = super().create(vals_list)
        properties._ensure_default_pos_configs()
        return properties

    @api.model
    def _ensure_default_pos_configs_for_all(self):
        """Backfill entry point, called on every module install *and*
        upgrade by data/hotel_pos_config_ensure_data.xml (a plain, non-
        noupdate data file -- unlike demo data, those re-run their
        <function> calls on every ``-u``). Needed because ``create()``
        only ever provisions the property it just created: a property
        made before this existed, or one that only got the old single
        generic "Front Desk" till from an earlier version of this method,
        would otherwise never be caught up.
        """
        self.search([])._ensure_default_pos_configs()

    @api.model
    def _ensure_bootstrap_property(self):
        """Called once by ``post_init_hook`` right after a fresh install
        finishes -- which is after demo data, if any was requested, has
        already loaded. If the database still has zero properties at that
        point (no demo data, and nobody has made one yet), create one
        starter property so Point of Sale has real, named shops the moment
        it is opened, instead of the "Choose your store" onboarding screen.
        Deliberately does nothing on a module *upgrade*: by then whoever
        installed it has had the chance to make (or delete) their own
        properties, and inventing one behind their back would be more
        surprising than helpful.
        """
        if self.search_count([], limit=1):
            return
        self.create({
            'name': self.env._("My Property"),
            'code': 'MAIN',
            'company_id': self.env.company.id,
        })

    def _is_unused_bootstrap(self):
        """True when this is exactly the starter property
        ``_ensure_bootstrap_property`` creates, still untouched: right
        code and name, no rooms, no bookings, and every shop it owns has
        never taken a session or an order. Used by the demo-data wizard to
        remove it rather than leave an empty duplicate sitting next to the
        property demo data is about to add -- a rename or any real use
        (a room, a booking, an opened till) takes it out of scope, so this
        never touches anything the admin actually started using.
        """
        self.ensure_one()
        if self.code != 'MAIN' or self.name != self.env._("My Property"):
            return False
        if self.room_ids or self.room_type_ids or self.floor_ids:
            return False
        if self.env['hotel.booking'].search_count(
            [('property_id', '=', self.id)], limit=1,
        ):
            return False
        for config in self.pos_config_ids:
            if self.env['pos.session'].search_count(
                [('config_id', '=', config.id)], limit=1,
            ):
                return False
            if self.env['pos.order'].search_count(
                [('config_id', '=', config.id)], limit=1,
            ):
                return False
        return True

    @api.model
    def _unlink_unused_bootstrap_properties(self):
        """Called by the demo-data wizard right before it loads demo data:
        a database that installed this module without demo (the common
        case -- see _ensure_bootstrap_property) already has the starter
        property. Loading demo data on top would otherwise leave that
        empty property sitting next to the populated demo one, which reads
        as "demo data didn't load" to whoever opens the dashboard and
        lands on the empty property by default.
        """
        unused = self.search([]).filtered(lambda p: p._is_unused_bootstrap())
        if not unused:
            return
        unused.pos_config_ids.unlink()
        unused.unlink()

    @api.model
    def _cleanup_stray_bootstrap_property(self):
        """Retroactive counterpart to _unlink_unused_bootstrap_properties,
        called from the same recurring cron as
        _ensure_default_pos_configs_for_all. That method only fires the
        moment the demo-data wizard actually runs, which does nothing for
        a database that had already loaded demo data before this cleanup
        existed -- the wizard refuses to run a second time once its own
        marker record is present, so the stray starter property it left
        behind would otherwise never get cleared. Gated on that same
        marker: without it, this would delete a real admin's still-empty,
        legitimately in-progress starter property instead of a leftover.
        """
        if not self.env.ref(
            'dotbd_hotel_management.demo_property', raise_if_not_found=False,
        ):
            return
        self._unlink_unused_bootstrap_properties()

    def _ensure_default_pos_configs(self):
        """Give each property the same four department tills the demo
        property has, with no setup.

        A pos.config cannot usefully exist before its property does --
        `hotel_property_id` is what switches on every hotel-aware behaviour
        it has -- so this is the earliest point a shop can be created
        automatically instead of asking whoever installs the module to go
        find Point of Sale > Configuration and build four of them by hand.
        Idempotent by design: only the departments a property is still
        missing get created, so calling this again (module upgrade, or a
        property that already has some of its tills) never duplicates one.
        Every hotel flag on pos.config already defaults to the useful
        setting (see models/pos_config.py); "Charge to Room" is added
        explicitly because pos.config's own default payment-method logic
        has no way to know that one exists.

        Skipped while demo data is loading (``install_demo`` in context --
        set by Odoo's own loader for a fresh install, and by this module's
        own "Load Demo Data" wizard for a retrofit): the demo property
        already gets its four tills from demo/hotel_demo.xml itself.

        A shop it fails to create (most likely: pos.config's own default
        payment-method logic needs a bank journal, and the company has no
        Chart of Accounts installed yet -- easy to hit right after a bare
        module install, before Accounting's setup wizard has run) is logged
        and skipped rather than left to crash the whole install or upgrade:
        it stays missing from ``existing_departments`` next time, so this
        method -- called again by the next module upgrade -- fills it in
        once the company can actually support it.
        """
        if self.env.context.get('install_demo'):
            return
        PosConfig = self.env['pos.config']
        charge_to_room = self.env.ref(
            'dotbd_hotel_management.pos_payment_method_charge_to_room',
            raise_if_not_found=False,
        )
        for prop in self:
            existing_departments = set(PosConfig.search([
                ('hotel_property_id', '=', prop.id),
            ]).mapped('hotel_charge_department'))
            for department, label, apply_entitlements in self._POS_DEPARTMENT_TEMPLATES:
                if department in existing_departments:
                    continue
                try:
                    with self.env.cr.savepoint():
                        config = PosConfig.create({
                            'name': self.env._(
                                "%(property)s - %(label)s", property=prop.name, label=label,
                            ),
                            'company_id': prop.company_id.id,
                            'hotel_property_id': prop.id,
                            'hotel_charge_department': department,
                            'hotel_apply_entitlements': apply_entitlements,
                        })
                except UserError:
                    _logger.warning(
                        "Could not create the %s shop for property %s (%s) -- "
                        "will retry on the next module upgrade.",
                        label, prop.name, prop.id, exc_info=True,
                    )
                    continue
                if charge_to_room and charge_to_room not in config.payment_method_ids:
                    config.write({
                        'payment_method_ids': [(4, charge_to_room.id)],
                    })

    @api.depends('room_ids', 'room_ids.status', 'room_type_ids')
    def _compute_counts(self):
        # One grouped read instead of a query per property.
        grouped = self.env['hotel.room']._read_group(
            [('property_id', 'in', self.ids)],
            groupby=['property_id', 'status'],
            aggregates=['__count'],
        )
        totals = {}
        available = {}
        for prop, status, count in grouped:
            totals[prop.id] = totals.get(prop.id, 0) + count
            if status in ('available', 'ready'):
                available[prop.id] = available.get(prop.id, 0) + count
        type_counts = dict(self.env['hotel.room.type']._read_group(
            [('property_id', 'in', self.ids)],
            groupby=['property_id'],
            aggregates=['__count'],
        ))
        for prop in self:
            prop.room_count = totals.get(prop.id, 0)
            prop.available_room_count = available.get(prop.id, 0)
            prop.room_type_count = type_counts.get(prop, 0)

    @api.depends('currency_id', 'company_id.currency_id')
    def _compute_is_foreign_currency(self):
        for prop in self:
            prop.is_foreign_currency = (
                prop.currency_id != prop.company_id.currency_id
            )

    @api.constrains('checkin_time', 'checkout_time')
    def _check_times(self):
        for prop in self:
            for value, label in ((prop.checkin_time, 'Check-in'),
                                 (prop.checkout_time, 'Check-out')):
                if not 0.0 <= value < 24.0:
                    raise ValidationError(self.env._(
                        "%(label)s time must be a 24-hour clock value between "
                        "0.0 and 23.99.", label=label,
                    ))

    @api.constrains('deposit_percent')
    def _check_deposit_percent(self):
        for prop in self:
            if not 0.0 <= prop.deposit_percent <= 100.0:
                raise ValidationError(self.env._(
                    "The deposit percentage must be between 0 and 100."
                ))

    @api.constrains('booking_hold_minutes')
    def _check_booking_hold_minutes(self):
        for prop in self:
            if prop.booking_hold_minutes <= 0:
                raise ValidationError(self.env._(
                    "The deposit hold must be at least 1 minute."
                ))

    @api.constrains('whatsapp_number')
    def _check_whatsapp_number(self):
        for prop in self:
            if prop.whatsapp_number and not prop.whatsapp_number.isdigit():
                raise ValidationError(self.env._(
                    "The WhatsApp number must be digits only (country code "
                    "first), with no spaces, dashes or a leading '+'."
                ))

    # ------------------------------------------------------------------
    # POS
    # ------------------------------------------------------------------
    @api.model
    def _load_pos_data_domain(self, data):
        config = data['pos.config']
        if not config.hotel_property_id:
            return [('id', '=', False)]
        return [('id', '=', config.hotel_property_id.id)]

    @api.model
    def _load_pos_data_fields(self, config):
        return [
            'name', 'code', 'checkin_time', 'checkout_time',
            'currency_id', 'company_id',
        ]

    def action_view_rooms(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Rooms"),
            'res_model': 'hotel.room',
            'view_mode': 'list,form',
            'domain': [('property_id', '=', self.id)],
            'context': {'default_property_id': self.id},
        }
