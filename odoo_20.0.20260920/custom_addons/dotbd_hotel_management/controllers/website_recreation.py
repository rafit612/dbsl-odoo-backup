# -*- coding: utf-8 -*-
"""Spa treatments and activity tickets, sold on the public website.

Two customers use this, and the same models and the same "raise an invoice,
hand the visitor to Odoo's own payment page" pattern as
``controllers/hotel_payment.py`` serve both:

* A day visitor with no room booking at all buys directly here and pays
  online on the spot (``settlement='now'``); ``action_confirm`` already
  raises the invoice for a ticket, a spa appointment needs one extra call
  because it only settles when the treatment is actually *done*.
* A guest already staying adds the same thing to their room bill from the
  portal (``/my/bookings/<id>``); that is handled in ``portal_hotel.py``,
  not here, since it needs the booking's own access-token check.
"""
import logging

from odoo import fields, http
from odoo.exceptions import AccessError
from odoo.http import request

_logger = logging.getLogger(__name__)


class WebsiteRecreation(http.Controller):

    def _get_property(self, property_id=None):
        Property = request.env['hotel.property'].sudo()
        if property_id:
            prop = Property.browse(int(property_id)).exists()
            if prop and prop.website_published:
                return prop
        return Property.search([('website_published', '=', True)], limit=1)

    def _find_or_create_partner(self, name, email, phone):
        Partner = request.env['res.partner'].sudo()
        partner = None
        if email:
            partner = Partner.search([('email', '=', email)], limit=1)
        if not partner:
            partner = Partner.create({
                'name': name or email or phone or 'Website Visitor',
                'email': email,
                'phone': phone,
            })
        return partner

    def _media_slides(self, record):
        """Photos then video, as a uniform slide list — see
        ``WebsiteHotel._room_media_slides`` for why this lives in Python
        rather than as branching inside the QWeb loop.
        """
        slides = []
        if record.image_1920:
            slides.append({
                'kind': 'image',
                'src': f'/web/image/{record._name}/{record.id}/image_1920/1200x700',
                'alt': record.name,
            })
        for img in record.image_ids:
            slides.append({
                'kind': 'image',
                'src': f'/web/image/{img._name}/{img.id}/image_1920/1200x700',
                'alt': img.name or record.name,
            })
        if record.video_embed_url:
            slides.append({'kind': 'video', 'embed_url': record.video_embed_url})
        return slides

    def _pay_and_redirect(self, invoice):
        if invoice.state == 'draft':
            invoice.action_post()
        try:
            return request.redirect(invoice.get_portal_url())
        except AccessError:
            return request.render(
                'dotbd_hotel_management.website_hotel_not_found', {},
            )

    # ------------------------------------------------------------------
    # Spa
    # ------------------------------------------------------------------
    @http.route('/spa', type='http', auth='public', website=True, sitemap=True)
    def spa_home(self, property_id=None, **kwargs):
        prop = self._get_property(property_id)
        if not prop or not prop.website_sell_spa:
            return request.render(
                'dotbd_hotel_management.website_hotel_unavailable', {},
            )
        services = request.env['hotel.spa.service'].sudo().search([
            ('property_id', '=', prop.id),
            ('website_published', '=', True),
        ])
        return request.render('dotbd_hotel_management.website_spa_home', {
            'hotel_property': prop,
            'services': services,
        })

    @http.route('/spa/<int:service_id>', type='http', auth='public',
                website=True, sitemap=False)
    def spa_service_detail(self, service_id, error=None, **kwargs):
        service = request.env['hotel.spa.service'].sudo().browse(
            service_id
        ).exists()
        if not service or not service.website_published \
                or not service.property_id.website_sell_spa:
            return request.render(
                'dotbd_hotel_management.website_hotel_not_found', {},
            )
        return request.render('dotbd_hotel_management.website_spa_detail', {
            'service': service,
            'hotel_property': service.property_id,
            'error': error,
            'today': fields.Date.context_today(request.env.user),
            'media_slides': self._media_slides(service),
        })

    @http.route('/spa/<int:service_id>/book', type='http', auth='public',
                website=True, methods=['POST'], csrf=True)
    def spa_service_book(self, service_id, **post):
        service = request.env['hotel.spa.service'].sudo().browse(
            service_id
        ).exists()
        if not service or not service.website_published \
                or not service.property_id.website_sell_spa:
            return request.render(
                'dotbd_hotel_management.website_hotel_not_found', {},
            )
        date_str = (post.get('appointment_date') or '').strip()
        time_str = (post.get('appointment_time') or '10:00').strip()
        name = (post.get('name') or '').strip()
        email = (post.get('email') or '').strip()
        phone = (post.get('phone') or '').strip()
        if not date_str or not name or not (email or phone):
            return self.spa_service_detail(
                service_id,
                error=request.env._(
                    "Please give a date, your name, and an email or phone "
                    "number so we can confirm the appointment."
                ),
            )
        try:
            start = fields.Datetime.from_string(f"{date_str} {time_str}:00")
        except ValueError:
            return self.spa_service_detail(
                service_id,
                error=request.env._("That date or time could not be read."),
            )

        partner = self._find_or_create_partner(name, email, phone)
        Booking = request.env['hotel.spa.booking'].sudo()
        booking = Booking.create({
            'service_id': service.id,
            'property_id': service.property_id.id,
            'partner_id': partner.id,
            'contact_name': name,
            'contact_mobile': phone,
            'start_datetime': start,
        })
        booking.action_confirm()
        invoice = booking.action_pay_now()
        return self._pay_and_redirect(invoice)

    @http.route('/spa/confirmation/<int:booking_id>', type='http',
                auth='public', website=True, sitemap=False)
    def spa_confirmation(self, booking_id, access_token=None, **kwargs):
        booking = request.env['hotel.spa.booking'].sudo().browse(
            booking_id
        ).exists()
        if not booking or not access_token \
                or booking.access_token != access_token:
            return request.render(
                'dotbd_hotel_management.website_hotel_not_found', {},
            )
        return request.render(
            'dotbd_hotel_management.website_spa_confirmation',
            {'booking': booking, 'hotel_property': booking.property_id},
        )

    # ------------------------------------------------------------------
    # Activities & rides
    # ------------------------------------------------------------------
    @http.route('/activities', type='http', auth='public', website=True,
                sitemap=True)
    def activities_home(self, property_id=None, **kwargs):
        prop = self._get_property(property_id)
        if not prop or not prop.website_sell_activities:
            return request.render(
                'dotbd_hotel_management.website_hotel_unavailable', {},
            )
        ticket_types = request.env['hotel.activity.ticket.type'].sudo().search([
            ('property_id', '=', prop.id),
            ('website_published', '=', True),
        ])
        return request.render('dotbd_hotel_management.website_activities_home', {
            'hotel_property': prop,
            'ticket_types': ticket_types,
        })

    @http.route('/activities/<int:type_id>', type='http', auth='public',
                website=True, sitemap=False)
    def activity_detail(self, type_id, error=None, **kwargs):
        ticket_type = request.env['hotel.activity.ticket.type'].sudo().browse(
            type_id
        ).exists()
        if not ticket_type or not ticket_type.website_published \
                or not ticket_type.property_id.website_sell_activities:
            return request.render(
                'dotbd_hotel_management.website_hotel_not_found', {},
            )
        return request.render('dotbd_hotel_management.website_activity_detail', {
            'ticket_type': ticket_type,
            'hotel_property': ticket_type.property_id,
            'error': error,
            'today': fields.Date.context_today(request.env.user),
            'media_slides': self._media_slides(ticket_type),
        })

    @http.route('/activities/<int:type_id>/buy', type='http', auth='public',
                website=True, methods=['POST'], csrf=True)
    def activity_buy(self, type_id, **post):
        ticket_type = request.env['hotel.activity.ticket.type'].sudo().browse(
            type_id
        ).exists()
        if not ticket_type or not ticket_type.website_published \
                or not ticket_type.property_id.website_sell_activities:
            return request.render(
                'dotbd_hotel_management.website_hotel_not_found', {},
            )
        date_str = (post.get('activity_date') or '').strip()
        try:
            quantity = max(int(post.get('quantity') or 1), 1)
        except ValueError:
            quantity = 1
        name = (post.get('name') or '').strip()
        email = (post.get('email') or '').strip()
        phone = (post.get('phone') or '').strip()
        if not date_str or not name or not (email or phone):
            return self.activity_detail(
                type_id,
                error=request.env._(
                    "Please give a date, your name, and an email or phone "
                    "number so we can send your tickets."
                ),
            )
        try:
            activity_date = fields.Date.from_string(date_str)
        except ValueError:
            return self.activity_detail(
                type_id, error=request.env._("That date could not be read."),
            )

        partner = self._find_or_create_partner(name, email, phone)
        Ticket = request.env['hotel.activity.ticket'].sudo()
        ticket = Ticket.create({
            'ticket_type_id': ticket_type.id,
            'property_id': ticket_type.property_id.id,
            'partner_id': partner.id,
            'contact_name': name,
            'contact_mobile': phone,
            'activity_date': activity_date,
            'quantity': quantity,
            'settlement': 'now',
        })
        ticket.action_confirm()
        if not ticket.invoice_id:
            # Fully covered by a package entitlement — nothing to pay, so
            # there is no invoice to redirect to.
            return request.redirect(
                f'/activities/confirmation/{ticket.id}'
                f'?access_token={ticket.access_token}'
            )
        return self._pay_and_redirect(ticket.invoice_id)

    @http.route('/activities/confirmation/<int:ticket_id>', type='http',
                auth='public', website=True, sitemap=False)
    def activity_confirmation(self, ticket_id, access_token=None, **kwargs):
        ticket = request.env['hotel.activity.ticket'].sudo().browse(
            ticket_id
        ).exists()
        if not ticket or not access_token \
                or ticket.access_token != access_token:
            return request.render(
                'dotbd_hotel_management.website_hotel_not_found', {},
            )
        return request.render(
            'dotbd_hotel_management.website_activity_confirmation',
            {'ticket': ticket, 'hotel_property': ticket.property_id},
        )
