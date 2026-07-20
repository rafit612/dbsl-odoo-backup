# -- coding: utf-8 --
from odoo import models, fields, api


class Digest(models.Model):
    _inherit = 'digest.digest'

    kpi_helpdesk_tickets_open = fields.Boolean(string='Open Tickets')
    kpi_helpdesk_tickets_open_value = fields.Integer(
        compute='_compute_kpi_helpdesk_tickets_open_value',
    )
    kpi_helpdesk_tickets_closed = fields.Boolean(string='Tickets Closed Today')
    kpi_helpdesk_tickets_closed_value = fields.Integer(
        compute='_compute_kpi_helpdesk_tickets_closed_value',
    )
    kpi_helpdesk_rating_avg = fields.Boolean(string='Avg. Customer Rating')
    kpi_helpdesk_rating_avg_value = fields.Float(
        compute='_compute_kpi_helpdesk_rating_avg_value',
        digits=(4, 2),
    )

    def _compute_kpi_helpdesk_tickets_open_value(self):
        for record in self:
            record.kpi_helpdesk_tickets_open_value = self.env['helpdesk.ticket'].search_count([
                ('state', 'not in', ('closed', 'cancelled', 'resolved')),
            ])

    def _compute_kpi_helpdesk_tickets_closed_value(self):
        import datetime
        today_start = fields.Datetime.today()
        for record in self:
            record.kpi_helpdesk_tickets_closed_value = self.env['helpdesk.ticket'].search_count([
                ('state', 'in', ('closed', 'resolved')),
                ('closed_date', '>=', today_start),
            ])

    def _compute_kpi_helpdesk_rating_avg_value(self):
        for record in self:
            tickets = self.env['helpdesk.ticket'].search([
                ('rating_count', '>', 0),
            ])
            if tickets:
                record.kpi_helpdesk_rating_avg_value = sum(
                    t.rating_last_value for t in tickets if t.rating_last_value
                ) / len(tickets)
            else:
                record.kpi_helpdesk_rating_avg_value = 0.0

    def _get_kpis_actions(self, company, user):
        res = super()._get_kpis_actions(company, user)
        res['kpi_helpdesk_tickets_open'] = 'dotbd_helpdesk_community.action_helpdesk_ticket'
        res['kpi_helpdesk_tickets_closed'] = 'dotbd_helpdesk_community.action_helpdesk_ticket'
        res['kpi_helpdesk_rating_avg'] = 'dotbd_helpdesk_community.action_helpdesk_ticket'
        return res
