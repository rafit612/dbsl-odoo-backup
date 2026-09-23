# -*- coding: utf-8 -*-

from odoo import http
from odoo.http import request
import json
import logging
from datetime import datetime, timedelta

_logger = logging.getLogger(__name__)


class MessengerDashboardController(http.Controller):

    @http.route('/messenger/dashboard/statistics', type='jsonrpc', auth='user')
    def get_dashboard_statistics(self, date_from=None, date_to=None):
        """Get main dashboard statistics"""
        _logger.info(f"Getting dashboard statistics - date_from: {date_from}, date_to: {date_to}")

        env = request.env
        domain = []

        if date_from:
            domain.append(('create_date', '>=', date_from))
        if date_to:
            domain.append(('create_date', '<=', date_to))

        # Get all pages
        pages = env['messenger.page'].sudo().search([])

        # Total messages per page
        page_stats = []
        for page in pages:
            page_domain = domain + [('sender_id.page_id', '=', page.name)]
            messages = env['messenger.message'].sudo().search(page_domain)

            page_stats.append({
                'page_id': page.id,
                'page_name': page.page_name,
                'total_messages': len(messages),
                'incoming': len(messages.filtered(lambda m: not m.is_outgoing)),
                'outgoing': len(messages.filtered(lambda m: m.is_outgoing)),
            })

        # Get senders (contacts)
        senders = env['messenger.sender'].sudo().search(domain)

        # Unread vs Read messages (based on new_count)
        unread_count = sum(senders.mapped('new_count'))
        total_messages = env['messenger.message'].sudo().search_count(domain)
        read_count = total_messages - unread_count

        # Conversations
        total_conversations = len(senders)
        active_conversations = len(senders.filtered(lambda s: s.discuss_channel_id and s.new_count > 0))
        ended_conversations = len(senders.filtered(lambda s: s.discuss_channel_id and s.new_count == 0))

        # Lead conversion (if CRM installed)
        leads_created = 0
        try:
            if env['ir.module.module'].sudo().search([('name', '=', 'crm'), ('state', '=', 'installed')]):
                # Count leads created from messenger contacts
                leads = env['crm.lead'].sudo().search([
                    ('create_date', '>=', date_from) if date_from else ('id', '>', 0),
                    ('create_date', '<=', date_to) if date_to else ('id', '>', 0),
                ])
                # Try to match by email or phone from messenger senders
                for lead in leads:
                    for sender in senders:
                        if (sender.email and lead.email_from == sender.email) or \
                           (sender.mobile and lead.mobile == sender.mobile):
                            leads_created += 1
                            break
        except Exception as e:
            _logger.warning(f"Could not fetch CRM leads: {e}")

        # Ticket conversion (if helpdesk installed)
        tickets_created = 0
        try:
            if env['ir.module.module'].sudo().search([('name', '=', 'helpdesk'), ('state', '=', 'installed')]):
                # Count tickets created from messenger
                tickets = env['helpdesk.ticket'].sudo().search([
                    ('create_date', '>=', date_from) if date_from else ('id', '>', 0),
                    ('create_date', '<=', date_to) if date_to else ('id', '>', 0),
                ])
                for ticket in tickets:
                    for sender in senders:
                        if (sender.email and ticket.partner_email == sender.email):
                            tickets_created += 1
                            break
        except Exception as e:
            _logger.warning(f"Could not fetch helpdesk tickets: {e}")

        return {
            'page_stats': page_stats,
            'total_messages': total_messages,
            'unread_count': unread_count,
            'read_count': read_count,
            'read_unread_ratio': round((read_count / total_messages * 100), 2) if total_messages > 0 else 0,
            'total_conversations': total_conversations,
            'active_conversations': active_conversations,
            'ended_conversations': ended_conversations,
            'leads_created': leads_created,
            'tickets_created': tickets_created,
            'conversion_rate': round((leads_created / total_conversations * 100), 2) if total_conversations > 0 else 0,
        }

    @http.route('/messenger/dashboard/message_trends', type='jsonrpc', auth='user')
    def get_message_trends(self, period='week', date_from=None, date_to=None):
        """Get message trends over time"""
        env = request.env

        # Determine date range
        if not date_from:
            if period == 'week':
                date_from = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
            elif period == 'month':
                date_from = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')
            else:
                date_from = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')

        if not date_to:
            date_to = datetime.now().strftime('%Y-%m-%d')

        messages = env['messenger.message'].sudo().search([
            ('create_date', '>=', date_from),
            ('create_date', '<=', date_to)
        ])

        # Group by date
        trends = {}
        for message in messages:
            date_key = message.create_date.strftime('%Y-%m-%d')
            if date_key not in trends:
                trends[date_key] = {'date': date_key, 'incoming': 0, 'outgoing': 0}

            if message.is_outgoing:
                trends[date_key]['outgoing'] += 1
            else:
                trends[date_key]['incoming'] += 1

        return list(trends.values())

    @http.route('/messenger/dashboard/top_pages', type='jsonrpc', auth='user')
    def get_top_pages(self, limit=5, date_from=None, date_to=None):
        """Get top performing pages by message count"""
        env = request.env
        domain = []

        if date_from:
            domain.append(('create_date', '>=', date_from))
        if date_to:
            domain.append(('create_date', '<=', date_to))

        pages = env['messenger.page'].sudo().search([])
        page_data = []

        for page in pages:
            page_domain = domain + [('sender_id.page_id', '=', page.name)]
            message_count = env['messenger.message'].sudo().search_count(page_domain)
            sender_count = env['messenger.sender'].sudo().search_count([('page_id', '=', page.name)])

            page_data.append({
                'page_id': page.id,
                'page_name': page.page_name,
                'message_count': message_count,
                'conversation_count': sender_count,
            })

        # Sort by message count and limit
        page_data.sort(key=lambda x: x['message_count'], reverse=True)
        return page_data[:limit]

    @http.route('/messenger/dashboard/platform_stats', type='jsonrpc', auth='user')
    def get_platform_stats(self, date_from=None, date_to=None):
        """Get statistics by platform (Facebook vs Instagram)"""
        env = request.env
        domain = []

        if date_from:
            domain.append(('create_date', '>=', date_from))
        if date_to:
            domain.append(('create_date', '<=', date_to))

        # Facebook senders
        fb_domain = domain + [('platform', '=', 'facebook')]
        fb_senders = env['messenger.sender'].sudo().search(fb_domain)
        fb_messages = env['messenger.message'].sudo().search([('sender_id', 'in', fb_senders.ids)])

        # Instagram senders
        ig_domain = domain + [('platform', '=', 'instagram')]
        ig_senders = env['messenger.sender'].sudo().search(ig_domain)
        ig_messages = env['messenger.message'].sudo().search([('sender_id', 'in', ig_senders.ids)])

        return {
            'facebook': {
                'conversations': len(fb_senders),
                'messages': len(fb_messages),
                'unread': sum(fb_senders.mapped('new_count')),
            },
            'instagram': {
                'conversations': len(ig_senders),
                'messages': len(ig_messages),
                'unread': sum(ig_senders.mapped('new_count')),
            }
        }
