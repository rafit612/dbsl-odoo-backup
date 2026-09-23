# -*- coding: utf-8 -*-
import logging
from datetime import date, datetime, timedelta
from urllib.parse import quote

from odoo import fields, http
from odoo.exceptions import AccessError, ValidationError
from odoo.http import request

_logger = logging.getLogger(__name__)

# A guest cannot ask for an unbounded stay, and the availability sweep is
# bounded so a crafted query cannot walk the whole rate calendar.
MAX_NIGHTS = 60
MAX_CALENDAR_DAYS = 92


class WebsiteHotel(http.Controller):
    """Public booking flow.

    Every route here is reachable by anyone, so nothing trusts a bare id from
    the query string. A booking is only ever addressed by its id *plus* its
    access token, or found by a reference the guest was given together with a
    contact detail only they would know.
    """

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _get_property(self, property_id=None):
        Property = request.env['hotel.property'].sudo()
        if property_id:
            prop = Property.browse(int(property_id)).exists()
            if prop and prop.website_published:
                return prop
        return Property.search([('website_published', '=', True)], limit=1)

    @staticmethod
    def _parse_date(value):
        if not value:
            return None
        if isinstance(value, date):
            return value
        for fmt in ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y'):
            try:
                return datetime.strptime(value.strip(), fmt).date()
            except (ValueError, AttributeError):
                continue
        return None

    def _validate_stay(self, date_from, date_to):
        """Return an error message, or ``None`` when the dates are usable."""
        today = fields.Date.context_today(request.env.user)
        if not date_from or not date_to:
            return request.env._("Please choose an arrival and a departure date.")
        if date_to <= date_from:
            return request.env._("The departure date must be after the arrival date.")
        if date_from < today:
            return request.env._("The arrival date cannot be in the past.")
        if (date_to - date_from).days > MAX_NIGHTS:
            return request.env._(
                "Stays longer than %(max)s nights cannot be booked online. "
                "Please contact us directly.", max=MAX_NIGHTS,
            )
        return None

    def _get_booking_from_token(self, booking_id, access_token):
        """Load a booking only when the caller holds its token."""
        booking = request.env['hotel.booking'].sudo().browse(
            int(booking_id)
        ).exists()
        if not booking or not access_token:
            raise AccessError(request.env._("This reservation could not be found."))
        if not booking.access_token or booking.access_token != access_token:
            raise AccessError(request.env._("This reservation could not be found."))
        return booking

    # ------------------------------------------------------------------
    # Landing
    # ------------------------------------------------------------------
    @http.route('/hotel', type='http', auth='public', website=True,
                sitemap=True)
    def hotel_home(self, **kwargs):
        properties = request.env['hotel.property'].sudo().search([
            ('website_published', '=', True),
        ])
        if not properties:
            return request.render(
                'dotbd_hotel_management.website_hotel_unavailable', {},
            )
        prop = self._get_property(kwargs.get('property_id'))
        room_types = request.env['hotel.room.type'].sudo().search([
            ('property_id', '=', prop.id),
            ('website_published', '=', True),
        ])
        packages = request.env['hotel.package'].sudo().search([
            ('property_id', '=', prop.id),
            ('website_published', '=', True),
        ])
        return request.render('dotbd_hotel_management.website_hotel_home', {
            'properties': properties,
            'hotel_property': prop,
            'room_types': room_types,
            'packages': packages,
            'today': fields.Date.context_today(request.env.user),
        })

    # ------------------------------------------------------------------
    # Packages
    # ------------------------------------------------------------------
    @http.route('/hotel/packages', type='http', auth='public', website=True,
                sitemap=True)
    def hotel_packages(self, property_id=None, **kwargs):
        prop = self._get_property(property_id)
        if not prop or not prop.website_show_packages:
            return request.render(
                'dotbd_hotel_management.website_hotel_unavailable', {},
            )
        packages = request.env['hotel.package'].sudo().search([
            ('property_id', '=', prop.id),
            ('website_published', '=', True),
        ])
        return request.render('dotbd_hotel_management.website_hotel_packages', {
            'hotel_property': prop,
            'packages': packages,
        })

    # ------------------------------------------------------------------
    # Availability
    # ------------------------------------------------------------------
    @http.route('/hotel/availability', type='http', auth='public',
                website=True, sitemap=False)
    def hotel_availability(self, property_id=None, date_from=None,
                           date_to=None, adults='2', children='0', **kwargs):
        prop = self._get_property(property_id)
        if not prop:
            return request.redirect('/hotel')

        arrival = self._parse_date(date_from)
        departure = self._parse_date(date_to)
        try:
            adults = max(int(adults or 2), 1)
            children = max(int(children or 0), 0)
        except (TypeError, ValueError):
            adults, children = 2, 0

        error = self._validate_stay(arrival, departure)
        values = {
            'hotel_property': prop,
            'date_from': arrival,
            'date_to': departure,
            'adults': adults,
            'children': children,
            'error': error,
            'results': [],
            'nights': 0,
            'today': fields.Date.context_today(request.env.user),
        }
        if error:
            return request.render(
                'dotbd_hotel_management.website_hotel_availability', values,
            )

        values['nights'] = (departure - arrival).days
        values['results'] = self._build_availability(
            prop, arrival, departure, adults, children,
        )
        return request.render(
            'dotbd_hotel_management.website_hotel_availability', values,
        )

    def _build_availability(self, prop, arrival, departure, adults, children):
        """Available room types with real per-night pricing.

        Prices come from the same resolver the front desk uses, so the figure a
        guest sees online is the figure the desk would quote on the phone.
        """
        Room = request.env['hotel.room'].sudo()
        RatePlan = request.env['hotel.rate.plan'].sudo()
        Package = request.env['hotel.package'].sudo()

        counts = Room._get_available_type_counts(
            prop.id, arrival, departure, adults=adults, children=children,
        )
        if not counts:
            return []

        room_types = request.env['hotel.room.type'].sudo().browse(
            list(counts)
        ).filtered('website_published')

        results = []
        for room_type in room_types:
            nights = RatePlan.resolve_nightly_prices(
                room_type, arrival, departure, booking_source='website',
            )
            total = sum(n['price_unit'] for n in nights)
            rack_total = room_type.rack_rate * len(nights)

            extra_adults = max(adults - room_type.base_adults, 0)
            extra_total = (
                extra_adults * room_type.extra_adult_price * len(nights)
            )

            packages = Package.search([
                ('property_id', '=', prop.id),
                ('website_published', '=', True),
            ]).filtered(
                lambda p: p.is_available_for(room_type, arrival, departure)
            )

            results.append({
                'room_type': room_type,
                'available': counts.get(room_type.id, 0),
                'nights': nights,
                'night_count': len(nights),
                'total': total,
                'rack_total': rack_total,
                'saving': max(rack_total - total, 0.0),
                'extra_adults': extra_adults,
                'extra_total': extra_total,
                'grand_total': total + extra_total,
                'packages': packages,
                'offer_names': sorted({
                    plan.note
                    for plan in request.env['hotel.rate.plan'].sudo().browse(
                        [n['rate_plan_id'] for n in nights if n['rate_plan_id']]
                    )
                    if plan.note
                }),
            })
        results.sort(key=lambda r: r['total'])
        return results

    @http.route('/hotel/availability/calendar', type='jsonrpc',
                auth='public', website=True)
    def hotel_availability_calendar(self, property_id=None, month=None,
                                    room_type_id=None, **kwargs):
        """Per-day price and availability, for the calendar widget.

        Bounded to roughly three months per call so the endpoint cannot be used
        to dump the whole rate calendar in one request.
        """
        prop = self._get_property(property_id)
        if not prop:
            return {'days': []}

        start = self._parse_date(month) or fields.Date.context_today(
            request.env.user
        ).replace(day=1)
        end = min(
            start + timedelta(days=MAX_CALENDAR_DAYS),
            start + timedelta(days=62),
        )

        Room = request.env['hotel.room'].sudo()
        RatePlan = request.env['hotel.rate.plan'].sudo()
        room_types = request.env['hotel.room.type'].sudo().search([
            ('property_id', '=', prop.id),
            ('website_published', '=', True),
        ] + ([('id', '=', int(room_type_id))] if room_type_id else []))
        if not room_types:
            return {'days': []}

        # Sellable stock for these room types, so the widget can tell "a few
        # rooms left" from "every last one is taken" instead of just
        # available-vs-not. Room count does not change day to day, so one
        # query covers the whole range.
        total = Room.search_count([
            ('property_id', '=', prop.id),
            ('active', '=', True),
            ('status', '!=', 'out_of_order'),
            ('room_type_id', 'in', room_types.ids),
        ])

        days = []
        current = start
        while current < end:
            nxt = current + timedelta(days=1)
            counts = Room._get_available_type_counts(prop.id, current, nxt)
            cheapest = None
            for room_type in room_types:
                if not counts.get(room_type.id):
                    continue
                priced = RatePlan.resolve_nightly_prices(
                    room_type, current, nxt, booking_source='website',
                )
                if priced:
                    price = priced[0]['price_unit']
                    if cheapest is None or price < cheapest:
                        cheapest = price
            days.append({
                'date': current.isoformat(),
                'available': sum(counts.values()),
                'total': total,
                'price': cheapest,
            })
            current = nxt
        return {'days': days, 'currency': prop.currency_id.symbol}

    # ------------------------------------------------------------------
    # Room detail
    # ------------------------------------------------------------------
    @http.route('/hotel/room/<int:room_type_id>', type='http', auth='public',
                website=True, sitemap=True)
    def hotel_room_detail(self, room_type_id, date_from=None, date_to=None,
                          **kwargs):
        """Room detail page.

        Takes a plain id and resolves it here rather than using the
        ``<model(...)>`` converter, because that converter access-checks as the
        visitor and would need public read rights on the room catalogue. Every
        read on this page is already elevated and gated on ``website_published``,
        so an anonymous visitor sees exactly the published rooms and nothing
        else — no extra access rules to get wrong.
        """
        room_type = request.env['hotel.room.type'].sudo().browse(
            room_type_id
        ).exists()
        if not room_type or not room_type.website_published:
            return request.redirect('/hotel')
        arrival = self._parse_date(date_from)
        departure = self._parse_date(date_to)

        nights = []
        total = 0.0
        available = None
        if arrival and departure and not self._validate_stay(arrival, departure):
            nights = request.env['hotel.rate.plan'].sudo(
            ).resolve_nightly_prices(
                room_type, arrival, departure, booking_source='website',
            )
            total = sum(n['price_unit'] for n in nights)
            available = len(request.env['hotel.room'].sudo()._get_available(
                room_type.property_id.id, arrival, departure,
                room_type_id=room_type.id,
            ))

        return request.render('dotbd_hotel_management.website_hotel_room', {
            'room_type': room_type,
            'hotel_property': room_type.property_id,
            'date_from': arrival,
            'date_to': departure,
            'nights': nights,
            'total': total,
            'available': available,
            'today': fields.Date.context_today(request.env.user),
            'media_slides': self._room_media_slides(room_type),
        })

    def _room_media_slides(self, room_type):
        """Photos and videos, in one ordered list, for the gallery slider.

        Built here rather than in QWeb: a slide needs one of two different
        shapes (an image src, or a video embed url) depending on its kind,
        and juggling that branching in a template is worse than handing the
        template an already-uniform list to loop over.
        """
        slides = []
        if room_type.image_1920:
            slides.append({
                'kind': 'image',
                'src': f'/web/image/hotel.room.type/{room_type.id}/image_1920/1200x700',
                'alt': room_type.name,
            })
        for img in room_type.image_ids:
            slides.append({
                'kind': 'image',
                'src': f'/web/image/hotel.room.type.image/{img.id}/image_1920/1200x700',
                'alt': img.name or room_type.name,
            })
        if room_type.video_embed_url:
            slides.append({'kind': 'video', 'embed_url': room_type.video_embed_url})
        for vid in room_type.video_ids:
            if vid.video_embed_url:
                slides.append({'kind': 'video', 'embed_url': vid.video_embed_url})
        return slides

    # ------------------------------------------------------------------
    # Booking form
    # ------------------------------------------------------------------
    @http.route('/hotel/book', type='http', auth='public', website=True,
                sitemap=False)
    def hotel_book_form(self, room_type_id=None, date_from=None, date_to=None,
                        adults='2', children='0', package_id=None, **kwargs):
        room_type = request.env['hotel.room.type'].sudo().browse(
            int(room_type_id) if room_type_id else 0
        ).exists()
        if not room_type or not room_type.website_published:
            return request.redirect('/hotel')

        arrival = self._parse_date(date_from)
        departure = self._parse_date(date_to)
        error = self._validate_stay(arrival, departure)
        if error:
            return request.redirect('/hotel/availability')

        prop = room_type.property_id
        try:
            adults = max(int(adults or 2), 1)
            children = max(int(children or 0), 0)
        except (TypeError, ValueError):
            adults, children = 2, 0

        nights = request.env['hotel.rate.plan'].sudo().resolve_nightly_prices(
            room_type, arrival, departure, booking_source='website',
        )
        package = request.env['hotel.package'].sudo().browse(
            int(package_id) if package_id else 0
        ).exists()

        return request.render('dotbd_hotel_management.website_hotel_book', {
            'hotel_property': prop,
            'room_type': room_type,
            'date_from': arrival,
            'date_to': departure,
            'adults': adults,
            'children': children,
            'nights': nights,
            'total': sum(n['price_unit'] for n in nights),
            'package': package,
            'form_fields': request.env['hotel.website.field'].sudo(
            ).get_form_config(prop.id),
            'countries': request.env['res.country'].sudo().search([]),
            'errors': {},
            'values': {},
        })

    @http.route('/hotel/book/submit', type='http', auth='public',
                website=True, methods=['POST'], csrf=True)
    def hotel_book_submit(self, **post):
        """Create the reservation and send the guest to pay the deposit.

        The booking is created in ``pending_payment``, not ``confirmed``: the
        room is not held until the advance actually clears, which is how the
        hotel already works over the phone.
        """
        room_type = request.env['hotel.room.type'].sudo().browse(
            int(post.get('room_type_id') or 0)
        ).exists()
        arrival = self._parse_date(post.get('date_from'))
        departure = self._parse_date(post.get('date_to'))

        if not room_type or self._validate_stay(arrival, departure):
            return request.redirect('/hotel/availability')

        prop = room_type.property_id
        try:
            adults = max(int(post.get('adults') or 2), 1)
            children = max(int(post.get('children') or 0), 0)
        except (TypeError, ValueError):
            adults, children = 2, 0

        # The property decides which fields are compulsory.
        errors = request.env['hotel.website.field'].sudo().validate_submission(
            post, prop.id,
        )

        # Capacity and availability are checked again here: the form may have
        # been sitting open while someone else booked the last room.
        rooms = request.env['hotel.room'].sudo()._get_available(
            prop.id, arrival, departure, room_type_id=room_type.id,
            adults=adults, children=children,
        )
        if not rooms:
            errors['availability'] = request.env._(
                "That room type has just been taken for those dates. Please "
                "choose different dates or another room."
            )
        if adults > room_type.max_adults:
            errors['adults'] = request.env._(
                "%(type)s takes at most %(max)s adults.",
                type=room_type.name, max=room_type.max_adults,
            )

        if errors:
            nights = request.env['hotel.rate.plan'].sudo(
            ).resolve_nightly_prices(
                room_type, arrival, departure, booking_source='website',
            )
            return request.render('dotbd_hotel_management.website_hotel_book', {
                'hotel_property': prop,
                'room_type': room_type,
                'date_from': arrival,
                'date_to': departure,
                'adults': adults,
                'children': children,
                'nights': nights,
                'total': sum(n['price_unit'] for n in nights),
                'package': request.env['hotel.package'].sudo().browse(
                    int(post.get('package_id') or 0)
                ).exists(),
                'form_fields': request.env['hotel.website.field'].sudo(
                ).get_form_config(prop.id),
                'countries': request.env['res.country'].sudo().search([]),
                'errors': errors,
                'values': post,
            })

        booking = self._create_website_booking(
            prop, room_type, rooms[0], arrival, departure, adults, children, post,
        )
        # The confirmation page, not the payment page: a guest who would
        # rather call or WhatsApp to confirm than pay online needs to see
        # that choice before being pushed straight into a payment gateway.
        # It links onward to /pay for whoever does want to pay immediately.
        return request.redirect(
            f"/hotel/booking/{booking.id}/confirmation?access_token={booking.access_token}"
        )

    def _create_website_booking(self, prop, room_type, room, arrival,
                                departure, adults, children, post):
        """Build the booking from a validated form submission."""
        Booking = request.env['hotel.booking'].sudo()

        child_ages = []
        for index in range(children):
            raw = post.get(f'child_age_{index}')
            try:
                age = max(int(raw), 0) if raw else 0
            except (TypeError, ValueError):
                age = 0
            child_ages.append((0, 0, {'age': age}))

        arrival_dt = datetime.combine(
            arrival, datetime.min.time(),
        ).replace(hour=int(prop.checkin_time), minute=0)
        departure_dt = datetime.combine(
            departure, datetime.min.time(),
        ).replace(hour=int(prop.checkout_time), minute=0)

        package_id = post.get('package_id')
        package = request.env['hotel.package'].sudo().browse(
            int(package_id) if package_id else 0
        ).exists()
        if package and not package.is_available_for(room_type, arrival, departure):
            package = package.browse()

        booking = Booking.create({
            'property_id': prop.id,
            'booking_source': 'website',
            'guest_name': (post.get('guest_name') or '').strip(),
            'guest_email': (post.get('guest_email') or '').strip(),
            'guest_mobile': (post.get('guest_mobile') or '').strip(),
            'guest_address': post.get('guest_address'),
            'guest_city': post.get('guest_city'),
            'guest_zip': post.get('guest_zip'),
            'guest_country_id': (
                int(post['guest_country_id'])
                if post.get('guest_country_id') else False
            ),
            'guest_nid': post.get('guest_nid'),
            'arrival_flight': post.get('arrival_flight'),
            'remarks': post.get('remarks'),
            'arrival': arrival_dt,
            'departure': departure_dt,
            'adults': adults,
            'children': children,
            'child_age_ids': child_ages,
            'deposit_percent': package.deposit_percent or prop.deposit_percent,
            'line_ids': [(0, 0, {
                'room_type_id': room_type.id,
                'room_id': room.id,
                'date_from': arrival,
                'date_to': departure,
                'adults': adults,
                'children': children,
                'package_id': package.id or False,
            })],
        })
        booking.action_request_deposit()
        _logger.info(
            "Website booking %s created for %s (%s)",
            booking.name, booking.guest_name, booking.guest_mobile,
        )
        return booking

    # ------------------------------------------------------------------
    # Deposit payment
    # ------------------------------------------------------------------
    @http.route('/hotel/booking/<int:booking_id>/pay', type='http',
                auth='public', website=True, sitemap=False)
    def hotel_booking_pay(self, booking_id, access_token=None, **kwargs):
        try:
            booking = self._get_booking_from_token(booking_id, access_token)
        except AccessError:
            return request.render(
                'dotbd_hotel_management.website_hotel_not_found', {},
            )
        return request.render('dotbd_hotel_management.website_hotel_pay', {
            'booking': booking,
            'hotel_property': booking.property_id,
            'access_token': access_token,
            'error': None,
        })

    @http.route('/hotel/booking/<int:booking_id>/confirmation', type='http',
                auth='public', website=True, sitemap=False)
    def hotel_booking_confirmation(self, booking_id, access_token=None,
                                   **kwargs):
        try:
            booking = self._get_booking_from_token(booking_id, access_token)
        except AccessError:
            return request.render(
                'dotbd_hotel_management.website_hotel_not_found', {},
            )
        prop = booking.property_id
        whatsapp_url = None
        if prop.whatsapp_number:
            text = request.env._(
                "Hi, I would like to confirm reservation %(ref)s",
                ref=booking.name,
            )
            whatsapp_url = (
                f"https://wa.me/{prop.whatsapp_number}?text={quote(text)}"
            )
        return request.render(
            'dotbd_hotel_management.website_hotel_confirmation', {
                'booking': booking,
                'hotel_property': prop,
                'access_token': access_token,
                'whatsapp_url': whatsapp_url,
            },
        )

    # ------------------------------------------------------------------
    # Corporate booking inquiry
    # ------------------------------------------------------------------
    @http.route('/hotel/corporate', type='http', auth='public',
                website=True, sitemap=True)
    def hotel_corporate_form(self, **kwargs):
        properties = request.env['hotel.property'].sudo().search([
            ('website_published', '=', True),
        ])
        if not properties:
            return request.render(
                'dotbd_hotel_management.website_hotel_unavailable', {},
            )
        return request.render(
            'dotbd_hotel_management.website_hotel_corporate', {
                'properties': properties,
                'errors': {}, 'values': {}, 'submitted': False,
            },
        )

    @http.route('/hotel/corporate/submit', type='http', auth='public',
                website=True, methods=['POST'], csrf=True)
    def hotel_corporate_submit(self, **post):
        """Log a corporate lead for staff to follow up on.

        No room is assigned and nothing is invoiced here: a conference or a
        block of rooms for an event is a conversation, not a form a computer
        can price. This just gets the request in front of the right person
        instead of sitting in an inbox -- a draft booking, findable from the
        exact same Bookings list staff already use, with an activity so it
        does not go unnoticed.
        """
        properties = request.env['hotel.property'].sudo().search([
            ('website_published', '=', True),
        ])
        if not properties:
            return request.render(
                'dotbd_hotel_management.website_hotel_unavailable', {},
            )

        prop = properties.filtered(
            lambda p: p.id == int(post.get('property_id') or 0)
        ) or properties[:1]

        company_name = (post.get('company_name') or '').strip()
        contact_name = (post.get('contact_name') or '').strip()
        contact_email = (post.get('contact_email') or '').strip()
        contact_mobile = (post.get('contact_mobile') or '').strip()
        arrival = self._parse_date(post.get('date_from'))
        departure = self._parse_date(post.get('date_to'))

        errors = {}
        if not company_name:
            errors['company_name'] = request.env._("Company name is required.")
        if not contact_name:
            errors['contact_name'] = request.env._("Contact name is required.")
        if not contact_email and not contact_mobile:
            errors['contact_email'] = request.env._(
                "Give us an email or a mobile number to reach you on."
            )
        date_error = self._validate_stay(arrival, departure)
        if date_error:
            errors['dates'] = date_error

        if errors:
            return request.render(
                'dotbd_hotel_management.website_hotel_corporate', {
                    'properties': properties, 'errors': errors,
                    'values': post, 'submitted': False,
                },
            )

        try:
            rooms_needed = max(int(post.get('rooms_needed') or 1), 1)
        except (TypeError, ValueError):
            rooms_needed = 1
        try:
            guests_estimate = max(int(post.get('guests_estimate') or 1), 1)
        except (TypeError, ValueError):
            guests_estimate = 1

        Partner = request.env['res.partner'].sudo()
        company = Partner.search([
            ('is_company', '=', True), ('name', '=ilike', company_name),
        ], limit=1)
        if not company:
            company = Partner.create({
                'name': company_name, 'is_company': True,
                'email': contact_email, 'phone': contact_mobile,
            })

        booking = request.env['hotel.booking'].sudo().create({
            'property_id': prop.id,
            'booking_source': 'corporate',
            'corporate_partner_id': company.id,
            'guest_name': contact_name,
            'guest_email': contact_email,
            'guest_mobile': contact_mobile,
            'arrival': datetime.combine(
                arrival, datetime.min.time(),
            ).replace(hour=int(prop.checkin_time), minute=0),
            'departure': datetime.combine(
                departure, datetime.min.time(),
            ).replace(hour=int(prop.checkout_time), minute=0),
            'adults': guests_estimate,
            'remarks': request.env._(
                "Corporate inquiry from the website.\n"
                "Company: %(company)s\nRooms wanted: %(rooms)s\n"
                "Estimated guests: %(guests)s\nMessage: %(message)s",
                company=company_name, rooms=rooms_needed,
                guests=guests_estimate,
                message=(post.get('message') or '').strip() or '-',
            ),
        })
        booking.activity_schedule(
            'mail.mail_activity_data_todo',
            summary=request.env._(
                "New corporate booking inquiry from %(company)s",
                company=company_name,
            ),
            note=request.env._(
                "%(rooms)s room(s) for about %(guests)s guest(s), "
                "%(start)s to %(end)s. Contact %(contact)s.",
                rooms=rooms_needed, guests=guests_estimate,
                start=arrival, end=departure, contact=contact_name,
            ),
            # booking.user_id defaults to whoever's session created the
            # record, which for an anonymous website submission is the
            # public user -- not someone an activity should ever land on.
            user_id=request.env.ref('base.user_admin').id,
        )
        _logger.info(
            "Corporate booking inquiry %s created for %s",
            booking.name, company_name,
        )
        return request.render(
            'dotbd_hotel_management.website_hotel_corporate', {
                'properties': properties, 'errors': {}, 'values': {},
                'submitted': True, 'booking': booking,
            },
        )

    # ------------------------------------------------------------------
    # Find a booking without logging in
    # ------------------------------------------------------------------
    @http.route('/hotel/find', type='http', auth='public', website=True,
                sitemap=False)
    def hotel_find_form(self, **kwargs):
        return request.render('dotbd_hotel_management.website_hotel_find', {
            'error': None, 'values': {},
        })

    @http.route('/hotel/find/submit', type='http', auth='public',
                website=True, methods=['POST'], csrf=True)
    def hotel_find_submit(self, **post):
        """Send a guest who has lost their link back to their booking.

        Matching on the reference plus a contact detail (the same pair
        /hotel/cancel already uses) is what keeps this from being a way to
        browse strangers' reservations by guessing a reference: whoever
        submits this has to already know both.
        """
        reference = (post.get('reference') or '').strip()
        contact = (post.get('contact') or '').strip()
        booking = request.env['hotel.booking'].sudo()._find_for_guest(
            reference, contact,
        )
        if not booking:
            return request.render(
                'dotbd_hotel_management.website_hotel_find', {
                    'values': post,
                    'error': request.env._(
                        "No reservation matches that reference together with "
                        "that mobile number or email address. Please check "
                        "both, or call us."
                    ),
                },
            )
        return request.redirect(
            '/hotel/booking/%s/confirmation?access_token=%s'
            % (booking.id, booking.access_token)
        )

    # ------------------------------------------------------------------
    # Cancellation
    # ------------------------------------------------------------------
    @http.route('/hotel/cancel', type='http', auth='public', website=True,
                sitemap=False)
    def hotel_cancel_form(self, **kwargs):
        return request.render('dotbd_hotel_management.website_hotel_cancel', {
            'error': None,
            'booking': None,
            'submitted': False,
            'already': False,
            'values': {},
        })

    @http.route('/hotel/cancel/submit', type='http', auth='public',
                website=True, methods=['POST'], csrf=True)
    def hotel_cancel_submit(self, **post):
        """Register a cancellation request.

        Nothing is actually cancelled here and no refund is calculated. The
        request is parked for staff to ring the guest back, because the refund
        depends on the conversation and on how close to arrival it is. Matching
        on the reference plus a contact detail keeps a guessed reference from
        cancelling somebody else's holiday.
        """
        reference = (post.get('reference') or '').strip()
        contact = (post.get('contact') or '').strip()
        reason = (post.get('reason') or '').strip()

        booking = request.env['hotel.booking'].sudo()._find_for_guest(
            reference, contact,
        )
        values = {'values': post, 'submitted': False, 'booking': None,
                  'already': False, 'error': None}

        if not booking:
            values['error'] = request.env._(
                "No reservation matches that reference together with that "
                "mobile number or email address. Please check both, or call us."
            )
            return request.render(
                'dotbd_hotel_management.website_hotel_cancel', values,
            )

        if booking.state in ('cancelled', 'checked_out', 'done'):
            values['error'] = request.env._(
                "Reservation %(ref)s is already %(state)s and cannot be "
                "cancelled online. Please call us.",
                ref=booking.name, state=booking.state,
            )
            return request.render(
                'dotbd_hotel_management.website_hotel_cancel', values,
            )

        if booking.state == 'cancel_requested':
            values.update({
                'booking': booking,
                'submitted': True,
                'error': None,
                'already': True,
            })
            return request.render(
                'dotbd_hotel_management.website_hotel_cancel', values,
            )

        try:
            booking.action_request_cancellation(reason=reason, by='guest')
        except (ValidationError, AccessError) as exc:
            values['error'] = str(exc)
            return request.render(
                'dotbd_hotel_management.website_hotel_cancel', values,
            )

        values.update({'booking': booking, 'submitted': True, 'error': None})
        return request.render(
            'dotbd_hotel_management.website_hotel_cancel', values,
        )
