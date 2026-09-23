# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class QaBugReportInherit(models.Model):
    _inherit = 'qa.bug.report'

    ticket_source_id = fields.Many2one(
        'qa.ticket', string='Source Ticket',
        help="The ticket that was escalated to this bug report.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        # Auto-link bug back to source ticket
        for record in records:
            ticket_id = self.env.context.get('default_ticket_source_id')
            if ticket_id:
                ticket = self.env['qa.ticket'].browse(ticket_id)
                if ticket.exists():
                    ticket.action_link_bug(record.id)
                    record.ticket_source_id = ticket_id
        return records
