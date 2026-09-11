# -*- coding: utf-8 -*-
from odoo import fields, http
from odoo.exceptions import AccessError, MissingError
from odoo.fields import Domain
from odoo.http import request

from odoo.addons.portal.controllers.portal import CustomerPortal, pager as portal_pager


class HotelCustomerPortal(CustomerPortal):
    """Lets a guest look at their own reservation.

    Two ways in, because guests arrive by both routes: a signed-in customer
    browsing `/my/bookings`, and someone following the emailed link with an
    access token and no account at all. `_document_check_access` handles both,
    so neither path needs its own security reasoning.
    """

    def _prepare_home_portal_values(self, counters):
        """Feeds the "Your Bookings" card count on /my.

        The card itself is added to portal.portal_my_home by
        views/portal_hotel_home_templates.xml (a classic
        portal.portal_docs_entry t-call), which reads
        placeholder_count="booking_count" back out of this dict.
        """
        values = super()._prepare_home_portal_values(counters)
        if 'booking_count' in counters:
            partner = request.env.user.partner_id
            values['booking_count'] = request.env['hotel.booking'].search_count(
                self._prepare_bookings_domain(partner)
            )
        return values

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
        company's travel desk sees the stays it paid for. Also matches a
        booking taken by phone or on the website before this guest ever had
        a portal account, by the guest email or mobile they signed up with --
        so a returning guest sees their history the moment they create an
        account, not only their next stay onward. That widened match only
        ever reaches a booking whose own partner_id is empty or points at a
        partner nobody has ever logged in as (the throwaway contact
        hotel.booking._get_invoice_partner creates for a guest who booked
        with no account at all): a booking already claimed by a *different*
        real portal login is never pulled in by a coincidental email match.
        """
        commercial = partner.commercial_partner_id
        domain = Domain('partner_id', 'child_of', commercial.id) | Domain(
            'corporate_partner_id', 'child_of', commercial.id,
        )

        contact_matches = []
        if partner.email:
            contact_matches.append(Domain('guest_email', '=ilike', partner.email))
        # res.partner has no separate "mobile" field in this Odoo version --
        # phone covers both.
        if partner.phone:
            contact_matches.append(Domain('guest_mobile', '=', partner.phone))
        if contact_matches:
            unclaimed = Domain('partner_id', '=', False) | Domain(
                'partner_id.user_ids', '=', False,
            )
            domain |= Domain.OR(contact_matches) & unclaimed

        return domain & Domain('state', 'not in', ('draft',))

    def _get_booking_searchbar_sortings(self):
        return {
            'arrival': {'label': request.env._("Arrival"), 'order': 'arrival desc'},
            'name': {'label': request.env._("Reference"), 'order': 'name desc'},
            'state': {'label': request.env._("Status"), 'order': 'state'},
        }

    def _get_booking_searchbar_filters(self):
        """The "previous / confirmed / pending / cancelled" split a guest
        expects on their own bookings page, on top of the plain flat list.
        """
        return {
            'all': {'label': request.env._("All"), 'domain': []},
            'upcoming': {
                'label': request.env._("Confirmed"),
                'domain': [('state', 'in', ('confirmed', 'checked_in'))],
            },
            'pending': {
                'label': request.env._("Awaiting deposit"),
                'domain': [('state', '=', 'pending_payment')],
            },
            'past': {
                'label': request.env._("Past stays"),
                'domain': [('state', 'in', ('checked_out', 'done'))],
            },
            'cancelled': {
                'label': request.env._("Cancelled"),
                'domain': [
                    ('state', 'in',
                     ('cancelled', 'no_show', 'cancel_requested')),
                ],
            },
        }

    @http.route(['/my/bookings', '/my/bookings/page/<int:page>'],
                type='http', auth='user', website=True)
    def portal_my_bookings(self, page=1, sortby=None, filterby=None, **kwargs):
        Booking = request.env['hotel.booking']
        values = self._prepare_portal_layout_values()
        domain = self._prepare_bookings_domain(request.env.user.partner_id)

        sortings = self._get_booking_searchbar_sortings()
        if not sortby or sortby not in sortings:
            sortby = 'arrival'
        filters = self._get_booking_searchbar_filters()
        if not filterby or filterby not in filters:
            filterby = 'all'
        domain &= Domain(filters[filterby]['domain'] or [])

        total = Booking.search_count(domain)
        pgr = portal_pager(
            url='/my/bookings',
            url_args={'sortby': sortby, 'filterby': filterby},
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
            'searchbar_filters': filters,
            'filterby': filterby,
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
        prop = booking_sudo.property_id
        can_add_extras = booking_sudo.state in ('confirmed', 'checked_in')
        return request.render(
            'dotbd_hotel_management.portal_booking_detail',
            {
                'booking': booking_sudo,
                'folio': folio,
                'hotel_property': prop,
                'spa_services': (
                    request.env['hotel.spa.service'].sudo().search([
                        ('property_id', '=', prop.id),
                        ('website_published', '=', True),
                    ]) if can_add_extras and prop.website_sell_spa
                    else request.env['hotel.spa.service']
                ),
                'activity_types': (
                    request.env['hotel.activity.ticket.type'].sudo().search([
                        ('property_id', '=', prop.id),
                        ('website_published', '=', True),
                    ]) if can_add_extras and prop.website_sell_activities
                    else request.env['hotel.activity.ticket.type']
                ),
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
                'today': fields.Date.context_today(request.env.user),
                'page_name': 'booking',
                'report_type': 'html',
            },
        )

    def _redirect_to_booking(self, booking_id, access_token):
        return request.redirect(
            f'/my/bookings/{booking_id}?access_token={access_token}'
        )

    @http.route('/my/bookings/<int:booking_id>/spa/<int:service_id>',
                type='http', auth='public', website=True, methods=['POST'],
                csrf=True)
    def portal_booking_add_spa(self, booking_id, service_id,
                                access_token=None, **post):
        """A guest adding a treatment to their own stay, charged to the room.

        No online payment here on purpose: it settles the same way a spa desk
        walk-in does, on the folio, to be paid at checkout alongside
        everything else — that is what "added to my stay" means as opposed
        to the standalone `/spa` flow, which pays online immediately because
        there is no folio to put it on.
        """
        try:
            booking_sudo = self._document_check_access(
                'hotel.booking', booking_id, access_token,
            )
        except (AccessError, MissingError):
            return request.redirect('/my')
        if booking_sudo.state not in ('confirmed', 'checked_in'):
            return self._redirect_to_booking(booking_id, access_token)
        service = request.env['hotel.spa.service'].sudo().browse(
            service_id
        ).exists()
        if not service or service.property_id != booking_sudo.property_id \
                or not service.website_published:
            return self._redirect_to_booking(booking_id, access_token)
        date_str = (post.get('appointment_date') or '').strip()
        time_str = (post.get('appointment_time') or '10:00').strip()
        try:
            start = fields.Datetime.from_string(f"{date_str} {time_str}:00")
        except ValueError:
            return self._redirect_to_booking(booking_id, access_token)

        appointment = request.env['hotel.spa.booking'].sudo().create({
            'service_id': service.id,
            'property_id': service.property_id.id,
            'booking_id': booking_sudo.id,
            'start_datetime': start,
            'settlement': 'room',
        })
        appointment.action_confirm()
        appointment.action_done()
        return self._redirect_to_booking(booking_id, access_token)

    @http.route('/my/bookings/<int:booking_id>/activities/<int:type_id>',
                type='http', auth='public', website=True, methods=['POST'],
                csrf=True)
    def portal_booking_add_activity(self, booking_id, type_id,
                                     access_token=None, **post):
        try:
            booking_sudo = self._document_check_access(
                'hotel.booking', booking_id, access_token,
            )
        except (AccessError, MissingError):
            return request.redirect('/my')
        if booking_sudo.state not in ('confirmed', 'checked_in'):
            return self._redirect_to_booking(booking_id, access_token)
        ticket_type = request.env['hotel.activity.ticket.type'].sudo().browse(
            type_id
        ).exists()
        if not ticket_type or ticket_type.property_id != booking_sudo.property_id \
                or not ticket_type.website_published:
            return self._redirect_to_booking(booking_id, access_token)
        date_str = (post.get('activity_date') or '').strip()
        try:
            activity_date = fields.Date.from_string(date_str)
            quantity = max(int(post.get('quantity') or 1), 1)
        except ValueError:
            return self._redirect_to_booking(booking_id, access_token)

        ticket = request.env['hotel.activity.ticket'].sudo().create({
            'ticket_type_id': ticket_type.id,
            'property_id': ticket_type.property_id.id,
            'booking_id': booking_sudo.id,
            'activity_date': activity_date,
            'quantity': quantity,
            'settlement': 'room',
        })
        ticket.action_confirm()
        return self._redirect_to_booking(booking_id, access_token)
