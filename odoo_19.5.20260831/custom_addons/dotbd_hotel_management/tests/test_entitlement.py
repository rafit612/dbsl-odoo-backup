# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import HotelCommon


@tagged('post_install', '-at_install')
class TestEntitlement(HotelCommon):
    """The breakfast-list problem.

    A guest checking in at 2 PM and leaving at noon the next day is served
    breakfast once, on the morning they leave. Getting this wrong is what makes
    a guest argue with a waiter, so the day rule is tested directly.
    """

    def test_breakfast_starts_on_the_second_morning(self):
        booking = self._make_booking(package=self.package)
        booking.action_confirm()

        breakfasts = booking.entitlement_ids.filtered(
            lambda e: e.product_id == self.product_breakfast
        )
        dates = sorted(breakfasts.mapped('service_date'))
        self.assertEqual(
            dates,
            [self.saturday + timedelta(days=1), self.saturday + timedelta(days=2)],
            "Breakfast is granted the morning after each night, "
            "which includes the checkout morning but not the arrival day",
        )
        self.assertNotIn(self.saturday, dates, "No breakfast on the arrival day")
        self.assertIn(
            self.monday_after, dates, "Breakfast is served on the checkout day",
        )

    def test_one_night_stay_gets_exactly_one_breakfast(self):
        booking = self._make_booking(
            package=self.package,
            date_from=self.saturday,
            date_to=self.saturday + timedelta(days=1),
        )
        booking.action_confirm()
        breakfasts = booking.entitlement_ids.filtered(
            lambda e: e.product_id == self.product_breakfast
        )
        self.assertEqual(len(breakfasts), 1)
        self.assertEqual(breakfasts.service_date, self.saturday + timedelta(days=1))

    def test_all_nights_rule_covers_each_night(self):
        booking = self._make_booking(package=self.package)
        booking.action_confirm()
        pool = booking.entitlement_ids.filtered(
            lambda e: e.product_id == self.product_pool
        )
        self.assertEqual(
            sorted(pool.mapped('service_date')),
            [self.saturday, self.saturday + timedelta(days=1)],
            "Pool access applies on the nights stayed",
        )

    def test_quantity_follows_head_count(self):
        booking = self._make_booking(
            adults=2, children=1, child_ages=(8,), package=self.package,
        )
        booking.action_confirm()
        breakfast = booking.entitlement_ids.filtered(
            lambda e: e.product_id == self.product_breakfast
        )[:1]
        self.assertEqual(
            breakfast.qty_allowed, 3.0,
            "Per-person means two adults and one child",
        )

    def test_consumption_is_recorded_and_capped(self):
        booking = self._make_booking(package=self.package)
        booking.action_confirm()
        ent = booking.entitlement_ids.filtered(
            lambda e: e.product_id == self.product_breakfast
        )[:1]
        self.assertEqual(ent.state, 'available')
        self.assertEqual(ent.qty_remaining, 2.0)

        ent.consume(quantity=1.0, source_model='test', source_id=1)
        self.assertEqual(ent.state, 'partially_used')
        self.assertEqual(ent.qty_remaining, 1.0)
        self.assertEqual(len(ent.consumption_ids), 1)

        ent.consume(quantity=1.0, source_model='test', source_id=2)
        self.assertEqual(ent.state, 'used')

        with self.assertRaises(UserError):
            ent.consume(quantity=1.0)

    def test_over_consumption_refused_not_clamped(self):
        """A till that gives away more than is owed is a silent revenue leak."""
        booking = self._make_booking(package=self.package)
        booking.action_confirm()
        ent = booking.entitlement_ids[:1]
        with self.assertRaises(UserError):
            ent.consume(quantity=ent.qty_allowed + 1)

    def test_free_hours_then_bill_the_excess(self):
        """An hour of free pool means the second hour is chargeable."""
        booking = self._make_booking(package=self.package)
        booking.action_confirm()
        booking.action_check_in()

        pool_amenity = self.env['hotel.amenity'].create({
            'name': 'Test Pool Facility',
            'is_chargeable': True,
            'product_id': self.product_pool.id,
            'charge_unit': 'per_hour',
            'price': 500.0,
        })
        usage = self.env['hotel.facility.usage'].create({
            'property_id': self.property.id,
            'room_id': self.rooms[0].id,
            'booking_id': booking.id,
            'amenity_id': pool_amenity.id,
            'usage_date': self.saturday,
            'hours_used': 2.5,
        })
        usage._claim_entitlement()
        self.assertTrue(usage.entitlement_id)
        self.assertEqual(
            usage.billable_quantity, 1.5,
            "2.5 hours used less the 1 free hour",
        )
        usage.action_confirm()
        self.assertEqual(usage.free_hours_applied, 1.0)
        self.assertEqual(usage.amount_total, 750.0)

    def test_regeneration_keeps_consumed_rows(self):
        """Re-confirming must not hand out a second free breakfast."""
        booking = self._make_booking(package=self.package)
        booking.action_confirm()
        ent = booking.entitlement_ids.filtered(
            lambda e: e.product_id == self.product_breakfast
        )[:1]
        ent.consume(quantity=1.0)
        consumed_id = ent.id

        booking._generate_entitlements()
        self.assertTrue(
            ent.exists(), "A partly used entitlement survives regeneration",
        )
        self.assertEqual(ent.id, consumed_id)
        self.assertEqual(ent.qty_consumed, 1.0)

    def test_checkout_expires_unused_entitlements(self):
        booking = self._make_booking(package=self.package)
        booking.action_confirm()
        booking.action_check_in()
        booking._do_check_out()
        self.assertTrue(
            all(e.state == 'expired' for e in booking.entitlement_ids),
            "Nothing carries over after the guest leaves",
        )

    def test_find_for_order_matches_product_and_date(self):
        booking = self._make_booking(package=self.package)
        booking.action_confirm()
        Ent = self.env['hotel.entitlement']
        found = Ent.find_for_order(
            booking, self.product_breakfast, self.saturday + timedelta(days=1),
        )
        self.assertTrue(found)
        self.assertFalse(
            Ent.find_for_order(booking, self.product_breakfast, self.saturday),
            "There is no breakfast entitlement on the arrival day",
        )
