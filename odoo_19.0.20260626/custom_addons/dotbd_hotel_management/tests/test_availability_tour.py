# -*- coding: utf-8 -*-
from datetime import date, datetime, timedelta

from odoo.tests import HttpCase, tagged

from .common import BackOfficeTourGuard


@tagged('post_install', '-at_install')
class TestHotelAvailabilityTour(BackOfficeTourGuard, HttpCase):
    """Drives the availability board in a real browser.

    The board is an OWL client action, so the Python suite cannot see any of
    it: the grid, the sticky room column and the two-click range selection all
    render client side. Every OWL defect in this module so far has passed the
    server-side tests and only surfaced in a browser, so this screen does not
    count as working until a browser has clicked through it end to end.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        # The hotel groups are additive and nobody holds them by default, not
        # even a system administrator — so the board correctly refuses to load
        # for a stock `admin`. Grant the group the real user of this screen
        # would have, rather than weakening the check to make a test pass.
        cls.env.ref('base.user_admin').group_ids = [
            (4, cls.env.ref('dotbd_hotel_management.group_hotel_manager').id),
        ]

        Product = cls.env['product.product']
        room_product = Product.create({
            'name': 'Board Room Product', 'type': 'service',
            'list_price': 9000.0, 'taxes_id': [(5, 0, 0)],
        })
        deposit_product = Product.create({
            'name': 'Board Deposit', 'type': 'service', 'taxes_id': [(5, 0, 0)],
        })
        # max_adults above base_adults means the type can take an extra bed,
        # and the model rightly refuses to allow that with nothing to bill it
        # against.
        extra_adult = Product.create({
            'name': 'Board Extra Adult', 'type': 'service',
            'list_price': 2000.0, 'taxes_id': [(5, 0, 0)],
        })

        cls.property = cls.env['hotel.property'].create({
            'name': 'Tour Board Resort',
            'code': 'TBR',
            'deposit_percent': 50.0,
            'deposit_product_id': deposit_product.id,
            'checkin_time': 14.0,
            'checkout_time': 12.0,
        })
        cls.floor = cls.env['hotel.floor'].create({
            'name': 'Board Floor', 'number': 7, 'property_id': cls.property.id,
        })
        cls.room_type = cls.env['hotel.room.type'].create({
            'name': 'Board Deluxe',
            'code': 'BDLX',
            'property_id': cls.property.id,
            'product_id': room_product.id,
            'rack_rate': 9000.0,
            'base_adults': 2,
            'max_adults': 3,
            'extra_adult_price': 2000.0,
            'extra_adult_product_id': extra_adult.id,
        })
        cls.rooms = cls.env['hotel.room'].create([
            {
                'name': f'70{i}',
                'property_id': cls.property.id,
                'floor_id': cls.floor.id,
                'room_type_id': cls.room_type.id,
            }
            for i in (1, 2, 3)
        ])

        # One confirmed booking on 701 starting tomorrow, so the grid has to
        # show at least one booked cell as well as free ones. Tomorrow rather
        # than today so the same-day check-in path is not involved.
        start = date.today() + timedelta(days=1)
        booking = cls.env['hotel.booking'].create({
            'property_id': cls.property.id,
            'guest_name': 'Board Seeded Guest',
            'guest_mobile': '01766000000',
            'arrival': datetime.combine(start, datetime.min.time()).replace(hour=14),
            'departure': datetime.combine(
                start + timedelta(days=2), datetime.min.time()
            ).replace(hour=12),
            'adults': 2,
            'line_ids': [(0, 0, {
                'room_type_id': cls.room_type.id,
                'room_id': cls.rooms[0].id,
                'date_from': start,
                'date_to': start + timedelta(days=2),
                'adults': 2,
            })],
        })
        booking.action_confirm()
        cls.seeded_booking = booking

    def test_availability_board_sells_a_room(self):
        """Both readings of the board must reach a prefilled booking."""
        self.skip_if_assets_tests_graph_is_broken()
        self.start_tour(
            "/odoo/action-dotbd_hotel_management.action_hotel_availability",
            "hotel_availability_tour",
            login="admin",
        )
