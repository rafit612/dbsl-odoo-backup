# -*- coding: utf-8 -*-
"""Singleton settings for the Kormi HR mobile backend."""
import math

from odoo import api, fields, models

from ._access_setup import ensure_access_rules


class KormiConfig(models.Model):
    _name = 'kormi.config'
    _description = 'Kormi HR Configuration'

    name = fields.Char(default='Kormi HR Configuration', readonly=True)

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

    @api.model
    def get_singleton(self):
        cfg = self.sudo().search([], limit=1)
        if not cfg:
            cfg = self.sudo().create({})
        return cfg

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
