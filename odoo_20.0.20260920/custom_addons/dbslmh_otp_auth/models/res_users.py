from datetime import datetime, timedelta
from odoo import api, fields, models, _
from odoo.exceptions import AccessDenied, UserError
from odoo.http import request
from odoo.fields import Domain
import logging

_logger = logging.getLogger(__name__)


class ResUsers(models.Model):
    _inherit = 'res.users'

    # Keep existing field for per-user OTP toggle
    otp_enabled_user = fields.Boolean(
        string='Enable OTP Verification',
        default=False,
        help='Enable OTP (One-Time Password) verification for this user via SMS/Email'
    )

    def _get_login_domain(self, login):
        """Override to support login with phone number or email"""
        domain = super()._get_login_domain(login)
        login_clean = login.strip()
        
        # Compatibility for Odoo 18 (list) and 19 (Domain object)
        if isinstance(domain, list):
            from odoo.osv import expression
            return expression.OR([domain, [('partner_id.phone', '=', login_clean)]])
            
        # Odoo 19+ Domain object
        phone_domain = Domain('partner_id.phone', '=', login_clean)
        return domain | phone_domain

    def _mfa_type(self):
        """Determine if this user requires OTP/2FA"""
        # First check if parent classes require MFA
        r = super()._mfa_type()
        if r is not None:
            return r
        
        # Check global OTP setting
        ICP = self.env['ir.config_parameter'].sudo()
        if not ICP.get_str('dbslmh_otp_auth.otp_enabled', False):
            return None
        
        # Check user-specific OTP toggle
        # Use sudo() to avoid AccessError when called during login/redirect
        user_sudo = self.sudo()
        portal_group = self.env.ref('base.group_portal', raise_if_not_found=False)
        user_group = self.env.ref('base.group_user', raise_if_not_found=False)
        
        is_portal_user = portal_group and portal_group in user_sudo.group_ids
        is_internal_user = user_group and user_group in user_sudo.group_ids
        
        # For internal users: only if they explicitly enabled OTP
        if is_internal_user and not user_sudo.otp_enabled_user:
            return None
        
        # For portal users: check global portal setting OR user's personal toggle
        if is_portal_user:
            portal_otp_enabled = ICP.get_str('dbslmh_otp_auth.otp_portal_users', False)
            # If global portal OTP is enabled OR user enabled it personally
            if portal_otp_enabled or user_sudo.otp_enabled_user:
                return 'totp_mail'
            return None
        
        # For users who explicitly enabled OTP
        if user_sudo.otp_enabled_user:
            return 'totp_mail'
        
        return None

    def _send_totp_mail_code(self):
        """Override to support SMS delivery - auto-detects based on login method"""
        self.ensure_one()
        
        # Use sudo() for all field access to avoid AccessError (Public user context)
        user_sudo = self.sudo()
        
        # Explicit SMS Request from UI
        if request and request.params.get('send_sms'):
            if user_sudo.partner_id.phone:
                _logger.info("Explicit SMS request for user %s", user_sudo.login)
                return self._send_totp_sms_code()
        
        # DUAL DELIVERY for Fresh Signups (created within last 2 minutes)
        # If user is new and has both email and phone, send to BOTH channels.
        if user_sudo.create_date and (datetime.now() - user_sudo.create_date) < timedelta(minutes=2):
            if user_sudo.email and user_sudo.partner_id.phone:
                _logger.info("Fresh signup detected for user %s. Sending Dual OTP (SMS + Email).", user_sudo.login)
                # Send SMS
                try:
                    self._send_totp_sms_code()
                except Exception as e:
                    _logger.warning("Dual OTP: SMS delivery failed: %s", e)
                
                # Continue execution to send Email below (standard flow)
                pass
            
        # Auto-detect delivery method based on login credential
        # Check if user logged in with phone number
        if request and request.session.get('pre_login'):
            login_credential = request.session.get('pre_login')
            
            # Check if login credential matches user's phone
            if user_sudo.partner_id.phone and login_credential == user_sudo.partner_id.phone:
                _logger.info("User %s logged in with phone %s, sending OTP via SMS", user_sudo.login, user_sudo.partner_id.phone)
                return self._send_totp_sms_code()
        
        # Default to email using our custom template
        _logger.info("User logged in with email, sending OTP via custom email template")
        
        # Get the custom template with sudo() to bypass access rights
        template = self.env.ref('dbslmh_otp_auth.mail_template_otp_code', raise_if_not_found=False).sudo()
        if not template:
            _logger.warning("Custom OTP email template not found, falling back to standard.")
            return super()._send_totp_mail_code()
            
        # Get code and expiration
        code, expiration = self._get_totp_mail_code()
        _logger.info("TESTING_SMS_OTP_CODE: %s", code)
        
        # Prepare context for the template
        context = {
            'otp_code': code,
            'ip_address': request.httprequest.remote_addr if request else 'Unknown',
        }
        
        # Determine language
        lang = self.lang or request.env.lang or 'en_US'
        
        # Send the email with sudo()
        template.with_context(**context).send_mail(self.id, force_send=True, email_layout_xmlid='mail.mail_notification_light')
        return

    @api.model
    def signup(self, values, token=None):
        """Override to ensure phone number is explicitly saved to partner."""
        result = super().signup(values, token=token)
        
        # 'result' is (dbname, login, password)
        login = result[1]
        
        # If phone was provided in signup values, force save it
        if values.get('phone') and login:
            # Find the user (using sudo as we might be in public context)
            user = self.sudo().search([('login', '=', login)], limit=1)
            if user:
                _logger.info("Signup Override: Force saving phone %s for user %s", values['phone'], login)
                # Write to partner directly to ensure persistence
                if user.partner_id:
                    user.partner_id.sudo().write({'phone': values['phone']})
                else:
                    user.sudo().write({'phone': values['phone']})
                    
        return result
    
    def _send_totp_sms_code(self):
        """Send OTP code via SMS"""
        self.ensure_one()
        self._totp_rate_limit('send_email')  # Reuse same rate limit
        
        user_sudo = self.sudo()
        phone = user_sudo.partner_id.phone
        if not phone:
            raise UserError(_("Cannot send SMS: user %s has no phone number.", user_sudo.name))
        
        # Get the OTP code
        code, expiration = self._get_totp_mail_code()
        
        # LOGGING FOR TEST AUTOMATION
        _logger.info("TESTING_SMS_OTP_CODE: %s", code)
        
        # Send SMS
        message = _("Your login verification code is: %s\nValid for %s", code, expiration)
        
        try:
            # Use Odoo's SMS infrastructure
            self.env['sms.sms'].sudo().create({
                'number': phone,
                'body': message,
            })._send()
            _logger.info("OTP SMS sent to %s for user %s", phone, user_sudo.login)
        except Exception as e:
            _logger.exception("Failed to send OTP SMS to %s", phone)
            # Fallback to email if SMS fails
            _logger.info("Falling back to email for user %s", user_sudo.login)
            # In dual delivery context, we don't want to double-send email if caller handles it
            # But here _send_totp_sms_code is usually standalone.
            # If called from dual delivery block, caller handles email.
            # We can't easily know caller context, but standard fallback is harmless (worst case = 2 emails)
            return super()._send_totp_mail_code()
