# -*- coding: utf-8 -*-
"""Inbound and outbound SMS audit log."""

from datetime import datetime, time

import pytz

from odoo import api, fields, models


class DotbdVoipSmsLog(models.Model):
    _name = 'dotbd.voip.sms.log'
    _description = 'SMS Log'
    _order = 'received_at desc, id desc'

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one('res.company', required=True, index=True)
    received_at = fields.Datetime(required=True, default=fields.Datetime.now, index=True)
    direction = fields.Selection([
        ('incoming', 'Incoming'), ('outgoing', 'Outgoing'),
    ], required=True, default='incoming', index=True)
    sender = fields.Char(required=True, index=True)
    sender_name = fields.Char()
    body = fields.Text(required=True)
    status = fields.Selection([
        ('received', 'Received'),
        ('forwarded', 'Forwarded to Discuss'),
        ('disabled', 'Forwarding Disabled'),
        ('failed', 'Forwarding Failed'),
        ('queued', 'Queued'),
        ('processing', 'Processing'),
        ('sent', 'Sent'),
        ('delivered', 'Delivered'),
        ('cancelled', 'Cancelled'),
    ], required=True, default='received', index=True)
    error_message = fields.Char()
    partner_id = fields.Many2one('res.partner', index=True)
    crm_lead_ref = fields.Reference(selection=[('crm.lead', 'Opportunity')], string='Opportunity', readonly=True)
    assigned_user_id = fields.Many2one('res.users', string='Forwarded To', index=True)
    channel_id = fields.Many2one('discuss.channel', string='Discuss Chat')
    gateway_message_id = fields.Char(index=True)
    sms_id = fields.Many2one('sms.sms', index=True, copy=False, ondelete='set null')
    sent_by_user_id = fields.Many2one('res.users', string='Sent By', index=True)

    _sql_constraints = [
        ('gateway_message_company_unique', 'UNIQUE(company_id, gateway_message_id)', 'This gateway message has already been logged.'),
    ]

    @api.model
    def action_open_sms_log(self):
        """Open the log on this month's messages without a client-side date expression."""
        today = fields.Date.context_today(self)
        local_start = datetime.combine(today.replace(day=1), time.min)
        timezone = pytz.timezone(self.env.user.tz or 'UTC')
        utc_start = timezone.localize(local_start).astimezone(pytz.UTC).replace(tzinfo=None)
        return {
            'type': 'ir.actions.act_window',
            'name': 'SMS Log',
            'res_model': 'dotbd.voip.sms.log',
            'view_mode': 'list,form',
            'search_view_id': self.env.ref('dotbd_voip.dotbd_voip_sms_log_view_search').id,
            'domain': [('received_at', '>=', fields.Datetime.to_string(utc_start))],
            'context': {'search_default_group_month': 1, 'search_default_group_number': 2},
        }

    @api.depends('sender_name', 'sender')
    def _compute_name(self):
        for record in self:
            record.name = record.sender_name or record.sender or 'Incoming SMS'


class SmsSms(models.Model):
    """Mirror Odoo's SMS composer/queue into the VoIP customer message log."""
    _inherit = 'sms.sms'

    @api.model_create_multi
    def create(self, vals_list):
        sms_records = super().create(vals_list)
        sms_records._dotbd_voip_sync_sms_logs()
        return sms_records

    def write(self, vals):
        result = super().write(vals)
        if 'state' in vals or 'number' in vals or 'body' in vals or 'partner_id' in vals:
            self._dotbd_voip_sync_sms_logs()
        return result

    def _dotbd_voip_sync_sms_logs(self):
        SmsLog = self.env['dotbd.voip.sms.log'].sudo()
        status_map = {
            'outgoing': 'queued', 'process': 'processing', 'pending': 'sent',
            'sent': 'delivered', 'error': 'failed', 'canceled': 'cancelled',
        }
        for sms in self:
            if not sms.number or not sms.body:
                continue
            log = SmsLog.search([('sms_id', '=', sms.id)], limit=1)
            partner = sms.partner_id
            if not partner:
                from .utils import number_tail, numbers_match
                tail = number_tail(sms.number)
                candidates = self.env['res.partner'].sudo().search([
                    '|', ('phone_sanitized', '=like', f'%{tail}'), ('phone', 'ilike', tail[-4:]),
                ], limit=100) if tail else self.env['res.partner']
                partner = next((candidate for candidate in candidates
                                if numbers_match(candidate.phone_sanitized or candidate.phone, sms.number)
                                or ('mobile' in candidate._fields and numbers_match(candidate.mobile, sms.number))), self.env['res.partner'])
            company = sms._get_sms_company()
            values = {
                'company_id': company.id,
                'received_at': sms.create_date or fields.Datetime.now(),
                'direction': 'outgoing',
                'sender': sms.number,
                'sender_name': partner.display_name or False,
                'body': sms.body,
                'status': status_map.get(sms.state, 'failed'),
                'error_message': sms.failure_type or False,
                'partner_id': partner.id or False,
                'sms_id': sms.id,
                'sent_by_user_id': sms.create_uid.id or self.env.uid,
            }
            if log:
                log.write(values)
            else:
                SmsLog.create(values)
