# -*- coding: utf-8 -*-
from odoo import api, fields, models


class DbslNotice(models.Model):
    _name = 'dbsl.notice'
    _description = 'Important Notice'
    _order = 'priority desc, date desc, id desc'

    name = fields.Char(string='Title', required=True)
    content = fields.Html(string='Content')
    date = fields.Date(string='Date', default=fields.Date.context_today, required=True)
    is_active = fields.Boolean(string='Active', default=True)
    priority = fields.Selection([
        ('0', 'Normal'),
        ('1', 'Important'),
        ('2', 'Urgent'),
    ], string='Priority', default='0', required=True)
    company_id = fields.Many2one('res.company', string='Company',
                                 default=lambda self: self.env.company, required=True)
    created_by = fields.Many2one('res.users', string='Created By',
                                 default=lambda self: self.env.user, readonly=True)
    # Who has already been shown the pop-up.  A notice greets a user once;
    # after that it stays on the board but stops interrupting them.
    seen_user_ids = fields.Many2many(
        'res.users', 'dbsl_notice_seen_user_rel', 'notice_id', 'user_id',
        string='Seen By', copy=False)
    popup_enabled = fields.Boolean(
        string='Show as Pop-up', default=True,
        help="Greet each user with this notice once, the first time they open Odoo.")

    @api.model
    def get_popup_notices(self):
        """Active notices the current user has not been shown yet."""
        notices = self.search([
            ('is_active', '=', True),
            ('popup_enabled', '=', True),
            ('company_id', 'in', self.env.companies.ids),
            ('seen_user_ids', 'not in', self.env.user.id),
        ])
        return [{
            'id': n.id,
            'name': n.name,
            'content': n.content or '',
            'date': n.date and fields.Date.to_string(n.date) or '',
            'priority': n.priority,
        } for n in notices]

    @api.model
    def mark_notices_seen(self, notice_ids):
        """Record that the pop-up was shown, so it does not come back."""
        if not notice_ids:
            return False
        # sudo: a plain employee may read a notice but not write to it, yet
        # they must still be able to dismiss their own pop-up.
        self.browse(notice_ids).sudo().write({
            'seen_user_ids': [(4, self.env.user.id)],
        })
        return True
