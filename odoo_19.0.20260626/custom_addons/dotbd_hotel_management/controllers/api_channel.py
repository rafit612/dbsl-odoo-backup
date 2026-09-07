# -*- coding: utf-8 -*-
"""Outbound booking API: lets a third-party site (an OTA, a channel manager,
a partner's own booking system such as a ShareTrip- or gozayaan-style
platform) check availability and create a reservation on a property, the
same way Booking.com's own Demand API lets a connected partner sell a
property's rooms.

Deliberately kept a thin, authenticating wrapper around the *same* pricing
and booking-creation code the public website uses (``WebsiteHotel``), not a
parallel implementation: a partner must never be quoted, or able to book, a
price the website itself would not have offered for the same dates.

Authentication is a per-partner API key (``hotel.channel.partner``), sent as
``Authorization: Bearer <key>``. There is no session, no CSRF token and no
website context, so every route is declared ``type='http'`` with a manual
JSON body/response -- Odoo's own ``type='jsonrpc'`` routes speak Odoo's
JSON-RPC envelope, which a generic external integration would not expect.

This is the outbound (supply) half only: a partner calling in to sell this
property's rooms. An inbound sync (pulling reservations made on an OTA back
into Odoo) is a separate, later piece -- ``channel_partner_id`` on
``hotel.booking`` and the scoping on ``hotel.channel.partner`` are already
shaped so that sync can reuse both without rework.
"""
import logging

from odoo import http
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.http import request

from .website_hotel import WebsiteHotel

_logger = logging.getLogger(__name__)


def _safe_int(value):
    """``int(value)``, or ``None`` for anything that is not a plain integer.

    Every id in this API comes from a request an external party controls, so
    nothing here may let Python's own ``ValueError`` for a non-numeric string
    (e.g. ``room_type_id: "abc"``) surface as an unhandled 500 -- a caller
    sending malformed data should always get a clean 400 back.
    """
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class HotelBookingAPI(http.Controller):

    # ------------------------------------------------------------------
    # Auth
    # ------------------------------------------------------------------
    def _authenticate(self):
        """Return the calling partner, or raise a JSON-friendly AccessError."""
        auth_header = request.httprequest.headers.get('Authorization', '')
        raw_key = ''
        if auth_header.startswith('Bearer '):
            raw_key = auth_header[len('Bearer '):].strip()
        if not raw_key:
            raw_key = request.httprequest.headers.get('X-Api-Key', '').strip()

        partner = request.env['hotel.channel.partner']._authenticate(raw_key)
        if not partner:
            raise AccessError(request.env._(
                "Missing or invalid API key."
            ))
        return partner

    def _error(self, message, status=400):
        return request.make_json_response({'error': message}, status=status)

    def _get_property(self, partner, property_id):
        prop = request.env['hotel.property'].sudo().browse(
            _safe_int(property_id) or 0
        ).exists()
        if not prop or prop.id not in partner.property_ids.ids:
            return None
        return prop

    # ------------------------------------------------------------------
    # Availability
    # ------------------------------------------------------------------
    @http.route('/api/v1/hotel/availability', type='http', auth='public',
                methods=['GET'], csrf=False)
    def api_availability(self, **kwargs):
        try:
            partner = self._authenticate()
        except AccessError as exc:
            return self._error(str(exc), status=401)

        prop = self._get_property(partner, kwargs.get('property_id'))
        if not prop:
            return self._error(request.env._(
                "Unknown property, or this key is not authorised for it."
            ), status=404)

        site = WebsiteHotel()
        arrival = site._parse_date(kwargs.get('date_from'))
        departure = site._parse_date(kwargs.get('date_to'))
        try:
            adults = max(int(kwargs.get('adults') or 2), 1)
            children = max(int(kwargs.get('children') or 0), 0)
        except (TypeError, ValueError):
            adults, children = 2, 0

        stay_error = site._validate_stay(arrival, departure)
        if stay_error:
            return self._error(stay_error, status=400)

        results = site._build_availability(
            prop, arrival, departure, adults, children,
        )
        return request.make_json_response({
            'property_id': prop.id,
            'currency': prop.currency_id.name,
            'date_from': arrival.isoformat(),
            'date_to': departure.isoformat(),
            'nights': (departure - arrival).days,
            'room_types': [{
                'room_type_id': r['room_type'].id,
                'name': r['room_type'].name,
                'available': r['available'],
                'nightly_total': r['total'],
                'extra_adult_total': r['extra_total'],
                'grand_total': r['grand_total'],
                'max_adults': r['room_type'].max_adults,
            } for r in results],
        })

    # ------------------------------------------------------------------
    # Create a booking
    # ------------------------------------------------------------------
    @http.route('/api/v1/hotel/bookings', type='http', auth='public',
                methods=['POST'], csrf=False)
    def api_create_booking(self, **kwargs):
        try:
            partner = self._authenticate()
        except AccessError as exc:
            return self._error(str(exc), status=401)

        try:
            payload = request.get_json_data()
        except ValueError:
            return self._error(request.env._("Request body must be JSON."))
        if not isinstance(payload, dict):
            return self._error(request.env._(
                "Request body must be a JSON object."
            ))

        prop = self._get_property(partner, payload.get('property_id'))
        if not prop:
            return self._error(request.env._(
                "Unknown property, or this key is not authorised for it."
            ), status=404)

        site = WebsiteHotel()
        room_type = request.env['hotel.room.type'].sudo().browse(
            _safe_int(payload.get('room_type_id')) or 0
        ).exists()
        if not room_type or room_type.property_id.id != prop.id:
            return self._error(request.env._("Unknown room_type_id for that property."))

        arrival = site._parse_date(payload.get('date_from'))
        departure = site._parse_date(payload.get('date_to'))
        stay_error = site._validate_stay(arrival, departure)
        if stay_error:
            return self._error(stay_error)

        try:
            adults = max(int(payload.get('adults') or 2), 1)
            children = max(int(payload.get('children') or 0), 0)
        except (TypeError, ValueError):
            adults, children = 2, 0

        if not (payload.get('guest_name') or '').strip():
            return self._error(request.env._("guest_name is required."))
        if not (payload.get('guest_email') or payload.get('guest_mobile')):
            return self._error(request.env._(
                "guest_email or guest_mobile is required."
            ))

        rooms = request.env['hotel.room'].sudo()._get_available(
            prop.id, arrival, departure, room_type_id=room_type.id,
            adults=adults, children=children,
        )
        if not rooms:
            return self._error(request.env._(
                "That room type has no availability for those dates."
            ), status=409)
        if adults > room_type.max_adults:
            return self._error(request.env._(
                "%(type)s takes at most %(max)s adults.",
                type=room_type.name, max=room_type.max_adults,
            ))

        # ``_create_website_booking`` reads guest and stay details out of a
        # plain dict shaped like an HTTP form post -- the JSON payload here
        # uses the exact same keys, so it is passed straight through with no
        # translation layer to keep in sync with the website's own fields.
        # Two of those keys are ``int()``-converted there with no guard,
        # which is safe for the website (its own <select> only ever submits
        # a real numeric id) but not for an API payload an external partner
        # writes by hand -- validated here instead, so a bad value comes
        # back as a clean 400 rather than an unhandled 500.
        if payload.get('guest_country_id'):
            country_id = _safe_int(payload['guest_country_id'])
            if not country_id or not request.env['res.country'].sudo().browse(
                country_id
            ).exists():
                return self._error(request.env._(
                    "guest_country_id must be a valid country id."
                ))
        if payload.get('package_id'):
            package_id = _safe_int(payload['package_id'])
            if not package_id:
                return self._error(request.env._(
                    "package_id must be a valid id."
                ))

        try:
            booking = site._create_website_booking(
                prop, room_type, rooms[0], arrival, departure, adults,
                children, payload,
            )
        except (ValidationError, UserError) as exc:
            return self._error(str(exc))

        booking.write({
            'booking_source': 'ota',
            'channel_partner_id': partner.id,
        })
        _logger.info(
            "API booking %s created for channel partner %s (%s)",
            booking.name, partner.name, booking.guest_name,
        )

        base_url = booking.get_base_url()
        return request.make_json_response({
            'booking_id': booking.id,
            'reference': booking.name,
            'state': booking.state,
            'currency': booking.currency_id.name,
            'amount_total': booking.amount_total,
            'deposit_amount': booking.deposit_amount,
            'payment_url': (
                f"{base_url}/hotel/booking/{booking.id}/pay"
                f"?access_token={booking.access_token}"
            ),
        }, status=201)

    # ------------------------------------------------------------------
    # Look up / cancel a booking made through this key
    #
    # Addressed by the numeric booking_id the create-booking response
    # already handed the partner, not by the human-readable reference
    # (e.g. "CXB/2026/00109") -- that reference contains "/" itself, which
    # cannot sit inside a single URL path segment without an encoding
    # ambiguity a caller could easily get wrong. The reference still comes
    # back in every response, for the partner's own display purposes.
    # ------------------------------------------------------------------
    def _find_own_booking(self, partner, booking_id):
        return request.env['hotel.booking'].sudo().search([
            ('channel_partner_id', '=', partner.id),
            ('id', '=', booking_id),
        ], limit=1)

    @http.route('/api/v1/hotel/bookings/<int:booking_id>', type='http',
                auth='public', methods=['GET'], csrf=False)
    def api_booking_status(self, booking_id, **kwargs):
        try:
            partner = self._authenticate()
        except AccessError as exc:
            return self._error(str(exc), status=401)

        booking = self._find_own_booking(partner, booking_id)
        if not booking:
            return self._error(request.env._(
                "No booking with that id for this API key."
            ), status=404)

        return request.make_json_response({
            'booking_id': booking.id,
            'reference': booking.name,
            'state': booking.state,
            'currency': booking.currency_id.name,
            'amount_total': booking.amount_total,
            'deposit_amount': booking.deposit_amount,
            'balance_due': booking.balance_due,
            'arrival': booking.arrival.isoformat() if booking.arrival else None,
            'departure': booking.departure.isoformat() if booking.departure else None,
        })

    @http.route('/api/v1/hotel/bookings/<int:booking_id>/cancel',
                type='http', auth='public', methods=['POST'], csrf=False)
    def api_cancel_booking(self, booking_id, **kwargs):
        try:
            partner = self._authenticate()
        except AccessError as exc:
            return self._error(str(exc), status=401)

        booking = self._find_own_booking(partner, booking_id)
        if not booking:
            return self._error(request.env._(
                "No booking with that id for this API key."
            ), status=404)

        try:
            payload = request.get_json_data()
        except ValueError:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        reason = payload.get('reason')
        # 'cancel_requested_by' only distinguishes guest-initiated from
        # staff-initiated (it is a Selection, not free text) -- an API
        # partner is relaying the guest's own request, so it is 'guest';
        # which partner relayed it is recorded in the reason instead.
        annotated_reason = request.env._(
            "%(reason)s (via %(partner)s API)",
            reason=reason or request.env._("no reason given"),
            partner=partner.name,
        )

        try:
            booking.action_request_cancellation(
                reason=annotated_reason, by='guest',
            )
        except UserError as exc:
            return self._error(str(exc))

        return request.make_json_response({
            'booking_id': booking.id,
            'reference': booking.name,
            'state': booking.state,
        })
