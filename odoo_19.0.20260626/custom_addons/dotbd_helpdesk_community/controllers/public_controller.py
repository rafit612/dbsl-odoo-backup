# -- coding: utf-8 --
import re
import base64

from odoo import http
from odoo.http import request


class HelpdeskPublicController(http.Controller):

    @http.route(['/support/ticket', '/support/ticket/submit'],
                type='http', auth='public', website=False, methods=['GET', 'POST'], csrf=True)
    def public_create_ticket(self, **post):
        error = {}

        if request.httprequest.method == 'POST':
            if post.get('website', ''):
                return request.render('dotbd_helpdesk_community.public_create_ticket', {
                    'error': {}, 'default_values': {},
                })

            required_fields = {
                'name': 'Subject',
                'description': 'Description',
                'customer_name': 'Your Name',
                'customer_email': 'Email Address',
            }
            for field, label in required_fields.items():
                if not post.get(field, '').strip():
                    error[field] = '%s is required' % label

            customer_email = post.get('customer_email', '').strip()
            if customer_email and not re.match(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$', customer_email):
                error['customer_email'] = 'Please enter a valid email address'

            if not error:
                partner = request.env['res.partner'].sudo().search([
                    ('email', '=', customer_email)
                ], limit=1)
                if not partner:
                    partner = request.env['res.partner'].sudo().create({
                        'name': post.get('customer_name', '').strip(),
                        'email': customer_email,
                        'is_company': False,
                    })

                ticket_vals = {
                    'name': post.get('name', '').strip(),
                    'description': post.get('description', '').strip(),
                    'partner_id': partner.id,
                    'state': 'new',
                }
                if post.get('priority'):
                    ticket_vals['priority'] = post['priority']

                ticket = request.env['helpdesk.ticket'].sudo().create(ticket_vals)

                if 'attachment' in request.httprequest.files:
                    for attachment in request.httprequest.files.getlist('attachment'):
                        if attachment.filename:
                            request.env['ir.attachment'].sudo().create({
                                'name': attachment.filename,
                                'datas': base64.b64encode(attachment.read()).decode('utf-8'),
                                'res_model': 'helpdesk.ticket',
                                'res_id': ticket.id,
                            })

                if ticket.active:
                    template = request.env.ref(
                        'dotbd_helpdesk_community.email_template_ticket_created',
                        raise_if_not_found=False,
                    )
                    if template:
                        template.sudo().send_mail(ticket.id, force_send=True)

                return request.redirect('/support/ticket/confirm?ticket=%s' % ticket.ticket_number)

        priorities = request.env['helpdesk.ticket'].sudo()._fields['priority'].selection
        return request.render('dotbd_helpdesk_community.public_create_ticket', {
            'error': error,
            'priorities': priorities,
            'default_values': post,
        })

    @http.route(['/support/ticket/confirm'], type='http', auth='public', website=False)
    def public_ticket_confirm(self, ticket=None, **kw):
        ticket_obj = None
        if ticket:
            ticket_obj = request.env['helpdesk.ticket'].sudo().search([
                ('ticket_number', '=', ticket)
            ], limit=1)
        return request.render('dotbd_helpdesk_community.public_ticket_confirm', {
            'ticket': ticket_obj,
            'ticket_number': ticket,
        })
