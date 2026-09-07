# -*- coding: utf-8 -*-
from datetime import date, datetime, timedelta

from odoo.tests import HttpCase, tagged

from .common import BackOfficeTourGuard


@tagged('post_install', '-at_install')
class TestHotelVehicleAvailabilityTour(BackOfficeTourGuard, HttpCase):
    """Drives the vehicle board in a real browser.

    Same reasoning as ``TestHotelAvailabilityTour``: this is an OWL client
    action, so nothing about whether it actually renders — the month grid,
    the day timeline, the absolute-positioned slots — is visible to the
    Python suite at all.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.ref('base.user_admin').group_ids = [
            (4, cls.env.ref('dotbd_hotel_management.group_hotel_manager').id),
        ]

        cls.property = cls.env['hotel.property'].create({
            'name': 'Tour Vehicle Resort', 'code': 'TVR',
        })
        brand = cls.env['fleet.vehicle.model.brand'].create({
            'name': 'Tour Brand',
        })
        model = cls.env['fleet.vehicle.model'].create({
            'name': 'Tour Model', 'brand_id': brand.id,
        })
        # fleet.vehicle.name is computed from license_plate + brand/model
        # (fleet_vehicle.py: "PLATE: Brand/Model") — not a field this can set
        # directly, so the plate is what the tour actually matches on.
        cls.vehicle = cls.env['fleet.vehicle'].create({
            'model_id': model.id,
            'license_plate': 'TOURVAN01',
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Tour Transfer', 'type': 'service',
            'list_price': 1000.0, 'taxes_id': [(5, 0, 0)],
        })

        today = date.today()
        request = cls.env['hotel.transport.request'].create({
            'property_id': cls.property.id,
            'direction': 'local', 'origin': 'Resort', 'destination': 'Town',
            'vehicle_id': cls.vehicle.id,
            'product_id': cls.product.id, 'price_per_way': 500.0,
            'scheduled_at': datetime.combine(today, datetime.min.time())
            + timedelta(hours=5),
            'scheduled_to': datetime.combine(today, datetime.min.time())
            + timedelta(hours=12),
        })
        # Confirmed, not left as a bare draft: a "requested" slot and a
        # "booked" one render as different CSS classes
        # (o_hotel_vav_slot--requested vs. --booked), and the tour asserts
        # on an actually-committed booking.
        request.action_confirm()

    def test_vehicle_board_shows_and_books_a_slot(self):
        self.skip_if_assets_tests_graph_is_broken()
        self.start_tour(
            "/odoo/action-dotbd_hotel_management.action_hotel_vehicle_availability",
            "hotel_vehicle_availability_tour",
            login="admin",
        )
