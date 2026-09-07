# -*- coding: utf-8 -*-
from datetime import date, datetime, timedelta

from odoo.tests import TransactionCase


def next_weekday(start, weekday):
    """The first date on or after ``start`` falling on ``weekday`` (Mon=0)."""
    d = start
    while d.weekday() != weekday:
        d += timedelta(days=1)
    return d


class BackOfficeTourGuard:
    """Shared by every ``HttpCase`` that drives an OWL client action.

    `website_address_autocomplete` is `auto_install` on `website` — which
    this module depends on, so it is always present — and puts
    `static/tests/**/*.js` into `web.assets_tests`. That file imports
    `@website_sale/js/tours/tour_utils`, but the module does not depend on
    `website_sale`. With `website_sale` absent the bundle has a dangling
    import.

    That is survivable on the front end and fatal in the back office, because
    core loads the same bundle two different ways (see
    `web/views/webclient_templates.xml`): the website layout passes
    `ignore_missing_deps="True"`, the web client does not. So this module's
    website tours pass in exactly the database where a back-office tour
    cannot even boot.

    This is a core packaging defect, not one of ours, and it is not ours to
    route around by taking a dependency on eCommerce. Every back-office tour
    test calls `skip_if_assets_tests_graph_is_broken()` as its first line —
    skipping loudly beats both a red suite nobody can fix and a silent pass
    that would imply the screen was covered when no browser ever opened it.
    """

    def skip_if_assets_tests_graph_is_broken(self):
        Module = self.env['ir.module.module']
        offender = Module.search([
            ('name', '=', 'website_address_autocomplete'),
            ('state', '=', 'installed'),
        ])
        website_sale = Module.search([
            ('name', '=', 'website_sale'), ('state', '=', 'installed'),
        ])
        if offender and not website_sale:
            self.skipTest(
                "web.assets_tests has a dangling import in this database: "
                "website_address_autocomplete (auto-installed with website) "
                "imports @website_sale/js/tours/tour_utils without depending "
                "on website_sale, and the web client loads that bundle "
                "strictly. Install website_sale to run this tour: "
                "-i dotbd_hotel_management,website_sale"
            )


class HotelCommon(TransactionCase):
    """A small property built from scratch.

    Deliberately not the demo data: tests that depend on demo records break the
    moment someone edits the demo, and these assertions are about arithmetic
    that has to stay exact.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company

        Product = cls.env['product.product']
        cls.product_room = Product.create({
            'name': 'Test Room', 'type': 'service', 'list_price': 10000.0,
            'taxes_id': [(5, 0, 0)],
        })
        cls.product_extra_adult = Product.create({
            'name': 'Test Extra Adult', 'type': 'service',
            'list_price': 2500.0, 'taxes_id': [(5, 0, 0)],
        })
        cls.product_extra_bed = Product.create({
            'name': 'Test Extra Bed', 'type': 'service',
            'list_price': 1500.0, 'taxes_id': [(5, 0, 0)],
        })
        cls.product_child = Product.create({
            'name': 'Test Child', 'type': 'service', 'list_price': 1000.0,
            'taxes_id': [(5, 0, 0)],
        })
        cls.product_breakfast = Product.create({
            'name': 'Test Breakfast', 'type': 'service', 'list_price': 800.0,
            'taxes_id': [(5, 0, 0)],
        })
        cls.product_pool = Product.create({
            'name': 'Test Pool', 'type': 'service', 'list_price': 500.0,
            'taxes_id': [(5, 0, 0)],
        })
        cls.product_deposit = Product.create({
            'name': 'Test Deposit', 'type': 'service', 'taxes_id': [(5, 0, 0)],
        })
        cls.product_late = Product.create({
            'name': 'Test Late Checkout', 'type': 'service',
            'list_price': 500.0, 'taxes_id': [(5, 0, 0)],
        })
        cls.product_laundry = Product.create({
            'name': 'Test Laundry', 'type': 'service', 'taxes_id': [(5, 0, 0)],
        })

        cls.property = cls.env['hotel.property'].create({
            'name': 'Test Resort',
            'code': 'TST',
            'company_id': cls.company.id,
            'checkin_time': 14.0,
            'checkout_time': 12.0,
            'deposit_percent': 50.0,
            'late_checkout_mode': 'hourly',
            'late_checkout_grace_hours': 1.0,
            'late_checkout_rate': 500.0,
            'late_checkout_product_id': cls.product_late.id,
            'deposit_product_id': cls.product_deposit.id,
            'child_free_age_limit': 5,
        })

        cls.floor = cls.env['hotel.floor'].create({
            'name': 'First Floor', 'number': 1, 'property_id': cls.property.id,
        })

        cls.room_type = cls.env['hotel.room.type'].create({
            'name': 'Test Sea View',
            'code': 'TSV',
            'property_id': cls.property.id,
            'product_id': cls.product_room.id,
            'rack_rate': 10000.0,
            'base_adults': 2,
            'max_adults': 3,
            'max_children': 2,
            'extra_adult_price': 2500.0,
            'extra_adult_product_id': cls.product_extra_adult.id,
            'extra_bed_price': 1500.0,
            'extra_bed_product_id': cls.product_extra_bed.id,
        })

        cls.rooms = cls.env['hotel.room'].create([
            {
                'name': f'10{i}',
                'property_id': cls.property.id,
                'floor_id': cls.floor.id,
                'room_type_id': cls.room_type.id,
            }
            for i in range(1, 4)
        ])

        # Bangladeshi pattern: weekend is Thu-Sat, weekdays Sun-Wed.
        cls.season_weekend = cls.env['hotel.season'].create({
            'name': 'Weekend',
            'property_id': cls.property.id,
            'season_type': 'on',
            'priority': 20,
            'mon': False, 'tue': False, 'wed': False, 'sun': False,
            'thu': True, 'fri': True, 'sat': True,
            'include_public_holidays': True,
        })
        cls.season_weekday = cls.env['hotel.season'].create({
            'name': 'Weekday',
            'property_id': cls.property.id,
            'season_type': 'off',
            'priority': 10,
            'mon': True, 'tue': True, 'wed': True, 'sun': True,
            'thu': False, 'fri': False, 'sat': False,
            'exclude_public_holidays': True,
        })

        cls.plan_weekend = cls.env['hotel.rate.plan'].create({
            'name': 'Weekend 40% off',
            'property_id': cls.property.id,
            'room_type_id': cls.room_type.id,
            'season_id': cls.season_weekend.id,
            'pricing_mode': 'discount',
            'discount_percent': 40.0,
            'priority': 20,
        })
        cls.plan_weekday = cls.env['hotel.rate.plan'].create({
            'name': 'Weekday 50% off',
            'property_id': cls.property.id,
            'room_type_id': cls.room_type.id,
            'season_id': cls.season_weekday.id,
            'pricing_mode': 'discount',
            'discount_percent': 50.0,
            'priority': 10,
        })

        # Child bands: free under 6, flat 1,000 to 10, adult beyond.
        cls.env['hotel.child.policy'].create([
            {
                'property_id': cls.property.id, 'age_from': 0, 'age_to': 5,
                'charge_mode': 'free',
            },
            {
                'property_id': cls.property.id, 'age_from': 6, 'age_to': 10,
                'charge_mode': 'fixed', 'amount': 1000.0,
                'product_id': cls.product_child.id,
            },
            {
                'property_id': cls.property.id, 'age_from': 11, 'age_to': 17,
                'charge_mode': 'as_adult',
                'product_id': cls.product_extra_adult.id,
            },
        ])

        cls.package = cls.env['hotel.package'].create({
            'name': 'Test Couple Package',
            'property_id': cls.property.id,
            'price_mode': 'included',
            'line_ids': [
                (0, 0, {
                    'product_id': cls.product_breakfast.id,
                    'name': 'Breakfast',
                    'qty_basis': 'per_person',
                    'quantity': 1,
                    'day_rule': 'from_second_day',
                    'discount_percent': 100.0,
                }),
                (0, 0, {
                    'product_id': cls.product_pool.id,
                    'name': 'Pool',
                    'qty_basis': 'per_person',
                    'quantity': 1,
                    'day_rule': 'all_nights',
                    'discount_percent': 100.0,
                    'free_hours': 1.0,
                }),
            ],
        })

        # A Saturday, so a two-night stay crosses into the weekday rate.
        cls.saturday = next_weekday(date.today() + timedelta(days=30), 5)
        cls.monday_after = cls.saturday + timedelta(days=2)

    def _make_booking(self, adults=2, children=0, child_ages=(),
                      date_from=None, date_to=None, room=None, package=None):
        date_from = date_from or self.saturday
        date_to = date_to or self.monday_after
        room = room if room is not None else self.rooms[0]
        return self.env['hotel.booking'].create({
            'property_id': self.property.id,
            'booking_source': 'phone',
            'guest_name': 'Test Guest',
            'guest_mobile': '01700000000',
            'arrival': datetime.combine(date_from, datetime.min.time()).replace(hour=14),
            'departure': datetime.combine(date_to, datetime.min.time()).replace(hour=12),
            'adults': adults,
            'children': children,
            'child_age_ids': [(0, 0, {'age': a}) for a in child_ages],
            'line_ids': [(0, 0, {
                'room_type_id': self.room_type.id,
                'room_id': room.id if room else False,
                'date_from': date_from,
                'date_to': date_to,
                'adults': adults,
                'children': children,
                'package_id': (package or self.env['hotel.package']).id or False,
            })],
        })
