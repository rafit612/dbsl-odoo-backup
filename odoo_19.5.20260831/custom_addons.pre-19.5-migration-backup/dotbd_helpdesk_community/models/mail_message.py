# -- coding: utf-8 --
import logging
from odoo import models, fields, api

_logger = logging.getLogger(__name__)


class MailMessage(models.Model):
    _inherit = 'mail.message'

    @api.model_create_multi
    def create(self, vals_list):
        messages = super().create(vals_list)
        # Track response times only for helpdesk tickets
        ticket_messages = messages.filtered(
            lambda m: m.model == 'helpdesk.ticket'
            and m.res_id
            and m.message_type in ('comment', 'email')
        )
        if ticket_messages:
            ticket_ids = ticket_messages.mapped('res_id')
            tickets = self.env['helpdesk.ticket'].sudo().browse(ticket_ids)
            ticket_map = {t.id: t for t in tickets if t.exists()}
            for msg in ticket_messages:
                ticket = ticket_map.get(msg.res_id)
                if ticket:
                    try:
                        self._update_helpdesk_response_times(ticket, msg)
                    except Exception as e:
                        _logger.warning('Response time tracking failed for ticket %s: %s', ticket.id, e)
        return messages

    def _update_helpdesk_response_times(self, ticket, message):
        """Update first_response_hours, avg_response_hours, oldest_unanswered_customer_message_date."""
        author = message.author_id
        if not author:
            return

        # Determine whether the author is an internal (agent) user
        # share=False means internal employee, share=True means portal/external
        is_agent = bool(
            self.env['res.users'].sudo().search(
                [('partner_id', '=', author.id), ('share', '=', False), ('active', '=', True)],
                limit=1,
            )
        )

        msg_date = message.date or fields.Datetime.now()
        vals = {}

        if is_agent:
            # First response tracking
            if not ticket.first_response_hours and ticket.create_date:
                hours = (msg_date - ticket.create_date).total_seconds() / 3600.0
                vals['first_response_hours'] = round(max(hours, 0.0), 2)

            # Average response time tracking
            if ticket.oldest_unanswered_customer_message_date:
                hours = (msg_date - ticket.oldest_unanswered_customer_message_date).total_seconds() / 3600.0
                hours = max(hours, 0.0)
                if ticket.avg_response_hours:
                    # Weighted running average (equal weight per observation)
                    vals['avg_response_hours'] = round((ticket.avg_response_hours + hours) / 2.0, 2)
                else:
                    vals['avg_response_hours'] = round(hours, 2)
                vals['oldest_unanswered_customer_message_date'] = False

        else:
            # Customer message — record it if no unanswered message is already tracked
            if not ticket.oldest_unanswered_customer_message_date:
                vals['oldest_unanswered_customer_message_date'] = msg_date

        if vals:
            ticket.write(vals)
