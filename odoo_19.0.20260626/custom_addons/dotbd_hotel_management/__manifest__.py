# -*- coding: utf-8 -*-
{
    'name': 'Hotel, Resort & Leisure Operations',
    'version': '19.0.1.33.0',
    'category': 'Industries/Hospitality',
    'summary': 'Rooms, spa, activities & rides, vehicles, packages, guest billing, '
               'housekeeping, POS room charge and website reservations',
    'description': """
Hotel, Resort & Leisure Operations
===================================

An operations suite for hotels and resorts, built for Odoo 19.5 -- rooms
and rates are the foundation, not the whole product: spa appointments,
activities and rides, vehicle transport, and a public booking website are
all first-class parts of the same system, not bolted on.

Front office
------------
* Room types with bed mix, capacity, amenities, photos and video
* Availability search that respects reservations, occupancy and room blocks
* One booking line per room per date range, so a guest can change room mid-stay
* Per-night rate breakdown: a stay that spans a season change prices each night
  on its own plan and shows the arithmetic
* Corporate and group bookings with a guest roster
* Configurable check-in / check-out times and deposit percentage

Pricing
-------
* Seasons built from date ranges plus a weekday mask, so weekday/weekend
  discounts and public holidays use one mechanism
* Rate plans with priority, minimum stay and either a fixed price or a
  percentage off the rack rate
* Packages whose lines carry a day rule, so complimentary breakfast can start on
  the second morning and include the checkout day
* Child policy by age band: free, fixed, percentage of adult, or as adult

Billing
-------
* A running guest bill per booking collecting every charge, whatever produced it
* Two settlement paths, both producing linked invoices: pay now, or charge to room
* Final invoice shows the paid list, the unpaid list and the total
* Late checkout billed hourly, by half day or by full day
* Per-user discount ceilings

Services
--------
* Laundry with a rate catalogue (per piece, per kg, per lot)
* Transport requests with driver slips
* Pool, gym, indoor games and parking usage, entitlement aware
* Seminar rooms and halls
* Lost item charges
* Housekeeping tasks driven by the in-room kit checklist, feeding room status

Spa, Activities & Rides
------------------------
* Spa treatments booked as therapist appointments, with an availability board
* Activities and rides sold as tickets, redeemed on the day
* Both sellable at the front desk, at the till, or standalone by a day visitor
  with no room booking at all
* Packages can include a spa treatment or an activity the same way they
  include breakfast, consumed once and never double-charged

Point of Sale
-------------
* A room screen listing rooms by floor with occupancy and balance
* Charge an order to a room, or find the guest by mobile number
* Separate tills for the restaurant, laundry, spa desk and activities counter
* Complimentary entitlements applied as a full discount and consumed once
* Room number on the receipt and the kitchen ticket
* Enabled per shop, so a bar that must be settled on the spot can opt out

Website
-------
* Date and occupancy search returning available room types with real pricing
* Room detail pages with a photo and video gallery, amenities and rules
* Spa, activities and packages each get their own storefront page, and each
  can be turned off from the property settings without touching code
* Booking form whose required fields are configured per property
* Deposit paid online through any Odoo payment provider
* Guest-initiated cancellation requests for staff to review

Multi-company
-------------
* Every booking, room, folio and service line is scoped to its company; a
  second property under a second company never shows up on the first one's
  screens

Booking API
-----------
* A per-partner API key lets a third-party booking site check availability
  and create a reservation directly, the same real pricing the website uses
* Each key is scoped to the properties it may see and book, and to the
  bookings it created itself
* Availability calendars can also be exported to or imported from Airbnb,
  Booking.com, Agoda, Vrbo, Expedia or Google Hotels over iCal
""",
    'author': 'Dot BD Solutions Limited',
    'company': 'Dot BD Solutions Limited',
    'maintainer': 'Rafiur Rahman Rafit',
    'website': 'https://dotbdsolutions.com',
    'license': 'OPL-1',
    'price': 109.99,
    'currency': 'USD',
    'depends': [
        'base',
        'mail',
        'sms',
        'product',
        'uom',
        'account',
        # payment.transaction.invoice_ids lives here; the deposit flow needs it
        'account_payment',
        'stock',
        'point_of_sale',
        'fleet',
        'website',
        'payment',
        'portal',
    ],
    'data': [
        # security groups must load before anything that references them
        'security/hotel_groups.xml',
        'security/ir.model.access.csv',
        'security/hotel_multi_company_rules.xml',

        # sequences and base data
        'data/hotel_sequence.xml',
        'data/hotel_product_data.xml',
        'data/hotel_pos_payment_method_data.xml',
        'data/hotel_website_field_data.xml',
        'data/hotel_website_menu_data.xml',
        'data/hotel_pos_config_ensure_data.xml',
        'data/hotel_notification_templates.xml',

        # configuration views
        'views/hotel_property_views.xml',
        'views/hotel_floor_views.xml',
        'views/hotel_amenity_views.xml',
        'views/hotel_bed_type_views.xml',
        'views/hotel_kit_views.xml',
        'views/hotel_room_type_views.xml',
        'views/hotel_room_views.xml',
        'views/hotel_venue_views.xml',
        'views/hotel_spa_views.xml',
        'views/hotel_activity_views.xml',

        # pricing views
        'views/hotel_season_views.xml',
        'views/hotel_public_holiday_views.xml',
        'views/hotel_rate_plan_views.xml',
        'views/hotel_child_policy_views.xml',
        'views/hotel_package_views.xml',

        # report actions before the booking form, which prints two of them
        # as header buttons — the %(xmlid)d reference resolves at data-load
        # time, so the action record has to already exist
        'report/hotel_report_actions.xml',

        # booking views
        'views/hotel_booking_views.xml',
        'views/hotel_room_block_views.xml',
        'views/hotel_entitlement_views.xml',

        # folio views
        'views/hotel_folio_views.xml',

        # service views
        'views/hotel_laundry_views.xml',
        'views/hotel_transport_views.xml',
        'views/hotel_vehicle_block_views.xml',
        'views/hotel_fleet_vehicle_views.xml',
        'views/hotel_facility_usage_views.xml',
        'views/hotel_venue_booking_views.xml',
        'views/hotel_spa_booking_views.xml',
        'views/hotel_activity_ticket_views.xml',
        'views/hotel_lost_item_views.xml',
        'views/hotel_key_card_views.xml',
        'views/hotel_housekeeping_views.xml',

        # integration views
        'views/pos_config_views.xml',
        'views/pos_order_views.xml',
        'views/res_users_views.xml',
        'views/hotel_website_field_views.xml',
        'views/hotel_ical_views.xml',
        'views/hotel_channel_partner_views.xml',

        # wizards
        'wizard/hotel_booking_cancel_views.xml',
        'wizard/hotel_channel_partner_key_wizard_views.xml',
        'wizard/hotel_check_out_views.xml',
        'wizard/hotel_demo_data_wizard_views.xml',
        'wizard/hotel_folio_split_views.xml',
        'wizard/hotel_room_move_views.xml',

        # report templates (the actions themselves loaded earlier, above)
        'report/hotel_reservation_form.xml',
        'report/hotel_folio_report.xml',
        'report/hotel_driver_slip_report.xml',
        'report/hotel_housekeeping_report.xml',
        'report/hotel_operations_reports.xml',
        'report/hotel_room_amenities_slip_report.xml',
        'report/hotel_checkout_settlement_report.xml',

        # website and guest portal
        'views/website_hotel_templates.xml',
        'views/website_recreation_templates.xml',
        'views/website_snippets_content.xml',
        'views/website_whatsapp_widget.xml',
        'views/portal_hotel_templates.xml',
        'views/portal_hotel_home_templates.xml',

        # dashboard + menus last
        'views/hotel_dashboard_views.xml',
        'views/hotel_room_map_views.xml',
        'views/hotel_availability_views.xml',
        'views/hotel_vehicle_availability_views.xml',
        'views/hotel_spa_availability_views.xml',
        'views/hotel_menus.xml',
    ],
    'demo': [
        'demo/hotel_demo.xml',
        'demo/hotel_booking_demo.xml',
        'demo/hotel_demo_guests.xml',
        'demo/hotel_demo_operations.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dotbd_hotel_management/static/src/scss/hotel_backend.scss',
            'dotbd_hotel_management/static/src/js/dashboard/**/*.js',
            'dotbd_hotel_management/static/src/js/dashboard/**/*.xml',
            'dotbd_hotel_management/static/src/js/dashboard/**/*.scss',
            'dotbd_hotel_management/static/src/js/room_map/**/*.js',
            'dotbd_hotel_management/static/src/js/room_map/**/*.xml',
            'dotbd_hotel_management/static/src/js/room_map/**/*.scss',
            'dotbd_hotel_management/static/src/js/availability/**/*.js',
            'dotbd_hotel_management/static/src/js/availability/**/*.xml',
            'dotbd_hotel_management/static/src/js/availability/**/*.scss',
            'dotbd_hotel_management/static/src/js/vehicle_availability/**/*.js',
            'dotbd_hotel_management/static/src/js/vehicle_availability/**/*.xml',
            'dotbd_hotel_management/static/src/js/vehicle_availability/**/*.scss',
            'dotbd_hotel_management/static/src/js/spa_availability/**/*.js',
            'dotbd_hotel_management/static/src/js/spa_availability/**/*.xml',
            'dotbd_hotel_management/static/src/js/spa_availability/**/*.scss',
        ],
        'web.assets_frontend': [
            'dotbd_hotel_management/static/src/scss/hotel_website.scss',
            'dotbd_hotel_management/static/src/js/website/**/*.js',
        ],
        'web.assets_tests': [
            'dotbd_hotel_management/static/tests/tours/**/*.js',
        ],
        'point_of_sale.assets_debug': [
            'dotbd_hotel_management/static/tests/tours/hotel_pos_room_tour.js',
        ],
        'point_of_sale._assets_pos': [
            'dotbd_hotel_management/static/src/js/pos/**/*.js',
            'dotbd_hotel_management/static/src/js/pos/**/*.xml',
            'dotbd_hotel_management/static/src/js/pos/**/*.scss',
        ],
    },
    'images': ['static/description/banner.png'],
    'application': True,
    'installable': True,
    'auto_install': False,
    'post_init_hook': 'post_init_hook',
}
