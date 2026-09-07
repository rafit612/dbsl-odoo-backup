# -*- coding: utf-8 -*-
from datetime import date, datetime, timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import HttpCase, tagged

from odoo.addons.point_of_sale.tests.test_frontend import (
    TestPointOfSaleHttpCommon,
)


@tagged('post_install', '-at_install')
class TestHotelWebsiteTour(HttpCase):
    """Drives the public booking funnel in a real browser.

    These pages cannot be trusted on an HTTP 200 alone. A ``t-esc`` that
    renders nothing, a JavaScript expression in a QWeb attribute, or an
    interaction that never binds all leave the markup structurally correct and
    the content wrong or missing. The tour asserts on the actual figures.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Product = cls.env['product.product']
        room_product = Product.create({
            'name': 'Tour Room Product', 'type': 'service',
            'list_price': 10000.0, 'taxes_id': [(5, 0, 0)],
        })
        deposit_product = Product.create({
            'name': 'Tour Deposit', 'type': 'service', 'taxes_id': [(5, 0, 0)],
        })
        extra_adult = Product.create({
            'name': 'Tour Extra Adult', 'type': 'service',
            'list_price': 2500.0, 'taxes_id': [(5, 0, 0)],
        })

        cls.property = cls.env['hotel.property'].create({
            'name': 'Test Tour Resort',
            'code': 'TTR',
            'deposit_percent': 50.0,
            'deposit_product_id': deposit_product.id,
            'checkin_time': 14.0,
            'checkout_time': 12.0,
            'website_published': True,
        })
        cls.floor = cls.env['hotel.floor'].create({
            'name': 'Tour Floor', 'number': 9, 'property_id': cls.property.id,
        })
        cls.room_type = cls.env['hotel.room.type'].create({
            'name': 'Tour Sea View',
            'code': 'TSVW',
            'property_id': cls.property.id,
            'product_id': room_product.id,
            'rack_rate': 10000.0,
            'base_adults': 2,
            'max_adults': 3,
            'max_children': 2,
            'extra_adult_price': 2500.0,
            'extra_adult_product_id': extra_adult.id,
            'website_published': True,
        })
        cls.env['hotel.room'].create([
            {
                'name': f'90{i}',
                'property_id': cls.property.id,
                'floor_id': cls.floor.id,
                'room_type_id': cls.room_type.id,
            }
            for i in (1, 2, 3)
        ])

        # 2 January 2099 is a Friday, 3 January a Saturday: the tour books
        # 2 -> 4, so the two nights land on a Friday and a Saturday.
        # Two plans priced so the tour can assert 6,000 then 5,000.
        cls.env['hotel.rate.plan'].create([
            {
                'name': 'Tour first night',
                'note': 'Tour Offer',
                'property_id': cls.property.id,
                'room_type_id': cls.room_type.id,
                'pricing_mode': 'fixed',
                'price': 6000.0,
                'priority': 20,
                'date_from': date(2099, 1, 2),
                'date_to': date(2099, 1, 2),
            },
            {
                'name': 'Tour second night',
                'note': 'Tour Offer',
                'property_id': cls.property.id,
                'room_type_id': cls.room_type.id,
                'pricing_mode': 'fixed',
                'price': 5000.0,
                'priority': 20,
                'date_from': date(2099, 1, 3),
                'date_to': date(2099, 1, 3),
            },
        ])

    def test_website_booking_funnel(self):
        """A guest can search, see real prices, and reach the deposit page."""
        self.start_tour('/hotel', 'hotel_website_booking_tour')

        booking = self.env['hotel.booking'].search([
            ('guest_mobile', '=', '01711111111'),
        ])
        self.assertEqual(
            len(booking), 1, "The tour must have created exactly one booking",
        )
        self.assertEqual(
            booking.state, 'pending_payment',
            "The rooms are not held until the advance clears",
        )
        self.assertEqual(booking.nights, 2)
        self.assertEqual(
            booking.line_ids.amount_room, 11000.0,
            "The booking is stored at the price the guest was shown",
        )
        self.assertEqual(booking.deposit_amount, 5500.0)
        self.assertTrue(
            booking.invoice_ids, "A deposit invoice is raised on submission",
        )
        self.assertTrue(booking.line_ids.room_id, "A room was allocated")

    def test_website_cancel_rejects_unknown_reference(self):
        self.start_tour('/hotel/cancel', 'hotel_website_cancel_tour')


@tagged('post_install', '-at_install')
class TestHotelPosTour(TestPointOfSaleHttpCommon):
    """Drives the point of sale room screen in a real browser.

    Built on core's POS HTTP harness rather than a bare ``pos.config``: the shop
    needs a payment method, sellable products and an openable session before the
    interface will boot at all.

    This is the only honest test of the OWL template inheritance. The navbar
    button, the charge-to-room control and the receipt line are all added with
    ``t-inherit`` xpaths that OWL applies **client side** — a wrong expression
    yields a console error and a missing button while every server-side check
    still passes.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        # The accounting harness runs as a restricted user, and our ACLs
        # correctly reserve property configuration for a hotel administrator.
        # Granting the group is more faithful than sudo-ing the fixtures: the
        # records end up owned by somebody who is genuinely allowed to own them.
        cls.env.user.group_ids = [(4, cls.env.ref(
            'dotbd_hotel_management.group_hotel_admin'
        ).id)]

        # Created the way core's own POS fixtures are: a product.template
        # with `taxes_id: False` and a POS category. A product.product with
        # `taxes_id: [(5, 0, 0)]` and `type='service'` makes the till's price
        # computation throw `Cannot read properties of undefined (reading
        # 'map')` before the interface finishes loading.
        cls.breakfast_template = cls.env['product.template'].create({
            'name': 'Tour Breakfast',
            'available_in_pos': True,
            'list_price': 800.0,
            'taxes_id': False,
            'pos_categ_ids': [(4, cls.pos_desk_misc_test.id)],
        })
        cls.breakfast = cls.breakfast_template.product_variant_id
        room_product = cls.env['product.product'].create({
            'name': 'Tour POS Room', 'type': 'service',
            'list_price': 8000.0, 'taxes_id': [(5, 0, 0)],
        })
        deposit = cls.env['product.product'].create({
            'name': 'Tour POS Deposit', 'type': 'service',
            'taxes_id': [(5, 0, 0)],
        })

        cls.hotel_property = cls.env['hotel.property'].create({
            'name': 'Tour POS Resort',
            'code': 'TPR',
            'company_id': cls.main_pos_config.company_id.id,
            'deposit_product_id': deposit.id,
        })
        cls.floor = cls.env['hotel.floor'].create({
            'name': 'Tour Floor', 'number': 9,
            'property_id': cls.hotel_property.id,
        })
        cls.room_type = cls.env['hotel.room.type'].create({
            'name': 'Tour POS Room Type',
            'property_id': cls.hotel_property.id,
            'product_id': room_product.id,
            'rack_rate': 8000.0,
            'base_adults': 2,
            'max_adults': 2,
        })
        cls.room_901, cls.room_902 = cls.env['hotel.room'].create([
            {
                'name': '901',
                'property_id': cls.hotel_property.id,
                'floor_id': cls.floor.id,
                'room_type_id': cls.room_type.id,
            },
            {
                'name': '902',
                'property_id': cls.hotel_property.id,
                'floor_id': cls.floor.id,
                'room_type_id': cls.room_type.id,
            },
        ])

        # A package granting breakfast every day, so the till has an
        # entitlement to apply the moment the room is selected.
        cls.package = cls.env['hotel.package'].create({
            'name': 'Tour POS Package',
            'property_id': cls.hotel_property.id,
            'price_mode': 'included',
            'line_ids': [(0, 0, {
                'product_id': cls.breakfast.id,
                'name': 'Tour Breakfast',
                'qty_basis': 'per_person',
                'quantity': 1,
                'day_rule': 'every_day_incl_checkout',
                'discount_percent': 100.0,
            })],
        })

        today = fields.Date.context_today(cls.env['hotel.booking'])
        cls.booking = cls.env['hotel.booking'].create({
            'property_id': cls.hotel_property.id,
            'guest_name': 'Tour Guest',
            'guest_mobile': '01799999999',
            'arrival': datetime.combine(
                today, datetime.min.time()).replace(hour=14),
            'departure': datetime.combine(
                today + timedelta(days=2), datetime.min.time()).replace(hour=12),
            'adults': 2,
            'line_ids': [(0, 0, {
                'room_type_id': cls.room_type.id,
                'room_id': cls.room_901.id,
                'date_from': today,
                'date_to': today + timedelta(days=2),
                'adults': 2,
                'package_id': cls.package.id,
            })],
        })
        cls.booking.action_confirm()
        cls.room_901.status = 'ready'
        cls.booking.action_check_in()

        cls.main_pos_config.write({
            'hotel_property_id': cls.hotel_property.id,
            'hotel_allow_room_charge': True,
            'hotel_show_room_screen': True,
            'hotel_apply_entitlements': True,
        })

    def test_pos_cashier_can_read_the_hotel_data(self):
        """A cashier holds no hotel group, and must still see the rooms.

        This is the check that matters most here. ``pos.load.mixin`` reads
        through ``_filtered_access("read")``, which silently drops records the
        user cannot see — so a missing grant does not raise anywhere, it just
        produces an empty room screen in production. Asserting from the
        cashier's own seat is the only way to catch that.
        """
        rooms = self.env['hotel.room'].with_user(self.pos_user).search([
            ('property_id', '=', self.hotel_property.id),
        ])
        self.assertTrue(
            rooms, "A POS user must be able to read the property's rooms",
        )
        self.assertIn(self.room_901, rooms)

        bookings = self.env['hotel.booking'].with_user(self.pos_user).search([
            ('state', '=', 'checked_in'),
        ])
        self.assertIn(
            self.booking, bookings,
            "A POS user must be able to find the guest in the room",
        )

        entitlements = self.env['hotel.entitlement'].with_user(
            self.pos_user
        ).search([('booking_id', '=', self.booking.id)])
        self.assertTrue(
            entitlements,
            "A POS user must see what the guest's package covers",
        )

    def test_every_shipped_model_can_actually_be_loaded(self):
        """Guard against the bug that broke the till entirely.

        Adding a model to ``_load_pos_data_models`` without also giving it
        ``pos.load.mixin`` makes the session load raise
        ``AttributeError: ... has no attribute '_load_pos_metadata'``. The POS
        then refuses to open at all — not a degraded room screen, no point of
        sale. Cheap to assert, catastrophic to miss.
        """
        models_loaded = self.env['pos.session']._load_pos_data_models(
            self.main_pos_config
        )
        for model_name in models_loaded:
            if not model_name.startswith('hotel.'):
                continue
            model = self.env[model_name]
            self.assertTrue(
                hasattr(model, '_load_pos_metadata'),
                f"{model_name} is shipped to the POS but does not inherit "
                f"pos.load.mixin, which breaks opening the register",
            )
            self.assertTrue(
                model._load_pos_data_fields(self.main_pos_config),
                f"{model_name} must declare the fields it sends to the till",
            )

    def test_we_never_narrow_a_models_pos_payload(self):
        """Extending a field list must never *shrink* it.

        ``pos.load.mixin._load_data_relations`` sends **all** fields when the
        list is empty and **only the listed ones** when it is not. Core's
        ``pos.order`` returns ``[]``, so appending our names to it narrowed the
        payload to five fields — ``lines`` among the losses — and the client
        died building its data graph, with an error pointing deep inside price
        computation and nowhere near the cause.

        The invariant that actually matters: whatever we do, the relations the
        client needs must still be there.
        """
        order_fields = self.env['pos.order']._load_pos_data_fields(
            self.main_pos_config
        )
        if order_fields:
            self.assertIn(
                'lines', order_fields,
                "pos.order must still ship its order lines to the client",
            )

        line_fields = self.env['pos.order.line']._load_pos_data_fields(
            self.main_pos_config
        )
        if line_fields:
            self.assertIn(
                'order_id', line_fields,
                "pos.order.line must still ship its link back to the order",
            )
            self.assertIn(
                'hotel_entitlement_id', line_fields,
                "our entitlement link has to reach the till, or the "
                "complimentary discount cannot be shown",
            )

    def test_shipped_relational_fields_point_at_loaded_models(self):
        """A relation to a model the POS does not load kills the client.

        The point-of-sale builds a data graph from the payload; a many2one
        whose comodel is absent makes it fail with
        ``Cannot read properties of undefined (reading 'map')`` and the whole
        interface dies. Nothing on the server notices.
        """
        loaded = set(self.env['pos.session']._load_pos_data_models(
            self.main_pos_config
        ))
        for model_name in sorted(loaded):
            if not model_name.startswith('hotel.'):
                continue
            model = self.env[model_name]
            for field_name in model._load_pos_data_fields(self.main_pos_config):
                field = model._fields.get(field_name)
                self.assertTrue(
                    field, f"{model_name}.{field_name} does not exist",
                )
                if field.relational:
                    self.assertIn(
                        field.comodel_name, loaded,
                        f"{model_name}.{field_name} points at "
                        f"{field.comodel_name}, which the POS does not load",
                    )

    def test_pos_session_ships_the_hotel_models(self):
        """The room data actually reaches the client payload."""
        self.main_pos_config.with_user(self.pos_user).open_ui()
        session = self.main_pos_config.current_session_id
        models_loaded = self.env['pos.session'].with_user(
            self.pos_user
        )._load_pos_data_models(self.main_pos_config)
        for model in ('hotel.room', 'hotel.floor', 'hotel.booking',
                      'hotel.entitlement'):
            self.assertIn(
                model, models_loaded,
                f"{model} must be shipped to a till linked to a property",
            )

        data = session.with_user(self.pos_user).load_data(
            {'models': ['hotel.room'], 'only_records': True}
        )
        room_names = {r['name'] for r in data.get('hotel.room', [])}
        self.assertIn(
            self.room_901.name, room_names,
            "The room must arrive in the client payload, not be filtered out",
        )

    def test_pos_room_screen(self):
        """The room screen renders, and the injected navbar button works."""
        self.assertEqual(self.room_901.status, 'occupied')
        self.assertTrue(
            self.booking.entitlement_ids.filtered(
                lambda e: e.service_date == fields.Date.context_today(self.booking)
            ),
            "The fixture must grant an entitlement for today",
        )
        self.start_pos_tour('hotel_pos_room_tour')

    def test_pos_guest_search_by_mobile(self):
        """A guest who knows only their mobile number can still be found."""
        self.start_pos_tour('hotel_pos_guest_search_tour')

    # ------------------------------------------------------------------
    # Charging to the room: a real payment method, not a side flag
    # ------------------------------------------------------------------
    def _open_session_order(self, **extra):
        """A minimal saved order on an open session, built directly by ORM.

        Deliberately not routed through ``sync_from_ui``'s JSON payload —
        that shape is the client's contract with the server and is already
        exercised by the browser tours above. ``_post_to_hotel_folio`` and
        ``_generate_order_invoice`` are plain instance methods and can be
        called directly once an order exists, which is enough to prove
        their own logic without re-building the whole sync layer by hand.
        """
        self.main_pos_config.with_user(self.pos_user).open_ui()
        session = self.main_pos_config.current_session_id
        vals = {
            'session_id': session.id,
            'company_id': self.main_pos_config.company_id.id,
            'amount_tax': 0.0,
            'amount_total': 800.0,
            'amount_paid': 800.0,
            'amount_return': 0.0,
            'hotel_booking_id': self.booking.id,
            'hotel_room_id': self.room_901.id,
            'hotel_charge_to_room': True,
            'lines': [(0, 0, {
                'product_id': self.breakfast.id,
                'full_product_name': self.breakfast.display_name,
                'qty': 1,
                'price_unit': 800.0,
                'price_subtotal': 800.0,
                'price_subtotal_incl': 800.0,
            })],
        }
        vals.update(extra)
        return self.env['pos.order'].create(vals)

    def test_charge_to_room_with_only_a_pay_later_payment_posts_the_folio(self):
        charge_method = self.env['pos.payment.method'].create({
            'name': 'Test Charge to Room', 'type': 'pay_later',
        })
        self.main_pos_config.payment_method_ids |= charge_method
        order = self._open_session_order()
        self.env['pos.payment'].create({
            'pos_order_id': order.id,
            'amount': 800.0,
            'payment_method_id': charge_method.id,
        })

        order._post_to_hotel_folio()

        self.assertTrue(order.hotel_folio_id)
        self.assertEqual(order.hotel_folio_id, self.booking.folio_id)
        self.assertTrue(order.hotel_folio_line_ids)

    def test_charge_to_room_refuses_a_real_payment_alongside_it(self):
        """The double-billing case: cash taken at the till, and marked as
        charged to the room too. One of those has to be wrong, and letting
        both stand would bill the guest for the same order twice."""
        order = self._open_session_order()
        self.env['pos.payment'].create({
            'pos_order_id': order.id,
            'amount': 800.0,
            'payment_method_id': self.bank_payment_method.id,
        })

        with self.assertRaises(UserError):
            order._post_to_hotel_folio()
        self.assertFalse(order.hotel_folio_id)

    def test_charge_to_room_order_does_not_also_get_a_pos_invoice(self):
        """Core raises its own invoice for any pay_later order; that would
        duplicate the one this order's charge gets from the folio at
        checkout, so a room-charge order must skip it."""
        charge_method = self.env['pos.payment.method'].create({
            'name': 'Test Charge to Room 2', 'type': 'pay_later',
        })
        self.main_pos_config.payment_method_ids |= charge_method
        order = self._open_session_order(state='paid')
        self.env['pos.payment'].create({
            'pos_order_id': order.id,
            'amount': 800.0,
            'payment_method_id': charge_method.id,
        })

        order._generate_order_invoice()

        self.assertFalse(
            order.account_move,
            "A room-charge order must not also raise its own POS invoice",
        )
