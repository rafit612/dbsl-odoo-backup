# -*- coding: utf-8 -*-
# Abstract mixins first: Odoo resolves _inherit as each model class is
# registered, so an abstract parent has to be imported before its users.
from . import hotel_charge_mixin
from . import hotel_discount_mixin
from . import hotel_notification_mixin
from . import hotel_video_mixin

# Configuration
from . import hotel_property
from . import hotel_floor
from . import hotel_bed_type
from . import hotel_amenity
from . import hotel_kit
from . import hotel_room_type
from . import hotel_room_type_video
from . import hotel_room
from . import hotel_venue
from . import hotel_spa
from . import hotel_activity
from . import hotel_channel_partner

# Pricing
from . import hotel_season
from . import hotel_public_holiday
from . import hotel_rate_plan
from . import hotel_child_policy
from . import hotel_package
from . import hotel_ical

# Booking
from . import hotel_room_block
from . import hotel_booking
from . import hotel_booking_line
from . import hotel_booking_guest
from . import hotel_entitlement

# Folio and money
from . import hotel_folio

# Services
from . import hotel_laundry
from . import hotel_transport
from . import hotel_vehicle_block
from . import hotel_vehicle_availability
from . import hotel_facility_usage
from . import hotel_venue_booking
from . import hotel_spa_booking
from . import hotel_spa_availability
from . import hotel_activity_ticket
from . import hotel_lost_item
from . import hotel_key_card
from . import hotel_housekeeping

# Integrations
from . import pos_config
from . import pos_payment_method
from . import pos_session
from . import pos_order
from . import pos_order_receipt
from . import res_users
from . import res_company
from . import account_move
from . import payment_transaction
from . import hotel_website_field
from . import hotel_dashboard
from . import hotel_availability
