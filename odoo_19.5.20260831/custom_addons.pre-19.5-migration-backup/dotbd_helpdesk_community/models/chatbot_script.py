# -- coding: utf-8 --
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class ChatbotScript(models.Model):
    _inherit = 'chatbot.script'

    ticket_count = fields.Integer(
        string='Generated Ticket Count', compute='_compute_ticket_count',
    )

    @api.constrains('script_step_ids')
    def _validate_create_ticket_steps(self):
        for script in self:
            for step in script.script_step_ids.sorted('sequence'):
                if step.step_type == 'question_email':
                    break
                if step.step_type == 'create_ticket':
                    raise ValidationError(_(
                        'An "Email" step type must exist before the '
                        '"Create Ticket" step for a ticket to be created.'))

    def _compute_ticket_count(self):
        tickets_data = self.env['helpdesk.ticket'].sudo()._read_group(
            [('source_id', 'in', self.source_id.ids)], ['source_id'], ['__count'])
        mapped_tickets = {source.id: count for source, count in tickets_data}
        for script in self:
            script.ticket_count = mapped_tickets.get(script.source_id.id, 0)

    def action_view_tickets(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'dotbd_helpdesk_community.action_helpdesk_ticket_all')
        action['domain'] = [('source_id', '=', self.source_id.id)]
        action['context'] = {'create': False}
        return action
