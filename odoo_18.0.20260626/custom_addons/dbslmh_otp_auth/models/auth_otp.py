# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging
import secrets

from odoo import api, fields, models, _

_logger = logging.getLogger(__name__)

# OTP Configuration
OTP_LENGTH = 6
OTP_VALIDITY_SECONDS = 600  # 10 minutes
MAX_OTP_ATTEMPTS = 5
RATE_LIMIT_SECONDS = 60  # Minimum time between OTP requests


class AuthOTP(models.Model):
    _name = 'auth.otp'
    _description = 'Authentication OTP'
    _order = 'create_date desc'

    user_id = fields.Many2one('res.users', string='User', required=True, ondelete='cascade', index=True)
    code = fields.Char(string='OTP Code', required=True)
    delivery_method = fields.Selection([
        ('sms', 'SMS'),
        ('email', 'Email'),
    ], string='Delivery Method', required=True)
    expires_at = fields.Datetime(string='Expires At', required=True)
    attempts = fields.Integer(string='Verification Attempts', default=0)
    is_used = fields.Boolean(string='Used', default=False)
    ip_address = fields.Char(string='IP Address')

    @api.model
    def _generate_otp_code(self):
        """Generate a cryptographically secure random 6-digit OTP code."""
        return ''.join(secrets.choice('0123456789') for _ in range(OTP_LENGTH))

    @api.model
    def _generate_otp(self, user_id, delivery_method):
        """
        Generate and store a new OTP for the user.
        
        :param user_id: ID of the user
        :param delivery_method: 'sms' or 'email'
        :return: The generated OTP code
        """
        from odoo.http import request
        
        # Rate limiting: check if user requested a code recently that is still usable.
        # Only reuse it if it is still valid (not used/locked-out), otherwise a user
        # who exhausted their attempts would be unable to get a working code for the
        # whole rate-limit window even after explicitly requesting a new one.
        recent_otp = self.search([
            ('user_id', '=', user_id),
            ('is_used', '=', False),
            ('attempts', '<', MAX_OTP_ATTEMPTS),
            ('create_date', '>', fields.Datetime.subtract(fields.Datetime.now(), seconds=RATE_LIMIT_SECONDS)),
        ], limit=1)

        if recent_otp:
            _logger.warning("OTP rate limit hit for user %s", user_id)
            # Don't expose rate limiting to user, just resend the existing code
            return recent_otp.code
        
        # Invalidate previous unused OTPs for this user
        old_otps = self.search([
            ('user_id', '=', user_id),
            ('is_used', '=', False),
        ])
        old_otps.write({'is_used': True})
        
        # Generate new OTP
        otp_code = self._generate_otp_code()
        expires_at = fields.Datetime.add(fields.Datetime.now(), seconds=OTP_VALIDITY_SECONDS)
        
        # Get IP address
        ip_address = None
        if request:
            ip_address = request.httprequest.remote_addr
        
        # Create OTP record
        self.create({
            'user_id': user_id,
            'code': otp_code,
            'delivery_method': delivery_method,
            'expires_at': expires_at,
            'ip_address': ip_address,
        })
        
        _logger.info("OTP generated for user %s via %s, expires at %s", user_id, delivery_method, expires_at)
        return otp_code

    @api.model
    def _verify_otp(self, user_id, code):
        """
        Verify the OTP code for a user.
        
        :param user_id: ID of the user
        :param code: The OTP code to verify
        :return: True if valid, False otherwise
        """
        # Find valid OTP
        otp = self.search([
            ('user_id', '=', user_id),
            ('is_used', '=', False),
            ('expires_at', '>', fields.Datetime.now()),
            ('attempts', '<', MAX_OTP_ATTEMPTS),
        ], order='create_date desc', limit=1)
        
        if not otp:
            _logger.info("No valid OTP found for user %s", user_id)
            return False

        # Verify code first so the final allowed attempt can still succeed
        if otp.code.strip() == code.strip():
            otp.is_used = True
            _logger.info("OTP verified successfully for user %s", user_id)
            return True

        # Wrong code: count the attempt
        otp.attempts += 1
        if otp.attempts >= MAX_OTP_ATTEMPTS:
            otp.is_used = True
            _logger.warning("Max OTP attempts exceeded for user %s", user_id)
        else:
            _logger.info("OTP verification failed for user %s (attempt %d)", user_id, otp.attempts)
        return False

    @api.model
    def _cleanup_expired_otps(self):
        """Cron job to clean up expired OTPs."""
        expired = self.search([
            '|',
            ('expires_at', '<', fields.Datetime.now()),
            ('is_used', '=', True),
            ('create_date', '<', fields.Datetime.subtract(fields.Datetime.now(), days=1)),
        ])
        count = len(expired)
        expired.unlink()
        _logger.info("Cleaned up %d expired OTP records", count)
        return True
