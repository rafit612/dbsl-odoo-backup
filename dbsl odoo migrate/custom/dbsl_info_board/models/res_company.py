# -*- coding: utf-8 -*-
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    show_widgets = fields.Boolean(string='Show Widgets', default=True)
    show_salat_times = fields.Boolean(string='Show Salat Times')
    show_ramadan_info = fields.Boolean(string='Show Ramadan Info')
    show_hijri_calendar = fields.Boolean(string='Show Hijri Calendar')
    show_bangla_calendar = fields.Boolean(string='Show Bangla Calendar')
    show_project_stats = fields.Boolean(string='Show Project Stats')
    show_sales_stats = fields.Boolean(string='Show Sales Stats')
    show_check_in_time = fields.Boolean(string='Show Check-in Time')
    show_holidays = fields.Boolean(string='Show Public Holidays')
    show_notices = fields.Boolean(string='Show Notices')
    show_birthday_wishes = fields.Boolean(string='Show Birthday Wishes')
    show_time_off_summary = fields.Boolean(string='Show Time Off Summary')
    
    hijri_offset = fields.Integer(string='Hijri Date Offset', default=0, help="Add or subtract days to adjust Hijri date.")
    bangla_offset = fields.Integer(string='Bangla Date Offset', default=0, help="Add or subtract days to adjust Bangla date.")

    # ── Daily Lunch Voting ──────────────────────────────────────────────────
    lunch_voting_enabled = fields.Boolean(
        string='Enable Lunch Voting',
        help="Show the daily 'Do you want lunch today?' vote on the dashboard.")
    lunch_vote_open_time = fields.Float(
        string='Voting Opens At', default=10.0,
        help="Time of day (24h, e.g. 10.0 = 10:00 AM) when voting opens.")
    lunch_vote_close_time = fields.Float(
        string='Voting Closes At', default=11.0,
        help="Time of day (24h, e.g. 11.0 = 11:00 AM) when voting closes. After "
             "this, users can no longer change their vote and the vendor SMS is sent.")
    lunch_vendor_mobile = fields.Char(
        string='Vendor Mobile Number',
        help="Mobile number the lunch-count SMS is sent to at the close time.")
    lunch_sms_template = fields.Text(
        string='Vendor SMS Template',
        default=lambda self: _LUNCH_SMS_DEFAULT,
        help="Message sent to the vendor. Tokens: {count} {company} {date}.")
    # Binary (not Image) so animated GIFs are stored byte-for-byte and keep
    # animating — Odoo's Image field can flatten/reject GIFs.
    lunch_vote_image = fields.Binary(
        string='Lunch Voting Image',
        attachment=True,
        help="Optional image or animated GIF (e.g. today's menu) shown in the "
             "voting popup/card.")
    lunch_vote_image_filename = fields.Char(string='Lunch Voting Image Filename')
    lunch_voting_user_ids = fields.Many2many(
        'res.users', 'dbsl_lunch_voting_user_rel', 'company_id', 'user_id',
        string='Lunch Voting Users',
        help="Only these users see the lunch vote. If empty, nobody sees it.")

    # ── Lunch pricing / subsidy ─────────────────────────────────────────────
    lunch_full_amount = fields.Float(
        string='Full Lunch Amount', default=80.0,
        help="Full price of one lunch (e.g. 80). Non-subsidised people pay this.")
    lunch_company_amount = fields.Float(
        string='Company Pays (Subsidy)', default=60.0,
        help="Amount the company pays per lunch for subsidised people (e.g. 60).")
    lunch_subsidy_user_ids = fields.Many2many(
        'res.users', 'dbsl_lunch_subsidy_user_rel', 'company_id', 'user_id',
        string='Subsidised Users',
        help="People the company subsidises. They are NOT shown the 'you have to "
             "pay' note. Everyone else sees they must pay the full lunch amount.")


_LUNCH_SMS_DEFAULT = (
    "Total {count} people want lunch by {company}. Please provide timely."
)
