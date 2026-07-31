from datetime import datetime, timedelta
from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.http import request
from odoo.osv import expression
import logging

_logger = logging.getLogger(__name__)

# MFA type for this module's own OTP flow (Odoo 18 has no built-in mail/SMS MFA type,
# unlike 'totp' from auth_totp; our controllers/totp.py handles this type specifically).
OTP_MFA_TYPE = 'dbslmh_otp_mail'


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
        return expression.OR([domain, [('partner_id.phone', '=', login_clean)]])

    def _mfa_type(self):
        """Determine if this user requires OTP/2FA"""
        # First check if parent classes require MFA
        r = super()._mfa_type()
        if r is not None:
            return r

        # Check global OTP setting
        ICP = self.env['ir.config_parameter'].sudo()
        if not ICP.get_param('dbslmh_otp_auth.otp_enabled'):
            return None

        # Check user-specific OTP toggle
        # Use sudo() to avoid AccessError when called during login/redirect
        user_sudo = self.sudo()
        portal_group = self.env.ref('base.group_portal', raise_if_not_found=False)
        user_group = self.env.ref('base.group_user', raise_if_not_found=False)

        is_portal_user = portal_group and portal_group in user_sudo.groups_id
        is_internal_user = user_group and user_group in user_sudo.groups_id

        # For internal users: only if they explicitly enabled OTP
        if is_internal_user and not user_sudo.otp_enabled_user:
            return None

        # For portal users: check global portal setting OR user's personal toggle
        if is_portal_user:
            portal_otp_enabled = ICP.get_param('dbslmh_otp_auth.otp_portal_users')
            # If global portal OTP is enabled OR user enabled it personally
            if portal_otp_enabled or user_sudo.otp_enabled_user:
                return OTP_MFA_TYPE
            return None

        # For users who explicitly enabled OTP
        if user_sudo.otp_enabled_user:
            return OTP_MFA_TYPE

        return None

    def _mfa_url(self):
        """Route our custom MFA type to the shared /web/login/totp page"""
        r = super()._mfa_url()
        if r is not None:
            return r
        if self._mfa_type() == OTP_MFA_TYPE:
            return '/web/login/totp'
        return None

    def _send_otp_code(self, channel=None):
        """
        Generate and deliver an OTP code via SMS or email.

        :param channel: force 'sms' or 'email'; if None, auto-detect based on the
                         credential the user typed on the login page.
        """
        self.ensure_one()
        user_sudo = self.sudo()

        if channel is None:
            login_credential = request.session.get('otp_pre_login') if request else None
            if login_credential and user_sudo.partner_id.phone and login_credential == user_sudo.partner_id.phone:
                channel = 'sms'
            else:
                channel = 'email'

        if channel == 'sms':
            self._send_otp_sms()
        else:
            self._send_otp_email()

        # DUAL DELIVERY for fresh signups (created within last 2 minutes):
        # if the user has both email and phone, also send to the other channel.
        if user_sudo.create_date and (datetime.now() - user_sudo.create_date) < timedelta(minutes=2):
            if user_sudo.email and user_sudo.partner_id.phone:
                other_channel = 'email' if channel == 'sms' else 'sms'
                try:
                    if other_channel == 'sms':
                        self._send_otp_sms()
                    else:
                        self._send_otp_email()
                    _logger.info("Fresh signup detected for user %s. Sent Dual OTP (%s + %s).",
                                 user_sudo.login, channel, other_channel)
                except Exception as e:
                    _logger.warning("Dual OTP: %s delivery failed: %s", other_channel, e)

    def _send_otp_email(self):
        """Send the OTP code via email using our custom template."""
        self.ensure_one()
        user_sudo = self.sudo()

        if not user_sudo.email:
            raise UserError(_("Cannot send email: user %s has no email address.", user_sudo.name))

        code = self.env['auth.otp'].sudo()._generate_otp(self.id, 'email')
        _logger.info("TESTING_SMS_OTP_CODE: %s", code)

        template = self.env.ref('dbslmh_otp_auth.mail_template_otp_code', raise_if_not_found=False)
        if not template:
            _logger.warning("Custom OTP email template not found, OTP email not sent.")
            return

        context = {
            'otp_code': code,
            'ip_address': request.httprequest.remote_addr if request else 'Unknown',
        }
        template.sudo().with_context(**context).send_mail(
            self.id, force_send=True, email_layout_xmlid='mail.mail_notification_light')
        _logger.info("OTP email sent to %s for user %s", user_sudo.email, user_sudo.login)

    def _send_otp_sms(self):
        """Send the OTP code via SMS. Falls back to email if SMS delivery fails."""
        self.ensure_one()
        user_sudo = self.sudo()
        phone = user_sudo.partner_id.phone
        if not phone:
            raise UserError(_("Cannot send SMS: user %s has no phone number.", user_sudo.name))

        code = self.env['auth.otp'].sudo()._generate_otp(self.id, 'sms')
        _logger.info("TESTING_SMS_OTP_CODE: %s", code)

        message = _("Your login verification code is: %s", code)

        try:
            self.env['sms.sms'].sudo().create({
                'number': phone,
                'body': message,
            })._send()
            _logger.info("OTP SMS sent to %s for user %s", phone, user_sudo.login)
        except Exception:
            _logger.exception("Failed to send OTP SMS to %s, falling back to email", phone)
            self._send_otp_email()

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
