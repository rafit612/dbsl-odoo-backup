# -*- coding: utf-8 -*-
from odoo import http
from odoo.exceptions import AccessError
from odoo.http import request


class HotelPayment(http.Controller):
    """Hand the guest over to Odoo's own payment pages.

    Rather than reimplementing a payment form, the deposit is collected on the
    deposit invoice's portal page. That page already knows every configured
    provider, handles 3-D Secure and partial payments, and reconciles the
    invoice on success, which is the signal the booking listens for.
    """

    @http.route('/hotel/booking/<int:booking_id>/deposit', type='http',
                auth='public', website=True, sitemap=False)
    def hotel_booking_deposit(self, booking_id, access_token=None, **kwargs):
        booking = request.env['hotel.booking'].sudo().browse(
            booking_id
        ).exists()
        if not booking or not access_token \
                or booking.access_token != access_token:
            return request.render(
                'dotbd_hotel_management.website_hotel_not_found', {},
            )

        invoice = booking.invoice_ids.filtered(
            lambda m: m.move_type == 'out_invoice' and m.state != 'cancel'
        )[:1]
        if not invoice:
            return request.render(
                'dotbd_hotel_management.website_hotel_pay', {
                    'booking': booking,
                    'hotel_property': booking.property_id,
                    'access_token': access_token,
                    'error': request.env._(
                        "No deposit invoice has been raised for this "
                        "reservation yet. Please contact us."
                    ),
                },
            )

        if invoice.state == 'draft':
            invoice.action_post()

        try:
            portal_url = invoice.get_portal_url()
        except AccessError:
            return request.render(
                'dotbd_hotel_management.website_hotel_not_found', {},
            )
        return request.redirect(portal_url)
