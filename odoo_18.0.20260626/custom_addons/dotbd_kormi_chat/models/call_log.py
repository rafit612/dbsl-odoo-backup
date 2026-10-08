# -*- coding: utf-8 -*-
"""One row per call: who rang whom, voice or video, and how it ended.

Odoo 19/20 have discuss.call.history, 18 has nothing, and neither records
missed or declined calls in a way an app can list. This log is written by the
call hooks in discuss.py and behaves the same on every version.
"""
from odoo import api, fields, models


class KormiCallLog(models.Model):
    _name = 'kormi.call.log'
    _description = 'kormiDotHRM Call Log'
    _order = 'start_dt desc, id desc'

    channel_id = fields.Many2one(
        'discuss.channel', required=True, index=True, ondelete='cascade')
    caller_partner_id = fields.Many2one('res.partner', 'Caller', index=True)
    participant_ids = fields.Many2many(
        'res.partner', 'kormi_call_log_partner_rel', 'log_id', 'partner_id',
        string='Joined')
    video = fields.Boolean()
    state = fields.Selection([
        ('ringing', 'Ringing'),
        ('ongoing', 'Ongoing'),
        ('ended', 'Ended'),
        ('missed', 'Missed'),
        ('declined', 'Declined'),
    ], default='ringing', required=True, index=True)
    start_dt = fields.Datetime('Started', default=fields.Datetime.now, required=True)
    answer_dt = fields.Datetime('Answered')
    end_dt = fields.Datetime('Ended')
    duration = fields.Integer(
        'Duration (s)', compute='_compute_duration', store=True,
        help='Seconds from answer to hang-up; 0 for a call nobody answered.')

    @api.depends('answer_dt', 'end_dt')
    def _compute_duration(self):
        for log in self:
            if log.answer_dt and log.end_dt:
                log.duration = max(int((log.end_dt - log.answer_dt).total_seconds()), 0)
            else:
                log.duration = 0

    @api.model
    def _open_for(self, channel):
        return self.sudo().search([
            ('channel_id', '=', channel.id),
            ('state', 'in', ('ringing', 'ongoing')),
        ], limit=1)

    def _close(self, declined=False):
        now = fields.Datetime.now()
        for log in self.sudo():
            if log.state == 'ongoing':
                log.write({'state': 'ended', 'end_dt': now})
            elif log.state == 'ringing':
                log.write({'state': 'declined' if declined else 'missed',
                           'end_dt': now})
