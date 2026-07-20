# -- coding: utf-8 --
from odoo import models, fields, api


class AccountAnalyticLine(models.Model):
    _inherit = 'account.analytic.line'

    helpdesk_ticket_id = fields.Many2one(
        'helpdesk.ticket',
        string='Helpdesk Ticket',
        index=True,
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('helpdesk_ticket_id') and not vals.get('project_id'):
                ticket = self.env['helpdesk.ticket'].browse(vals['helpdesk_ticket_id'])
                if ticket.project_id:
                    vals['project_id'] = ticket.project_id.id
        return super().create(vals_list)
