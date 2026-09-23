import logging
from odoo import models, fields, api

_logger = logging.getLogger(__name__)


class MessengerDeviceToken(models.Model):
    _name = 'messenger.device.token'
    _description = 'Messenger FCM Device Token'
    _order = 'last_usage desc'

    name = fields.Char(string='Device Name', required=True, default='Mobile Device')
    token = fields.Char(string='FCM Token', required=True, index=True)
    user_id = fields.Many2one(
        'res.users', string='User', required=True,
        default=lambda self: self.env.user, ondelete='cascade',
    )
    partner_id = fields.Many2one(
        'res.partner', string='Partner', related='user_id.partner_id',
        store=True, readonly=True,
    )
    platform = fields.Selection([
        ('android', 'Android'),
        ('ios', 'iOS'),
        ('web', 'Web'),
    ], string='Platform', default='android')
    active = fields.Boolean(string='Active', default=True)
    last_usage = fields.Datetime(string='Last Usage', default=fields.Datetime.now)

    _token_unique = models.Constraint(
        'unique(token)',
        "Token must be unique per device!",
    )

    @api.model
    def register_token(self, token, platform='android'):
        """ Register or update an FCM token for the current user. """
        if not token:
            return False
            
        existing = self.search([('token', '=', token)], limit=1)
        if existing:
            existing.write({
                'user_id': self.env.user.id,
                'platform': platform,
                'active': True,
                'last_usage': fields.Datetime.now(),
            })
            _logger.info("FCM Token updated for user %s: %s...", self.env.user.name, token[:10])
        else:
            self.create({
                'token': token,
                'user_id': self.env.user.id,
                'platform': platform,
                'active': True,
                'last_usage': fields.Datetime.now(),
                'name': f"{self.env.user.name}'s Device",
            })
            _logger.info("FCM Token registered for user %s: %s...", self.env.user.name, token[:10])
        return True

    @api.model
    def _gc_old_tokens(self):
        """Garbage collect tokens not used in the last 60 days."""
        from datetime import timedelta
        cutoff = fields.Datetime.now() - timedelta(days=60)
        old_tokens = self.search([('last_usage', '<', cutoff)])
        count = len(old_tokens)
        old_tokens.unlink()
        _logger.info("FCM Token GC: removed %d stale tokens", count)
        return True
