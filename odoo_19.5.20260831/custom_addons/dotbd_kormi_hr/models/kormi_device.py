# -*- coding: utf-8 -*-
"""Enrolled mobile devices and the tokens issued to them.

The token itself is an ordinary res.users.apikeys record; this model is the
audit trail and the revoke button. We never store the key — only its index (the
first 8 characters), which is what Odoo itself keeps to look the key up.
"""
import logging
from datetime import datetime, timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

# res.users.apikeys stores key[:INDEX_SIZE] in its `index` column.
INDEX_SIZE = 8


class KormiDevice(models.Model):
    _name = 'kormi.device'
    _description = 'kormiDotHRM Enrolled Device'
    _order = 'last_seen desc, id desc'
    _rec_name = 'label'

    user_id = fields.Many2one(
        'res.users', required=True, ondelete='cascade', index=True,
        string='User')
    label = fields.Char(
        'Device', required=True, default='Unknown device',
        help='Whatever the app reports — model and OS version, usually.')
    platform = fields.Selection(
        [('android', 'Android'), ('ios', 'iOS'), ('other', 'Other')],
        default='other')
    app_version = fields.Char('App Version')

    key_index = fields.Char(
        'Token Index', readonly=True, index=True,
        help='First %s characters of the API key. The key itself is stored '
             'hashed by Odoo and cannot be recovered.' % INDEX_SIZE)
    apikey_id = fields.Many2one(
        'res.users.apikeys', string='API Key', ondelete='set null',
        readonly=True)
    expires_on = fields.Datetime('Token Expires', readonly=True)

    # ── Push ────────────────────────────────────────────────────────────────
    # Firebase hands the app a registration token that identifies this one
    # install. It is not a credential — it lets this server send to the
    # device, nothing more — but it is rotated by Firebase, so the app
    # re-sends it whenever it changes and the server keeps only the latest.
    fcm_token = fields.Char(
        'Push Token', readonly=True, index=True,
        help='Firebase registration token for this install. Empty until the '
             'app registers one, and cleared when Firebase reports it dead.')
    fcm_token_updated = fields.Datetime('Push Token Updated', readonly=True)

    enrolled_on = fields.Datetime(default=fields.Datetime.now, readonly=True)
    enrolled_ip = fields.Char('Enrolled From', readonly=True)
    last_seen = fields.Datetime('Last Seen', readonly=True)
    last_ip = fields.Char('Last IP', readonly=True)

    revoked = fields.Boolean(default=False, readonly=True)
    revoked_on = fields.Datetime(readonly=True)

    state = fields.Selection(
        [('active', 'Active'), ('expired', 'Expired'), ('revoked', 'Revoked')],
        compute='_compute_state', store=False)

    plaintext_key_display = fields.Char(
        compute='_compute_plaintext_key_display', store=False,
        string='New Token (shown once)',
        help="Only populated in the context of the action that just minted a "
             "key — see action_generate_token(). Never stored, never readable "
             "again after this screen closes.")

    @api.depends_context('kormi_plaintext_key')
    def _compute_plaintext_key_display(self):
        key = self.env.context.get('kormi_plaintext_key')
        for rec in self:
            rec.plaintext_key_display = key or False


    @api.depends('revoked', 'expires_on')
    def _compute_state(self):
        now = fields.Datetime.now()
        for rec in self:
            if rec.revoked:
                rec.state = 'revoked'
            elif rec.expires_on and rec.expires_on < now:
                rec.state = 'expired'
            else:
                rec.state = 'active'

    # ── Enrolment ───────────────────────────────────────────────────────────

    @api.model
    def _mint_key(self, user, label, cfg=None):
        """Mint a fresh res.users.apikeys row for `user`. Returns (apikey, key,
        expiry). Shared by _enrol (new device) and _rotate (existing device) so
        the two can never drift on the with_user()/index-lookup subtleties.
        """
        cfg = cfg or self.env['kormi.config'].get_singleton()
        days = cfg.token_lifetime_days or 0
        expiry = (datetime.now() + timedelta(days=days)) if days > 0 else None

        # CRITICAL: _generate() inserts user_id = self.env.user.id, not a
        # parameter. A plain .sudo()._generate() mints the key on uid 1
        # (OdooBot) with no error raised — measured in Phase 0. The
        # with_user() is what makes this correct, and the assert below is what
        # makes a future refactor fail loudly instead of silently.
        key = self.env['res.users.apikeys'].with_user(user).sudo()._generate(
            'rpc', 'kormiDotHRM — %s' % label, expiry)

        # `index` is a raw SQL column on res.users.apikeys (created via init(),
        # never declared as an ORM field) — it cannot be used in a `search()`
        # domain. _generate() gives us no id back either, so look the row up
        # the same way Odoo itself does internally: by SQL on (user_id, index).
        self.env.cr.execute(
            "SELECT id, user_id FROM res_users_apikeys "
            "WHERE user_id = %s AND index = %s "
            "ORDER BY id DESC LIMIT 1",
            [user.id, key[:INDEX_SIZE]],
        )
        row = self.env.cr.fetchone()
        if not row or row[1] != user.id:
            raise UserError(
                'Token was minted on the wrong account. Refusing to continue.')
        apikey = self.env['res.users.apikeys'].sudo().browse(row[0])
        return apikey, key, expiry

    @api.model
    def _enrol(self, user, label='Unknown device', platform='other',
               app_version=None, ip=None):
        """Mint a token for `user` and record a NEW device. Returns (device, key).

        The plaintext key is returned once and never stored.
        """
        cfg = self.env['kormi.config'].get_singleton()
        apikey, key, expiry = self._mint_key(user, label, cfg=cfg)

        device = self.sudo().create({
            'user_id': user.id,
            'label': label,
            'platform': platform,
            'app_version': app_version,
            'key_index': key[:INDEX_SIZE],
            'apikey_id': apikey.id,
            'expires_on': expiry,
            'enrolled_ip': ip,
        })
        device._enforce_device_limit(cfg)
        _logger.info('kormi: enrolled device %s for uid %s from %s',
                     device.id, user.id, ip or 'n/a')
        return device, key

    def _rotate(self, ip=None):
        """Replace this device's token with a fresh one, in place.

        Same device row throughout — last_seen, enrolled_on, the audit trail,
        all stay attached to one continuous device identity. The OLD key is
        revoked only after the new one is confirmed minted, so a failure here
        can never leave a device holding no working key at all.
        """
        self.ensure_one()
        if self.revoked:
            raise UserError('Cannot refresh a revoked device. Enrol again.')

        cfg = self.env['kormi.config'].get_singleton()
        apikey, key, expiry = self._mint_key(self.user_id, self.label, cfg=cfg)
        old_apikey = self.apikey_id

        self.sudo().write({
            'key_index': key[:INDEX_SIZE],
            'apikey_id': apikey.id,
            'expires_on': expiry,
            'last_seen': fields.Datetime.now(),
            'last_ip': ip,
        })

        if old_apikey and old_apikey.id != apikey.id:
            try:
                old_apikey.sudo().unlink()
            except Exception:
                _logger.exception(
                    'kormi: could not remove superseded key for device %s',
                    self.id)

        _logger.info('kormi: rotated token for device %s (uid %s) from %s',
                     self.id, self.user_id.id, ip or 'n/a')
        return key

    def needs_refresh(self, threshold_days=14):
        """True when this device's token expires within `threshold_days`.

        The app is expected to call /auth/refresh proactively when this is
        true, rather than waiting to be locked out — that is the whole point
        of "silent" renewal.
        """
        self.ensure_one()
        if not self.expires_on or self.revoked:
            return False
        return self.expires_on <= fields.Datetime.now() + timedelta(days=threshold_days)

    def _enforce_device_limit(self, cfg=None):
        """Revoke the oldest devices when the user is over the limit."""
        self.ensure_one()
        cfg = cfg or self.env['kormi.config'].get_singleton()
        limit = cfg.max_devices_per_user or 0
        if limit <= 0:
            return
        active = self.sudo().search(
            [('user_id', '=', self.user_id.id), ('revoked', '=', False)],
            order='enrolled_on desc, id desc')
        for stale in active[limit:]:
            stale._revoke(reason='device limit reached')

    # ── Revocation ──────────────────────────────────────────────────────────

    def _revoke(self, reason=''):
        for rec in self:
            if rec.apikey_id:
                try:
                    rec.apikey_id.sudo().unlink()
                except Exception:
                    _logger.exception(
                        'kormi: could not remove api key for device %s', rec.id)
            rec.sudo().write({'revoked': True,
                              'revoked_on': fields.Datetime.now()})
            _logger.info('kormi: revoked device %s for uid %s (%s)',
                         rec.id, rec.user_id.id, reason or 'manual')

    def action_revoke(self):
        self._revoke(reason='revoked from backend')
        return True

    def touch(self, ip=None):
        """Record that this device just made a call. Best-effort, never raises."""
        try:
            self.sudo().write({'last_seen': fields.Datetime.now(),
                               'last_ip': ip})
        except Exception:
            _logger.exception('kormi: failed to touch device %s', self.ids)

    @api.model
    def _find_by_key_index(self, key):
        if not key:
            return self.browse()
        return self.sudo().search(
            [('key_index', '=', key[:INDEX_SIZE]), ('revoked', '=', False)],
            limit=1)
