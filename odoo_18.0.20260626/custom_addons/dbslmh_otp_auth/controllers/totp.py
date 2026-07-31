import logging
import re

from odoo import http, _
from odoo.addons.auth_totp.controllers.home import Home as AuthTotpHome
from odoo.addons.web.controllers.home import Home as WebHome
from odoo.exceptions import UserError
from odoo.http import request

from ..models.res_users import OTP_MFA_TYPE

_logger = logging.getLogger(__name__)


class OTPWebLogin(WebHome):
    """Stash the raw login credential in the session so the MFA step can tell
    whether the user logged in with an email or a phone number (Odoo core
    never exposes this after the password step)."""

    @http.route()
    def web_login(self, redirect=None, **kw):
        if request.httprequest.method == 'POST' and request.params.get('login'):
            request.session['otp_pre_login'] = request.params.get('login')
        return super().web_login(redirect=redirect, **kw)


class OTPAuthHome(AuthTotpHome):
    """Handle our own mail/SMS OTP MFA type on the shared /web/login/totp page.
    Odoo 18's auth_totp only knows how to verify authenticator-app codes
    (via _totp_check against totp_secret), so this type must be handled here
    instead of by the base controller."""

    @http.route()
    def web_totp(self, redirect=None, **kwargs):
        if request.session.uid or not request.session.pre_uid:
            return super().web_totp(redirect=redirect, **kwargs)

        user = request.env['res.users'].sudo().browse(request.session.pre_uid)
        if not user.exists() or user._mfa_type() != OTP_MFA_TYPE:
            return super().web_totp(redirect=redirect, **kwargs)

        error = None

        if request.httprequest.method == 'POST' and (kwargs.get('send_email') or kwargs.get('send_sms')):
            channel = 'sms' if kwargs.get('send_sms') else 'email'
            try:
                user._send_otp_code(channel=channel)
            except UserError as e:
                error = str(e)
            except Exception:
                _logger.exception("Unable to send OTP code for user %s", user.login)
                error = _("Unable to send the verification code, please try again.")

        elif request.httprequest.method == 'POST' and kwargs.get('totp_token'):
            code = re.sub(r'\s', '', kwargs['totp_token'])
            if request.env['auth.otp'].sudo()._verify_otp(user.id, code):
                request.session.finalize(request.env)
                request.update_env(user=request.session.uid)
                request.update_context(**request.session.context)
                response = request.redirect(self._login_redirect(request.session.uid, redirect=redirect))
                request.session.touch()
                return response
            error = _("Verification failed, please double-check the 6-digit code")

        else:
            # First display of the page: send the initial code
            try:
                user._send_otp_code()
            except UserError as e:
                error = str(e)
            except Exception:
                _logger.exception("Unable to send OTP code for user %s", user.login)
                error = _("Unable to send the verification code, please try again.")

        request.session.touch()
        return request.render('auth_totp.auth_totp_form', {
            'user': user,
            'error': error,
            'redirect': redirect,
        })
