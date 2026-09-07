# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import HotelCommon, next_weekday


@tagged('post_install', '-at_install')
class TestPricing(HotelCommon):

    def test_season_weekday_mask(self):
        """A night belongs to the season whose weekday mask covers it."""
        Season = self.env['hotel.season']
        saturday = self.saturday
        sunday = saturday + timedelta(days=1)

        self.assertEqual(
            Season._resolve_for_date(self.property.id, saturday),
            self.season_weekend,
            "Saturday should resolve to the weekend season",
        )
        self.assertEqual(
            Season._resolve_for_date(self.property.id, sunday),
            self.season_weekday,
            "Sunday should resolve to the weekday season",
        )

    def test_public_holiday_beats_weekday(self):
        """A holiday on a weekday is priced as a weekend.

        This is the whole reason holidays are a separate table: a national
        holiday falling on a Tuesday must not get the quiet-weekday rate.
        """
        Season = self.env['hotel.season']
        tuesday = next_weekday(self.saturday, 1)
        self.assertEqual(
            Season._resolve_for_date(self.property.id, tuesday),
            self.season_weekday,
            "An ordinary Tuesday is a weekday",
        )

        self.env['hotel.public.holiday'].create({
            'name': 'Test National Holiday',
            'date': tuesday,
            'property_id': self.property.id,
        })
        self.assertEqual(
            Season._resolve_for_date(self.property.id, tuesday),
            self.season_weekend,
            "Once marked a holiday, the same Tuesday prices as a weekend",
        )

    def test_nightly_prices_cross_rate_boundary(self):
        """A stay spanning two rates is priced per night, not averaged.

        Reproduces the quote the client was actually given: a Saturday night at
        40% off and a Sunday night at 50% off a 10,000 rack rate, quoted as
        "6,000 + 5,000 = 11,000".
        """
        nights = self.env['hotel.rate.plan'].resolve_nightly_prices(
            self.room_type, self.saturday, self.saturday + timedelta(days=2),
        )
        self.assertEqual(len(nights), 2)
        self.assertEqual(nights[0]['price_unit'], 6000.0, "Saturday: 40% off")
        self.assertEqual(nights[1]['price_unit'], 5000.0, "Sunday: 50% off")
        self.assertEqual(sum(n['price_unit'] for n in nights), 11000.0)

    def test_no_plan_falls_back_to_rack_rate(self):
        """With every plan archived, the rack rate applies."""
        (self.plan_weekend | self.plan_weekday).write({'active': False})
        nights = self.env['hotel.rate.plan'].resolve_nightly_prices(
            self.room_type, self.saturday, self.saturday + timedelta(days=1),
        )
        self.assertEqual(nights[0]['price_unit'], 10000.0)

    def test_plan_priority_wins(self):
        """When two plans match a night, the higher priority is used."""
        self.env['hotel.rate.plan'].create({
            'name': 'Flash sale',
            'property_id': self.property.id,
            'room_type_id': self.room_type.id,
            'pricing_mode': 'fixed',
            'price': 3333.0,
            'priority': 99,
        })
        nights = self.env['hotel.rate.plan'].resolve_nightly_prices(
            self.room_type, self.saturday, self.saturday + timedelta(days=1),
        )
        self.assertEqual(nights[0]['price_unit'], 3333.0)

    def test_min_nights_excludes_short_stays(self):
        """A plan with a minimum stay does not apply to a shorter one."""
        self.plan_weekend.min_nights = 3
        one_night = self.env['hotel.rate.plan'].resolve_nightly_prices(
            self.room_type, self.saturday, self.saturday + timedelta(days=1),
        )
        self.assertEqual(
            one_night[0]['price_unit'], 10000.0,
            "A one-night stay misses the three-night plan and pays rack rate",
        )
        three_nights = self.env['hotel.rate.plan'].resolve_nightly_prices(
            self.room_type, self.saturday, self.saturday + timedelta(days=3),
        )
        self.assertEqual(three_nights[0]['price_unit'], 6000.0)

    def test_zero_length_stay_prices_nothing(self):
        self.assertEqual(
            self.env['hotel.rate.plan'].resolve_nightly_prices(
                self.room_type, self.saturday, self.saturday,
            ),
            [],
        )

    def test_discount_bounds_enforced(self):
        with self.assertRaises(ValidationError):
            self.plan_weekend.discount_percent = 140.0

    def test_child_policy_bands_cannot_overlap(self):
        """Overlapping bands would make a child's charge ambiguous."""
        with self.assertRaises(ValidationError):
            self.env['hotel.child.policy'].create({
                'property_id': self.property.id,
                'age_from': 4, 'age_to': 8,
                'charge_mode': 'fixed', 'amount': 500.0,
                'product_id': self.product_child.id,
            })

    def test_child_charge_per_band(self):
        Policy = self.env['hotel.child.policy']
        extra_adult = self.room_type.extra_adult_price
        self.assertEqual(
            Policy.resolve_for_age(self.property.id, 3)
            .charge_per_night(extra_adult), 0.0,
            "Under six is free",
        )
        self.assertEqual(
            Policy.resolve_for_age(self.property.id, 8)
            .charge_per_night(extra_adult), 1000.0,
            "Six to ten is the flat amount",
        )
        self.assertEqual(
            Policy.resolve_for_age(self.property.id, 14)
            .charge_per_night(extra_adult), extra_adult,
            "Over ten is charged as an adult",
        )
