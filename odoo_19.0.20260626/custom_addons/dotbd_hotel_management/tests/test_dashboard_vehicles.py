# -*- coding: utf-8 -*-
from datetime import date, datetime, time, timedelta

from odoo.tests import tagged

from .common import HotelCommon


@tagged('post_install', '-at_install')
class TestDashboardVehicleStats(HotelCommon):
    """The dashboard's Vehicles row: fleet size, booked/free/out-of-service today.

    A car can never carry both an active block and a live request over the
    same window — both models' own constraints refuse that transition either
    way round — so counting is a plain set problem: how many distinct
    vehicles fall in each bucket today, not how many requests or blocks exist.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        brand = cls.env['fleet.vehicle.model.brand'].create({'name': 'Stat Brand'})
        model = cls.env['fleet.vehicle.model'].create({
            'name': 'Stat Model', 'brand_id': brand.id,
        })
        cls.Vehicle = cls.env['fleet.vehicle']
        cls.van = cls.Vehicle.create({
            'model_id': model.id, 'license_plate': 'STATVAN1', 'seats': 12,
        })
        cls.car = cls.Vehicle.create({
            'model_id': model.id, 'license_plate': 'STATCAR1', 'seats': 4,
        })
        cls.spare = cls.Vehicle.create({
            'model_id': model.id, 'license_plate': 'STATSPR1', 'seats': 5,
        })
        cls.today = date.today()
        cls.day_start = datetime.combine(cls.today, time.min)

    def _request(self, vehicle, hour_from, hour_to, state='confirmed'):
        request = self.env['hotel.transport.request'].create({
            'property_id': self.property.id,
            'vehicle_id': vehicle.id,
            'direction': 'local', 'origin': 'Resort', 'destination': 'Town',
            'product_id': self.product_pool.id, 'price_per_way': 500.0,
            'scheduled_at': self.day_start + timedelta(hours=hour_from),
            'scheduled_to': self.day_start + timedelta(hours=hour_to),
        })
        if state == 'confirmed':
            request.action_confirm()
        return request

    def _block(self, vehicle, hour_from, hour_to, state='active'):
        block = self.env['hotel.vehicle.block'].create({
            'vehicle_id': vehicle.id,
            'property_id': self.property.id,
            'date_from': self.day_start + timedelta(hours=hour_from),
            'date_to': self.day_start + timedelta(hours=hour_to),
            'reason': 'repair',
        })
        if state == 'active':
            block.action_activate()
        return block

    def test_all_vehicles_free_with_nothing_scheduled(self):
        stats = self.env['hotel.dashboard']._vehicle_stats(self.today)
        self.assertEqual(stats['total'], 3)
        self.assertEqual(stats['total_seats'], 21)
        self.assertEqual(stats['booked_today'], 0)
        self.assertEqual(stats['free'], 3)
        self.assertEqual(stats['out_of_service'], 0)

    def test_confirmed_request_counts_as_booked(self):
        self._request(self.van, 5, 12)
        stats = self.env['hotel.dashboard']._vehicle_stats(self.today)
        self.assertEqual(stats['booked_today'], 1)
        self.assertEqual(stats['free'], 2)

    def test_two_requests_on_the_same_vehicle_still_count_once(self):
        self._request(self.van, 5, 8)
        self._request(self.van, 14, 18)
        stats = self.env['hotel.dashboard']._vehicle_stats(self.today)
        self.assertEqual(stats['booked_today'], 1)

    def test_active_block_counts_as_out_of_service(self):
        self._block(self.car, 9, 17)
        stats = self.env['hotel.dashboard']._vehicle_stats(self.today)
        self.assertEqual(stats['out_of_service'], 1)
        self.assertEqual(stats['free'], 2)

    def test_draft_block_does_not_count(self):
        self._block(self.car, 9, 17, state='draft')
        stats = self.env['hotel.dashboard']._vehicle_stats(self.today)
        self.assertEqual(stats['out_of_service'], 0)
        self.assertEqual(stats['free'], 3)

    def test_block_outside_today_does_not_count(self):
        tomorrow = self.today + timedelta(days=1)
        self.env['hotel.vehicle.block'].create({
            'vehicle_id': self.spare.id,
            'property_id': self.property.id,
            'date_from': datetime.combine(tomorrow, time.min),
            'date_to': datetime.combine(tomorrow, time.min) + timedelta(hours=4),
            'reason': 'maintenance',
        }).action_activate()
        stats = self.env['hotel.dashboard']._vehicle_stats(self.today)
        self.assertEqual(stats['out_of_service'], 0)

    def test_dashboard_data_carries_the_vehicles_key(self):
        data = self.env['hotel.dashboard'].get_dashboard_data(self.property.id)
        self.assertIn('vehicles', data)
        self.assertEqual(data['vehicles']['total'], 3)
