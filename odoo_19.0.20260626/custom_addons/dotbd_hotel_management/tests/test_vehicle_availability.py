# -*- coding: utf-8 -*-
from datetime import datetime, timedelta

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged

from .common import HotelCommon


@tagged('post_install', '-at_install')
class TestVehicleTimeWindow(HotelCommon):
    """The overlap rule on ``hotel.transport.request`` itself.

    5am-to-noon and 2pm-to-8pm on the same car must both be sellable; 5am-to-
    noon and 10am-to-1pm on the same car must not. This is the actual rule the
    user asked for, checked at the model level before anything about the
    board's rendering matters.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        brand = cls.env['fleet.vehicle.model.brand'].create({'name': 'Test Brand'})
        model = cls.env['fleet.vehicle.model'].create({
            'name': 'Test Model', 'brand_id': brand.id,
        })
        cls.vehicle = cls.env['fleet.vehicle'].create({'model_id': model.id})
        cls.vehicle2 = cls.env['fleet.vehicle'].create({'model_id': model.id})
        cls.transport_product = cls.env['product.product'].create({
            'name': 'Test Airport Transfer', 'type': 'service',
            'list_price': 1000.0, 'taxes_id': [(5, 0, 0)],
        })

    def _request(self, vehicle, hour_from, hour_to, **extra):
        base = datetime.combine(self.saturday, datetime.min.time())
        return self.env['hotel.transport.request'].create({
            'property_id': self.property.id,
            'direction': 'local',
            'origin': 'Resort',
            'destination': 'Town',
            'vehicle_id': vehicle.id,
            'product_id': self.transport_product.id,
            'price_per_way': 500.0,
            'scheduled_at': base + timedelta(hours=hour_from),
            'scheduled_to': base + timedelta(hours=hour_to),
            **extra,
        })

    def test_non_overlapping_slots_same_vehicle_both_stand(self):
        self._request(self.vehicle, 5, 12)
        self._request(self.vehicle, 14, 20)  # different guest, same car, later

    def test_overlapping_slots_same_vehicle_refused(self):
        self._request(self.vehicle, 5, 12)
        with self.assertRaises(ValidationError):
            self._request(self.vehicle, 10, 13)

    def test_touching_slots_do_not_overlap(self):
        """Half-open: one ending at noon and the next starting at noon is fine."""
        self._request(self.vehicle, 5, 12)
        self._request(self.vehicle, 12, 15)

    def test_overlap_check_is_per_vehicle(self):
        """The same window on a different car is unrelated."""
        self._request(self.vehicle, 5, 12)
        self._request(self.vehicle2, 5, 12)

    def test_cancelled_request_no_longer_blocks(self):
        first = self._request(self.vehicle, 5, 12)
        first.state = 'cancelled'
        self._request(self.vehicle, 8, 11)

    def test_end_before_start_refused(self):
        with self.assertRaises(ValidationError):
            self._request(self.vehicle, 12, 10)

    def test_active_block_refuses_a_clashing_request(self):
        block = self.env['hotel.vehicle.block'].create({
            'vehicle_id': self.vehicle.id,
            'date_from': datetime.combine(
                self.saturday, datetime.min.time()
            ) + timedelta(hours=9),
            'date_to': datetime.combine(
                self.saturday, datetime.min.time()
            ) + timedelta(hours=13),
            'reason': 'repair',
        })
        block.action_activate()
        with self.assertRaises(ValidationError):
            self.env['hotel.transport.request'].create({
                'property_id': self.property.id,
                'direction': 'local', 'origin': 'Resort', 'destination': 'Town',
                'vehicle_id': self.vehicle.id,
                'product_id': self.transport_product.id, 'price_per_way': 500.0,
                'scheduled_at': datetime.combine(
                    self.saturday, datetime.min.time()
                ) + timedelta(hours=10),
                'scheduled_to': datetime.combine(
                    self.saturday, datetime.min.time()
                ) + timedelta(hours=11),
            })

    def test_block_refuses_over_a_committed_request(self):
        self._request(self.vehicle, 9, 13)
        with self.assertRaises(ValidationError):
            block = self.env['hotel.vehicle.block'].create({
                'vehicle_id': self.vehicle.id,
                'date_from': datetime.combine(
                    self.saturday, datetime.min.time()
                ) + timedelta(hours=10),
                'date_to': datetime.combine(
                    self.saturday, datetime.min.time()
                ) + timedelta(hours=11),
                'reason': 'repair',
            })
            block.action_activate()


@tagged('post_install', '-at_install')
class TestVehicleAvailabilityBoard(HotelCommon):
    """The board's two readings: 30 days coarse, one day exact."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        brand = cls.env['fleet.vehicle.model.brand'].create({'name': 'Board Brand'})
        model = cls.env['fleet.vehicle.model'].create({
            'name': 'Board Model', 'brand_id': brand.id,
        })
        cls.vehicle = cls.env['fleet.vehicle'].create({'model_id': model.id})
        cls.transport_product = cls.env['product.product'].create({
            'name': 'Board Transfer', 'type': 'service',
            'list_price': 1000.0, 'taxes_id': [(5, 0, 0)],
        })
        cls.today = fields.Date.context_today(cls.env['hotel.booking'])

    def _slot(self, hour_from, hour_to, guest='Board Guest'):
        base = datetime.combine(self.today, datetime.min.time())
        return self.env['hotel.transport.request'].create({
            'property_id': self.property.id,
            'direction': 'local', 'origin': 'Resort', 'destination': 'Town',
            'vehicle_id': self.vehicle.id,
            'product_id': self.transport_product.id, 'price_per_way': 500.0,
            'scheduled_at': base + timedelta(hours=hour_from),
            'scheduled_to': base + timedelta(hours=hour_to),
            'guest_id': False,
        })

    def test_empty_day_is_free_in_the_month_grid(self):
        grid = self.env['hotel.vehicle.availability'].get_vehicle_grid(
            date_from=self.today.isoformat(), days=7,
        )
        row = grid['vehicles'][0]
        self.assertTrue(all(c['status'] == 'free' for c in row['cells']))

    def test_a_few_hours_booked_reads_as_partial(self):
        self._slot(5, 12)
        grid = self.env['hotel.vehicle.availability'].get_vehicle_grid(
            date_from=self.today.isoformat(), days=1,
        )
        self.assertEqual(grid['vehicles'][0]['cells'][0]['status'], 'partial')

    def test_a_whole_day_booked_reads_as_full(self):
        self._slot(0, 24)
        grid = self.env['hotel.vehicle.availability'].get_vehicle_grid(
            date_from=self.today.isoformat(), days=1,
        )
        self.assertEqual(grid['vehicles'][0]['cells'][0]['status'], 'full')

    def test_active_block_reads_as_blocked(self):
        base = datetime.combine(self.today, datetime.min.time())
        block = self.env['hotel.vehicle.block'].create({
            'vehicle_id': self.vehicle.id,
            'date_from': base, 'date_to': base + timedelta(hours=24),
            'reason': 'repair',
        })
        block.action_activate()
        grid = self.env['hotel.vehicle.availability'].get_vehicle_grid(
            date_from=self.today.isoformat(), days=1,
        )
        self.assertEqual(grid['vehicles'][0]['cells'][0]['status'], 'blocked')

    def test_day_schedule_gives_exact_hours_for_two_slots(self):
        self._slot(5, 12)
        self._slot(14, 20)
        data = self.env['hotel.vehicle.availability'].get_day_schedule(
            self.today.isoformat()
        )
        slots = data['vehicles'][0]['slots']
        self.assertEqual(len(slots), 2)
        self.assertEqual((slots[0]['from'], slots[0]['to']), ('05:00', '12:00'))
        self.assertEqual((slots[1]['from'], slots[1]['to']), ('14:00', '20:00'))

    def test_day_schedule_orders_slots_by_start_time(self):
        self._slot(14, 20)
        self._slot(5, 12)
        data = self.env['hotel.vehicle.availability'].get_day_schedule(
            self.today.isoformat()
        )
        starts = [s['from'] for s in data['vehicles'][0]['slots']]
        self.assertEqual(starts, sorted(starts))

    def test_grid_span_is_capped(self):
        grid = self.env['hotel.vehicle.availability'].get_vehicle_grid(
            date_from=self.today.isoformat(), days=9999,
        )
        self.assertLessEqual(len(grid['dates']), 60)

    # ------------------------------------------------------------------
    # Booking hand-off
    # ------------------------------------------------------------------
    def test_book_vehicle_prefills_the_window(self):
        action = self.env['hotel.vehicle.availability'].action_book_vehicle(
            self.vehicle.id, self.today.isoformat(), 5, 12,
            property_id=self.property.id,
        )
        ctx = action['context']
        self.assertEqual(ctx['default_vehicle_id'], self.vehicle.id)
        request = self.env['hotel.transport.request'].with_context(
            **ctx
        ).create({
            'direction': 'local', 'origin': 'Resort', 'destination': 'Town',
            'product_id': self.transport_product.id, 'price_per_way': 500.0,
        })
        self.assertEqual(request.vehicle_id, self.vehicle)
        self.assertEqual(
            request.scheduled_at,
            datetime.combine(self.today, datetime.min.time()) + timedelta(hours=5),
        )
        self.assertEqual(
            request.scheduled_to,
            datetime.combine(self.today, datetime.min.time()) + timedelta(hours=12),
        )

    # ------------------------------------------------------------------
    # Access
    # ------------------------------------------------------------------
    def test_board_refused_to_someone_with_no_fleet_or_hotel_access(self):
        outsider = self.env['res.users'].create({
            'name': 'Vehicle Outsider', 'login': 'vehicle_outsider',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id])],
        })
        with self.assertRaises(AccessError):
            self.env['hotel.vehicle.availability'].with_user(
                outsider
            ).get_vehicle_grid(date_from=self.today.isoformat(), days=1)

    def test_transport_staff_see_the_guest_on_a_slot(self):
        self._slot(5, 12)
        transport_user = self.env['res.users'].create({
            'name': 'Board Transport', 'login': 'board_transport_user',
            'group_ids': [(6, 0, [
                self.env.ref('base.group_user').id,
                self.env.ref(
                    'dotbd_hotel_management.group_hotel_transport'
                ).id,
            ])],
        })
        data = self.env['hotel.vehicle.availability'].with_user(
            transport_user
        ).get_day_schedule(self.today.isoformat())
        slot = data['vehicles'][0]['slots'][0]
        self.assertIn('id', slot)
