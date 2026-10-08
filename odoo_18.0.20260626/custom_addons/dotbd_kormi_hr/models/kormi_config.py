# -*- coding: utf-8 -*-
"""Singleton settings for the kormiDotHRM mobile backend."""
import math

from odoo import api, fields, models

from ._access_setup import ensure_access_rules


class KormiConfig(models.Model):
    _name = 'kormi.config'
    _description = 'kormiDotHRM Configuration'

    name = fields.Char(default='kormiDotHRM Configuration', readonly=True)

    def _register_hook(self):
        # Runs on every registry build (install, update, and every normal
        # server start) so the ACL/rule rows self-heal regardless of
        # which security schema this server version exposes. See
        # models/_access_setup.py for why this cannot be static XML/CSV.
        super()._register_hook()
        ensure_access_rules(self.env)

    # ── Mobile check-in ─────────────────────────────────────────────────────
    mobile_checkin_enabled = fields.Boolean(
        'Enable Mobile Check-in / Check-out', default=True,
        help='Master switch. GPS coordinates are recorded on each attendance '
             'record when the device supplies them.')

    # ── Geofence: BLOCKS check-in ───────────────────────────────────────────
    geofence_enabled = fields.Boolean(
        'Enforce Geofence', default=False,
        help='Refuse mobile check-in outside a known site. Distinct from '
             '"Show Sites on Map" below, which blocks nothing.')

    # ── Office fence: DISPLAY ONLY ──────────────────────────────────────────
    office_fence_enabled = fields.Boolean(
        'Show Sites on Map', default=True,
        help='Mark attendance records inside/outside a site on the map. '
             'Purely informational — never refuses a check-in.')

    # ── Portal edit policy ──────────────────────────────────────────────────
    portal_edit_requires_approval = fields.Boolean(
        'Portal Edits Need Approval', default=True,
        help='When set, an attendance edit made by a portal user is recorded '
             'as a proposal for a manager to confirm rather than applied '
             'immediately. Recommended.')

    # ── Tokens ──────────────────────────────────────────────────────────────
    # Default is lifetime (0 = never expires). Access is controlled by
    # revocation, not expiry: revoke one device, revoke all of a user's
    # devices, deactivate the kormi.access.grant, or deactivate the res.users
    # record — any of those locks the app out immediately, same call. An
    # expiry is optional extra hardening for customers who want it; it is not
    # how this module expects access to normally be withdrawn.
    token_lifetime_days = fields.Integer(
        'Token Lifetime (days)', default=0,
        help='0 = tokens never expire (default). Access is controlled by '
             'revoking the device, the grant, or the user — not by expiry. '
             'Set a number of days here only if you want tokens to also '
             'expire on their own; the app then refreshes silently before '
             'that date via /auth/refresh.')
    max_devices_per_user = fields.Integer(
        'Max Devices per User', default=3,
        help='Enrolling beyond this revokes the oldest device. 0 = unlimited.')
    require_login_with_token = fields.Boolean(
        'Require Email With Token', default=True,
        help='The app must send the account email alongside the token to sign '
             'in. The token already identifies the account, so this adds a '
             'second thing an attacker needs: a token copied from a device or '
             'a screenshot is useless on its own. Leave on unless you are '
             'integrating a client that cannot supply it.')

    # ── Anti-spoofing ───────────────────────────────────────────────────────
    block_mock_location = fields.Boolean(
        'Refuse Mock Locations', default=True,
        help='Refuse a check-in when the device reports a mocked GPS fix. '
             'The attempt is still recorded.')
    block_rooted_devices = fields.Boolean(
        'Refuse Rooted / Jailbroken Devices', default=False)

    # ── Offline check-in / check-out ────────────────────────────────────────
    offline_punch_enabled = fields.Boolean(
        'Allow Offline Check-in / Check-out', default=True,
        help='Without internet the app asks, keeps the punch with the phone '
             'time and GPS (if any) and sends it when it reconnects. It is '
             'stored marked "Offline" with both times, so managers can tell.')
    offline_punch_max_hours = fields.Integer(
        'Offline Punch Max Age (hours)', default=72,
        help='Older offline punches are refused; HR adds them by hand.')
    offline_punch_review = fields.Boolean(
        'Send Offline Punches to HR Review', default=False,
        help='When a ZKTeco / Hikvision suite review queue is on, offline '
             'punches are also listed there for HR to approve.')

    # ── What the app shows ──────────────────────────────────────────────────
    # Odoo's own payroll is Enterprise only. On Community the attendance
    # suites carry Dot BD payroll instead (dotbd.payslip), so the app has to
    # follow whichever one this database actually has.
    payroll_source = fields.Selection(
        [('auto', 'Whichever is installed'),
         ('native', "Odoo's own payroll"),
         ('dotbd', 'Dot BD payroll (attendance suite)'),
         ('off', 'Do not show payroll')],
        'Payroll in the App', default='auto', required=True,
        help='"Whichever is installed" picks Odoo payroll when hr_payroll is '
             'there (Enterprise) and Dot BD payroll otherwise. Set it '
             'explicitly only when both exist and you want one of them.')
    show_timesheets = fields.Boolean(
        'Show Timesheets', default=True,
        help='My timesheets and weekly totals, when the Timesheets app is '
             'installed. Hidden otherwise.')
    show_leave_balance = fields.Boolean(
        'Show Time-off Balances', default=True,
        help='Per-leave-type balance cards (allocated, approved, pending and '
             'available) on the time-off screens.')

    def _payroll_backend(self):
        """'native', 'dotbd' or False — what the app should draw."""
        self.ensure_one()
        env = self.env
        native = bool(env['ir.module.module'].sudo().search_count([
            ('name', '=', 'hr_payroll'), ('state', '=', 'installed')]))
        dotbd = 'dotbd.payslip' in env
        choice = self.payroll_source
        if choice == 'off':
            return False
        if choice == 'native':
            return 'native' if native else False
        if choice == 'dotbd':
            return 'dotbd' if dotbd else False
        # auto: Odoo's own payroll first, since a database that has it is
        # licensed for it; Dot BD payroll is the Community answer.
        if native:
            return 'native'
        return 'dotbd' if dotbd else False

    def _timesheets_enabled(self):
        self.ensure_one()
        return bool(self.show_timesheets and 'account.analytic.line' in self.env
                    and self.env['ir.module.module'].sudo().search_count([
                        ('name', '=', 'hr_timesheet'), ('state', '=', 'installed')]))

    # ── App notifications ───────────────────────────────────────────────────
    notify_leave_requests = fields.Boolean(
        'Notify Managers of Time-off Requests', default=True,
        help='The approver, manager, department manager and portal managers '
             'whose grant covers the employee are notified. Only internal '
             'users can approve or refuse from the app.')
    notify_leave_decisions = fields.Boolean(
        'Notify Employees of Decisions', default=True,
        help='Pop-up and notification when a request is approved or refused.')
    notify_new_applicants = fields.Boolean(
        'Notify Recruiters of New Applications', default=True,
        help='Internal users with Recruitment access get one notification and '
             'pop-up per batch ("12 people applied"), however the CVs came in: '
             'e-mail, website or entered in Odoo. Needs the Recruitment app.')
    notify_holidays = fields.Boolean('Remind About Public Holidays', default=True)
    notify_mandatory_days = fields.Boolean('Remind About Mandatory Days', default=True)
    holiday_notify_days_before = fields.Integer(
        'Remind Days Before', default=1,
        help='First reminder this many days before the day. 0 = off.')
    holiday_notify_hour = fields.Float(
        'Reminder Time', default=10.0,
        help='Local time of the first reminder (employee time zone).')
    holiday_notify_last_workday = fields.Boolean(
        'Also Remind on Last Working Day', default=True,
        help='Second reminder on the last working day before, during working '
             'hours — a Sunday holiday is announced on Thursday, not on the '
             'weekend.')
    holiday_last_workday_hour = fields.Float('Last Working Day Time', default=15.0)
    holiday_popup_days = fields.Integer(
        'Pop-up Window (days)', default=7,
        help='Show an in-app pop-up at login for days off starting within '
             'this many days.')
    holiday_lookahead_days = fields.Integer(
        'Schedule Ahead (days)', default=30,
        help='How far ahead the phone schedules reminders.')

    # ── Push notifications (this customer's own Firebase project) ───────────
    # The app ships with no Firebase configuration of its own. Each customer
    # creates their own Firebase project and pastes its values here; the app
    # reads them after login and starts Firebase with them. That keeps every
    # company's notifications, and the credentials behind them, inside that
    # company — nothing passes through DOT BD Solutions.
    #
    # The four client fields below are not secrets: they are the same values
    # Google puts in google-services.json, which ships inside every Android
    # app built against that project. The service account IS a secret, and is
    # never sent to the phone — only the server signs with it.
    push_enabled = fields.Boolean(
        'Enable Push Notifications', default=False,
        help='Off until this company supplies its own Firebase project. '
             'With it off the app still shows notifications, but only while '
             'it is open — it reads them from the in-app feed.')
    push_project_id = fields.Char(
        'Firebase Project ID',
        help='Firebase console > Project settings > General > Project ID.')
    push_app_id = fields.Char(
        'Firebase App ID',
        help='The Android app id, like 1:123456789012:android:abc123. '
             'Project settings > Your apps.')
    push_api_key = fields.Char(
        'Firebase API Key',
        help='The Android API key from the same page. Not a secret: it is '
             'built into every app that uses this project.')
    push_sender_id = fields.Char(
        'Firebase Sender ID',
        help='The project number, shown as Sender ID under Cloud Messaging.')
    push_service_account = fields.Text(
        'Service Account JSON',
        groups='dotbd_kormi_hr.group_kormi_admin',
        help='Project settings > Service accounts > Generate new private '
             'key. This signs the messages this server sends. It never '
             'leaves the server and is never sent to a phone. Anyone holding '
             'it can send notifications to this company\'s staff, so treat '
             'it like a password.')

    def _push_client_config(self):
        """The values the phone needs to start Firebase, or {} when unset.

        Deliberately excludes the service account: the phone receives
        messages, it never sends them.
        """
        self.ensure_one()
        if not self.push_enabled:
            return {}
        fields_needed = (
            self.push_project_id,
            self.push_app_id,
            self.push_api_key,
            self.push_sender_id,
        )
        if not all(fields_needed):
            return {}
        return {
            'projectId': self.push_project_id,
            'appId': self.push_app_id,
            'apiKey': self.push_api_key,
            'messagingSenderId': self.push_sender_id,
        }

    def _push_ready(self):
        """True when this server can actually send a message."""
        self.ensure_one()
        return bool(
            self.push_enabled
            and self.sudo().push_service_account
            and self._push_client_config()
        )

    @api.model
    def get_singleton(self):
        cfg = self.sudo().search([], order='id', limit=1)
        if not cfg:
            cfg = self.sudo().create({})
        return cfg

    @api.model
    def action_open_config(self):
        """Settings › Configuration opens the one configuration record.
        A plain form action opened a *new* record each time, so saving it
        made a second configuration the app never reads (the app always
        uses the first): push notifications set up there silently did
        nothing."""
        return {
            'type': 'ir.actions.act_window',
            'name': 'Configuration',
            'res_model': 'kormi.config',
            'view_mode': 'form',
            'res_id': self.get_singleton().id,
            'target': 'current',
            'context': {'create': False, 'delete': False},
        }

    @api.model
    def haversine_distance(self, lat1, lon1, lat2, lon2):
        """Great-circle distance in metres."""
        radius = 6_371_000
        p1, p2 = math.radians(lat1), math.radians(lat2)
        dp = math.radians(lat2 - lat1)
        dl = math.radians(lon2 - lon1)
        a = (math.sin(dp / 2) ** 2
             + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2)
        return radius * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
