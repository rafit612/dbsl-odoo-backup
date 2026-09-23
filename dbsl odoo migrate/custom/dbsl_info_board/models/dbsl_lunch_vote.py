# -*- coding: utf-8 -*-
"""Daily lunch voting.

Each eligible user answers "Do you want lunch today?" within a configurable
daily window (default 10:00–11:00). At the close time a cron sends the vendor an
SMS with the total number of "yes" votes. Templates, window, vendor number,
image and the eligible-user list are all configured per company.
"""
import logging
from datetime import datetime

import pytz

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

DEFAULT_LUNCH_SMS = (
    "Total {count} people want lunch by {company}. Please provide timely."
)


class DbslLunchVote(models.Model):
    _name = 'dbsl.lunch.vote'
    _description = 'Daily Lunch Vote'
    _order = 'date desc, id desc'

    date = fields.Date(string='Date', required=True, index=True,
                       default=fields.Date.context_today)
    user_id = fields.Many2one('res.users', string='User', required=True,
                              index=True, ondelete='cascade',
                              default=lambda self: self.env.user.id)
    choice = fields.Selection([('yes', 'Yes'), ('no', 'No')],
                              string='Wants Lunch', required=True, default='yes')
    company_id = fields.Many2one('res.company', string='Company', required=True,
                                 index=True,
                                 default=lambda self: self.env.company.id)

    _sql_constraints = [
        ('unique_user_day',
         'unique(user_id, date, company_id)',
         'A user can only have one lunch vote per day.'),
    ]

    # ── Day / window helpers ──────────────────────────────────────────────────
    # Lunch voting runs every day EXCEPT Friday (weekday 4).
    LUNCH_OFF_WEEKDAY = 4

    @api.model
    def is_lunch_day(self, day):
        """True when voting runs on ``day`` (every day except Friday)."""
        return day.weekday() != self.LUNCH_OFF_WEEKDAY

    @api.model
    def _company_tz(self, company):
        tz_name = self.env.user.tz or company.partner_id.tz or 'UTC'
        return pytz.timezone(tz_name) if tz_name in pytz.all_timezones else pytz.utc

    @api.model
    def _now_local_float(self, company):
        """Current time as float-hours in the company/user timezone."""
        now = datetime.now(self._company_tz(company))
        return now.hour + now.minute / 60.0

    @api.model
    def _local_today(self, company):
        """Today's date in the company/user timezone."""
        return datetime.now(self._company_tz(company)).date()

    @api.model
    def get_window(self, company):
        """Return the voting-window state for today for ``company``."""
        open_time = company.lunch_vote_open_time or 0.0
        close_time = company.lunch_vote_close_time or 0.0
        now_f = self._now_local_float(company)
        is_open = open_time <= now_f < close_time if close_time > open_time else False
        not_yet = now_f < open_time
        return {
            'open_time': open_time,
            'close_time': close_time,
            'is_open': is_open,
            'not_yet': not_yet,
            'closed': not is_open and not not_yet,
        }

    # ── Vendor SMS cron ───────────────────────────────────────────────────────
    @api.model
    def cron_send_vendor_sms(self):
        """At each company's close time, SMS the vendor the total 'yes' count."""
        ICP = self.env['ir.config_parameter'].sudo()
        companies = self.env['res.company'].sudo().search([
            ('lunch_voting_enabled', '=', True),
            ('lunch_vendor_mobile', '!=', False),
        ])
        for company in companies:
            today = self._local_today(company)
            # Voting runs every day except Friday — no SMS on the off day.
            if not self.is_lunch_day(today):
                continue
            now_f = self._now_local_float(company)
            # Fire once the close time has passed (hourly cron); guard per day.
            if now_f < (company.lunch_vote_close_time or 0.0):
                continue
            sent_key = 'dbsl_info_board.lunch_sms_sent_%s' % company.id
            if ICP.get_param(sent_key) == str(today):
                continue

            yes_count = self.sudo().search_count([
                ('company_id', '=', company.id),
                ('date', '=', today),
                ('choice', '=', 'yes'),
            ])
            template = company.lunch_sms_template or DEFAULT_LUNCH_SMS
            body = self._render_template(template, {
                'count': yes_count,
                'company': company.name,
                'date': today.strftime('%d %b %Y'),
            })
            self._send_vendor_sms(company.lunch_vendor_mobile, body)
            ICP.set_param(sent_key, str(today))
            _logger.info(
                "Lunch vote: vendor SMS for %s sent (%s yes votes).",
                company.name, yes_count)

    def _render_template(self, template, tokens):
        text = template or ''
        for key, value in tokens.items():
            text = text.replace('{%s}' % key, str(value if value is not None else ''))
        return text

    def _send_vendor_sms(self, number, body):
        """Send via Odoo native SMS (soft dependency on the `sms` module)."""
        if 'sms.sms' not in self.env:
            _logger.warning(
                "Lunch vote: SMS module not installed — vendor SMS skipped.")
            return False
        try:
            self.env['sms.sms'].sudo().create({
                'number': number,
                'body': body,
            }).send()
            return True
        except Exception as e:
            _logger.warning("Lunch vote: vendor SMS failed: %s", e)
            return False
