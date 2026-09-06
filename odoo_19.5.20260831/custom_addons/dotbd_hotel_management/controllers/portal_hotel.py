# -*- coding: utf-8 -*-
from odoo import http
from odoo.exceptions import AccessError, MissingError
from odoo.http import request

from odoo.addons.portal.controllers.portal import CustomerPortal, pager as portal_pager


class HotelCustomerPortal(CustomerPortal):
    """Lets a guest look at their own reservation.

    Two ways in, because guests arrive by both routes: a signed-in customer
    browsing `/my/bookings`, and someone following the emailed link with an
    access token and no account at all. `_document_check_access` handles both,
    so neither path needs its own security reasoning.
    """

    # 19.5 dropped _prepare_home_portal_values; the /my card counter is served
    # entirely by _prepare_portal_counter_values, which the /my/counters route
    # calls. Overriding the old hook here would have been dead code.
    def _prepare_portal_counter_values(self, counter):
        if counter == 'booking_count':
            return (
                'hotel.booking',
                self._prepare_bookings_domain(request.env.user.partner_id),
                'read',
            )
        return super()._prepare_portal_counter_values(counter)

    def _prepare_bookings_domain(self, partner):
        """Bookings this partner may see.

        Matches on either the billing partner or the corporate account, so a
        company's travel desk sees the stays it paid for.
        """
        commercial = partner.commercial_partner_id
        return [
            '|',
            ('partner_id', 'child_of', [commercial.id]),
            ('corporate_partner_id', 'child_of', [commercial.id]),
            ('state', 'not in', ('draft',)),
        ]

    def _get_booking_searchbar_sortings(self):
        return {
            'arrival': {'label': request.env._("Arrival"), 'order': 'arrival desc'},
            'name': {'label': request.env._("Reference"), 'order': 'name desc'},
            'state': {'label': request.env._("Status"), 'order': 'state'},
        }

    @http.route(['/my/bookings', '/my/bookings/page/<int:page>'],
                type='http', auth='user', website=True)
    def portal_my_bookings(self, page=1, sortby=None, **kwargs):
        Booking = request.env['hotel.booking']
        values = self._prepare_portal_layout_values()
        domain = self._prepare_bookings_domain(request.env.user.partner_id)

        sortings = self._get_booking_searchbar_sortings()
        if not sortby or sortby not in sortings:
            sortby = 'arrival'

        total = Booking.search_count(domain)
        pgr = portal_pager(
            url='/my/bookings',
            url_args={'sortby': sortby},
            total=total,
            page=page,
            step=self._items_per_page,
        )
        bookings = Booking.search(
            domain, order=sortings[sortby]['order'],
            limit=self._items_per_page, offset=pgr['offset'],
        )
        values.update({
            'bookings': bookings,
            'page_name': 'booking',
            'pager': pgr,
            'default_url': '/my/bookings',
            'searchbar_sortings': sortings,
            'sortby': sortby,
        })
        return request.render(
            'dotbd_hotel_management.portal_my_bookings', values,
        )

    @http.route('/my/bookings/<int:booking_id>', type='http', auth='public',
                website=True)
    def portal_booking_detail(self, booking_id, access_token=None,
                              report_type=None, download=False, **kwargs):
        try:
            booking_sudo = self._document_check_access(
                'hotel.booking', booking_id, access_token,
            )
        except (AccessError, MissingError):
            return request.redirect('/my')

        if report_type in ('html', 'pdf', 'text'):
            return self._show_report(
                model=booking_sudo,
                report_type=report_type,
                report_ref='dotbd_hotel_management.action_report_reservation_form',
                download=download,
            )

        folio = booking_sudo.folio_id
        return request.render(
            'dotbd_hotel_management.portal_booking_detail',
            {
                'booking': booking_sudo,
                'folio': folio,
                # Charges are grouped the way a guest reads a bill: what is
                # still owed, and what has already been settled.
                'outstanding': folio.line_ids.filtered(
                    lambda l: l.payment_state == 'to_invoice'
                ) if folio else request.env['hotel.folio.line'],
                'settled': folio.line_ids.filtered(
                    lambda l: l.payment_state != 'to_invoice'
                ) if folio else request.env['hotel.folio.line'],
                'entitlements': booking_sudo.entitlement_ids.filtered(
                    lambda e: e.state in ('available', 'partially_used')
                ),
                'token': access_token,
                'page_name': 'booking',
                'report_type': 'html',
            },
        )
