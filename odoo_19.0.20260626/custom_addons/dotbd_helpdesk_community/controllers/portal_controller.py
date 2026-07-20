# -- coding: utf-8 --
import base64

from odoo import http
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal, pager as portal_pager
from odoo.exceptions import AccessError, MissingError


class HelpdeskPortalController(CustomerPortal):

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if 'ticket_count' in counters:
            values['ticket_count'] = request.env['helpdesk.ticket'].search_count(
                [('partner_id', '=', request.env.user.partner_id.id)]
            )
        return values

    def _ticket_get_page_view_values(self, ticket, access_token, **kwargs):
        values = {
            'page_name': 'ticket',
            'ticket': ticket,
            'state_labels': {
                'new': 'New', 'assigned': 'Assigned', 'in_progress': 'In Progress',
                'resolved': 'Resolved', 'closed': 'Closed', 'cancelled': 'Cancelled',
            },
            'priority_labels': {'0': 'Low', '1': 'Normal', '2': 'High', '3': 'Urgent'},
        }
        return self._get_page_view_values(ticket, access_token, values, 'my_tickets_history', False, **kwargs)

    @http.route(['/my/tickets', '/my/tickets/page/<int:page>'], type='http', auth='user', website=False)
    def portal_my_tickets(self, page=1, sortby='date', filterby='all', search=None, search_in='all', **kw):
        Ticket = request.env['helpdesk.ticket']
        domain = [('partner_id', '=', request.env.user.partner_id.id)]

        sortings = {
            'date':     {'label': 'Newest',   'order': 'create_date desc'},
            'name':     {'label': 'Subject',  'order': 'name'},
            'state':    {'label': 'Status',   'order': 'state'},
            'priority': {'label': 'Priority', 'order': 'priority desc'},
        }
        filters = {
            'all':         {'label': 'All',         'domain': []},
            'new':         {'label': 'New',         'domain': [('state', '=', 'new')]},
            'in_progress': {'label': 'In Progress', 'domain': [('state', '=', 'in_progress')]},
            'resolved':    {'label': 'Resolved',    'domain': [('state', '=', 'resolved')]},
            'closed':      {'label': 'Closed',      'domain': [('state', '=', 'closed')]},
        }

        if search:
            search_domain = []
            if search_in in ('ticket', 'all'):
                search_domain.append(('ticket_number', 'ilike', search))
            if search_in in ('subject', 'all'):
                search_domain.append(('name', 'ilike', search))
            if search_domain:
                domain += ['|'] * (len(search_domain) - 1) + search_domain

        if filterby in filters:
            domain += filters[filterby]['domain']

        ticket_count = Ticket.search_count(domain)
        pager = portal_pager(
            url='/my/tickets',
            url_args={'sortby': sortby, 'filterby': filterby, 'search_in': search_in, 'search': search},
            total=ticket_count, page=page, step=self._items_per_page,
        )
        tickets = Ticket.search(domain, order=sortings.get(sortby, sortings['date'])['order'],
                                limit=self._items_per_page, offset=pager['offset'])

        values = self._prepare_portal_layout_values()
        values.update({
            'tickets': tickets, 'page_name': 'tickets', 'pager': pager,
            'searchbar_sortings': sortings, 'searchbar_filters': filters,
            'sortby': sortby, 'filterby': filterby,
            'search_in': search_in, 'search': search, 'default_url': '/my/tickets',
        })
        return request.render('dotbd_helpdesk_community.portal_my_tickets', values)

    @http.route(['/my/tickets/<int:ticket_id>'], type='http', auth='user', website=False)
    def portal_ticket_page(self, ticket_id=None, access_token=None, **kw):
        try:
            ticket_sudo = self._document_check_access('helpdesk.ticket', ticket_id, access_token)
        except (AccessError, MissingError):
            return request.redirect('/my')
        if ticket_sudo.partner_id != request.env.user.partner_id:
            return request.redirect('/my')
        values = self._ticket_get_page_view_values(ticket_sudo, access_token, **kw)
        return request.render('dotbd_helpdesk_community.portal_ticket_page', values)

    @http.route(['/my/tickets/new'], type='http', auth='user', website=False)
    def portal_create_ticket(self, **kw):
        values = {
            'page_name': 'create_ticket',
            'ticket_types': request.env['helpdesk.ticket.type'].search([('active', '=', True)]),
        }
        return request.render('dotbd_helpdesk_community.portal_create_ticket', values)

    @http.route(['/my/tickets/create'], type='http', auth='user', website=False, methods=['POST'], csrf=True)
    def portal_create_ticket_submit(self, **kw):
        partner = request.env.user.partner_id

        allowed_fields = {'name', 'description', 'priority', 'ticket_type_id'}
        values = {}
        for field_name, field_value in kw.items():
            if field_name in allowed_fields and field_value:
                if field_name == 'ticket_type_id':
                    try:
                        values[field_name] = int(field_value)
                    except (ValueError, TypeError):
                        continue
                else:
                    values[field_name] = field_value

        values['partner_id'] = partner.id
        values['state'] = 'new'

        ticket = request.env['helpdesk.ticket'].sudo().create(values)

        if 'attachment' in request.httprequest.files:
            for attachment in request.httprequest.files.getlist('attachment'):
                if attachment.filename:
                    request.env['ir.attachment'].sudo().create({
                        'name': attachment.filename,
                        'datas': base64.b64encode(attachment.read()).decode('utf-8'),
                        'res_model': 'helpdesk.ticket',
                        'res_id': ticket.id,
                    })

        return request.redirect('/my/tickets/%s?access_token=%s' % (ticket.id, ticket._get_access_token()))

    @http.route(['/my/tickets/<int:ticket_id>/comment'], type='http', auth='user', website=False, methods=['POST'], csrf=True)
    def portal_ticket_comment(self, ticket_id=None, access_token=None, **kw):
        try:
            ticket_sudo = self._document_check_access('helpdesk.ticket', ticket_id, access_token)
        except (AccessError, MissingError):
            return request.redirect('/my')
        if ticket_sudo.partner_id != request.env.user.partner_id:
            return request.redirect('/my')

        comment = kw.get('comment', '').strip()
        if comment:
            subtype = request.env.ref('mail.mt_comment', raise_if_not_found=False)
            ticket_sudo.message_post(
                body=comment, message_type='comment',
                subtype_id=subtype.id if subtype else False,
            )
            if 'attachment' in request.httprequest.files:
                for attachment in request.httprequest.files.getlist('attachment'):
                    if attachment.filename:
                        request.env['ir.attachment'].sudo().create({
                            'name': attachment.filename,
                            'datas': base64.b64encode(attachment.read()).decode('utf-8'),
                            'res_model': 'helpdesk.ticket',
                            'res_id': ticket_sudo.id,
                        })

        return request.redirect('/my/tickets/%s?access_token=%s' % (
            ticket_id, access_token or ticket_sudo._get_access_token()
        ))

    @http.route(['/my/ticket/close/<int:ticket_id>', '/my/ticket/close/<int:ticket_id>/<access_token>'],
                type='http', auth='user', website=False, methods=['GET'])
    def portal_ticket_close(self, ticket_id=None, access_token=None, **kw):
        try:
            ticket_sudo = self._document_check_access('helpdesk.ticket', ticket_id, access_token)
        except (AccessError, MissingError):
            return request.redirect('/my')
        if ticket_sudo.partner_id != request.env.user.partner_id:
            return request.redirect('/my')
        ticket_sudo.action_portal_close()
        return request.redirect('/my/tickets/%s?access_token=%s' % (
            ticket_id, access_token or ticket_sudo._get_access_token()
        ))
