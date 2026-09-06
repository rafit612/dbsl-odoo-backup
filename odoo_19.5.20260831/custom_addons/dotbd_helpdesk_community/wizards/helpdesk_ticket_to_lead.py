# -- coding: utf-8 --
from odoo import models, fields, api, _


class HelpdeskTicketToLead(models.TransientModel):
    _name = 'helpdesk.ticket.to.lead'
    _description = 'Convert Ticket to Lead'

    ticket_id = fields.Many2one('helpdesk.ticket', string='Ticket', required=True)
    partner_id = fields.Many2one(
        'res.partner', string='Customer',
        compute='_compute_partner_id', store=True, readonly=False,
    )
    team_id = fields.Many2one('crm.team', string='Sales Team')
    user_id = fields.Many2one(
        'res.users', string='Salesperson',
        domain=[('share', '=', False)],
    )

    @api.depends('ticket_id')
    def _compute_partner_id(self):
        for convert in self:
            convert.partner_id = convert.ticket_id.partner_id

    def action_convert_to_lead(self):
        self.ensure_one()
        ticket = self.ticket_id
        is_lead = self.env.user.has_group('crm.group_use_lead')
        lead = self.env['crm.lead'].with_context(
            mail_create_nosubscribe=True,
            mail_create_nolog=True,
        ).sudo().create({
            'name': ticket.name,
            'type': 'lead' if is_lead else 'opportunity',
            'partner_id': self.partner_id.id,
            'team_id': self.team_id.id,
            'user_id': self.user_id.id,
            'description': ticket.description,
            'phone': ticket.partner_phone,
            'email_from': ticket.partner_email,
            'campaign_id': ticket.campaign_id.id,
            'medium_id': ticket.medium_id.id,
            'source_id': ticket.source_id.id,
        })

        ticket_link = ticket._get_html_link(
            title='%s (#%s)' % (ticket.name, ticket.ticket_number))
        lead.message_post(
            body=_('This %(kind)s has been created from ticket: %(link)s',
                   kind=_('lead') if is_lead else _('opportunity'), link=ticket_link),
            message_type='comment',
            subtype_xmlid='mail.mt_note',
        )

        ticket.message_post(
            body=_('Ticket converted into %(kind)s: %(link)s',
                   kind=_('lead') if is_lead else _('opportunity'),
                   link=lead.sudo()._get_html_link()),
            message_type='comment',
            subtype_xmlid='mail.mt_note',
        )
        ticket.with_context(skip_state_validation=True).write({'state': 'cancelled'})

        if not lead.with_env(self.env).has_access('read'):
            return {'type': 'ir.actions.act_window_close'}
        return {
            'name': _('Lead'),
            'type': 'ir.actions.act_window',
            'res_model': 'crm.lead',
            'res_id': lead.id,
            'view_mode': 'form',
        }
