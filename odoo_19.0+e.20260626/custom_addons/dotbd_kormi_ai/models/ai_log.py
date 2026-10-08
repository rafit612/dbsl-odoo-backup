# -*- coding: utf-8 -*-
"""Every question asked of the assistant, with the tools it used."""
from datetime import timedelta

from odoo import api, fields, models

from odoo.addons.dotbd_kormi_hr.models._access_setup import ensure_access_rules

AI_ACCESS_RULES = [
    ('kormi.ai.log', 'kormi.ai.log officer', 'dotbd_kormi_hr.group_kormi_officer', 'r', None),
    ('kormi.ai.log', 'kormi.ai.log admin', 'dotbd_kormi_hr.group_kormi_admin', 'rd', None),
]


class KormiAiLog(models.Model):
    _name = 'kormi.ai.log'
    _description = 'kormiDotHRM AI Question'
    _order = 'create_date desc, id desc'
    _rec_name = 'question'

    user_id = fields.Many2one('res.users', required=True, index=True, ondelete='cascade')
    question = fields.Text(required=True)
    answer = fields.Text()
    tools_used = fields.Char('Tools Used')
    provider = fields.Char()
    model = fields.Char()
    input_tokens = fields.Integer()
    output_tokens = fields.Integer()
    duration_ms = fields.Integer('Duration (ms)')
    state = fields.Selection([
        ('answered', 'Answered'),
        ('refused', 'Refused'),
        ('failed', 'Failed'),
    ], default='answered', index=True)
    error = fields.Char()
    channel = fields.Selection([('text', 'Message'), ('voice', 'Voice'), ('feature', 'AI feature')],
                               default='text')
    feature = fields.Char(help='Which AI feature asked (insights, digest, receipt…).')
    references = fields.Char(help='Documents and data the answer came from.')

    def _register_hook(self):
        super()._register_hook()
        ensure_access_rules(self.env, AI_ACCESS_RULES)

    @api.model
    def _tokens_since(self, since, user=None):
        domain = [('create_date', '>=', since)]
        if user:
            domain.append(('user_id', '=', user.id))
        rows = self.sudo()._read_group(domain, [], ['input_tokens:sum', 'output_tokens:sum'])
        (tokens_in, tokens_out), = rows
        return (tokens_in or 0) + (tokens_out or 0)

    @api.model
    def _asked_last_hour(self, user):
        since = fields.Datetime.now() - timedelta(hours=1)
        return self.sudo().search_count([('user_id', '=', user.id), ('create_date', '>=', since),
                                         ('channel', '!=', 'feature')])
