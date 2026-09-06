# -- coding: utf-8 --
import re

from markupsafe import Markup

from odoo import api, fields, models, _


class DiscussChannel(models.Model):
    _inherit = 'discuss.channel'

    ticket_ids = fields.One2many(
        'helpdesk.ticket',
        'origin_channel_id',
        string='Tickets',
        groups='dotbd_helpdesk_community.group_helpdesk_user',
    )
    has_helpdesk_ticket = fields.Boolean(
        compute='_compute_has_helpdesk_ticket', store=True,
    )

    @api.depends('ticket_ids')
    def _compute_has_helpdesk_ticket(self):
        for channel in self:
            channel.has_helpdesk_ticket = bool(channel.ticket_ids)

    def execute_command_helpdesk(self, **kwargs):
        key = kwargs.get('body', '').split()
        msg = _('Something is missing or wrong in the command')
        partners = self.with_context(active_test=False).channel_partner_ids.filtered(
            lambda partner: partner != self.env.user.partner_id
        )
        if key and key[0].lower() == '/ticket':
            if len(key) == 1:
                msg = _(
                    'Create a new helpdesk ticket with: '
                    '%(pre_start)s/ticket %(i_start)sticket title%(i_end)s%(pre_end)s',
                    pre_start=Markup('<pre>'), pre_end=Markup('</pre>'),
                    i_start=Markup('<i>'), i_end=Markup('</i>'),
                )
            else:
                customer = partners[:1]
                team = self.env['helpdesk.team'].search(
                    [('use_website_helpdesk_livechat', '=', True)], limit=1,
                )
                ticket = self.env['helpdesk.ticket'].create({
                    'origin_channel_id': self.id,
                    'name': ' '.join(key[1:]),
                    'description': self._get_channel_history(),
                    'partner_id': customer.id if customer else False,
                    'team_id': team.id if team else False,
                })
                self.message_ids.attachment_ids.filtered(
                    lambda attachment: 'image/' not in attachment.mimetype
                ).copy({
                    'res_id': ticket.id,
                    'res_model': 'helpdesk.ticket',
                })
                msg = _('Created a new ticket: %s', ticket._get_html_link())
        self.env.user._bus_send_transient_message(self, msg)

    def execute_command_helpdesk_search(self, **kwargs):
        key = kwargs.get('body', '').split()
        msg = _('Something is missing or wrong in the command')
        if key and key[0].lower() == '/search_tickets':
            if len(key) == 1:
                msg = _(
                    'Search helpdesk tickets by typing: '
                    '%(pre_start)s/search_tickets %(i_start)skeywords%(i_end)s%(pre_end)s',
                    pre_start=Markup('<pre>'), pre_end=Markup('</pre>'),
                    i_start=Markup('<i>'), i_end=Markup('</i>'),
                )
            else:
                keywords = re.findall(r'\w+', ' '.join(key[1:]))
                tickets = self.env['helpdesk.ticket']
                for keyword in keywords:
                    tickets |= self.env['helpdesk.ticket'].search([
                        '|', '|', '|', '|',
                        ('name', 'ilike', keyword),
                        ('ticket_number', 'ilike', keyword),
                        ('partner_name', 'ilike', keyword),
                        ('partner_email', 'ilike', keyword),
                        ('partner_phone', 'ilike', keyword),
                    ], order='id desc', limit=5 - len(tickets))
                    if len(tickets) >= 5:
                        break
                if tickets:
                    links = Markup('<br/>').join(
                        ticket._get_html_link() for ticket in tickets
                    )
                    msg = _(
                        'Tickets search results for %(b_start)s%(keywords)s%(b_end)s: '
                        '%(br)s%(tickets)s',
                        keywords=' '.join(keywords),
                        b_start=Markup('<b>'), b_end=Markup('</b>'),
                        br=Markup('<br/>'), tickets=links,
                    )
                else:
                    msg = _('No tickets found for %(b_start)s%(keywords)s%(b_end)s.',
                            keywords=' '.join(keywords),
                            b_start=Markup('<b>'), b_end=Markup('</b>'))
        self.env.user._bus_send_transient_message(self, msg)
