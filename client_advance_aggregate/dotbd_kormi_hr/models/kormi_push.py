# -*- coding: utf-8 -*-
"""Sending push notifications through this company's own Firebase project.

The app carries no Firebase configuration of its own. Each company creates a
Firebase project, pastes its values into kormi.config, and from then on the
notifications this module already raises are also delivered to phones — by
that company's project, signed with that company's service account. Nothing
passes through DOT BD Solutions, and one company can never reach another
company's staff.

FCM's HTTP v1 API wants an OAuth2 access token, which is obtained by signing
a JWT with the service account's private key. Odoo 18 and 19 ship neither
PyJWT nor google-auth, so the JWT is built here with `cryptography`, which
every supported version does ship. That keeps the module installable on a
plain Odoo with no pip step — important for an app someone downloads from the
Apps Store.
"""
import base64
import json
import logging
import time

import requests

from odoo import models

_logger = logging.getLogger(__name__)

TOKEN_URL = 'https://oauth2.googleapis.com/token'
SEND_URL = 'https://fcm.googleapis.com/v1/projects/%s/messages:send'
SCOPE = 'https://www.googleapis.com/auth/firebase.messaging'
GRANT = 'urn:ietf:params:oauth:grant-type:jwt-bearer'

# Access tokens last an hour; asking for a new one on every notification
# would add a round trip to Google before every single message.
_token_cache = {}
_TOKEN_MARGIN = 120

# Firebase's own wording for a token that will never work again. The device
# was wiped, the app uninstalled, or Firebase rotated it; either way the row
# is dead and keeping it only slows later sends.
DEAD_TOKEN_ERRORS = ('UNREGISTERED', 'INVALID_ARGUMENT')


def _b64(raw):
    """base64url without padding, which is what JWT wants."""
    return base64.urlsafe_b64encode(raw).rstrip(b'=')


class KormiPush(models.AbstractModel):
    _name = 'kormi.push'
    _description = 'kormiDotHRM Push Delivery'

    # ── Credentials ─────────────────────────────────────────────────────────

    def _access_token(self, service_account):
        """An OAuth2 access token for this service account, or None.

        Cached per client_email until shortly before it expires.
        """
        try:
            account = json.loads(service_account)
        except (TypeError, ValueError):
            _logger.warning('kormi push: service account is not valid JSON')
            return None

        email = account.get('client_email')
        key = account.get('private_key')
        if not email or not key:
            _logger.warning(
                'kormi push: service account has no client_email/private_key')
            return None

        cached = _token_cache.get(email)
        if cached and cached[1] > time.time() + _TOKEN_MARGIN:
            return cached[0]

        assertion = self._signed_jwt(email, key)
        if not assertion:
            return None
        try:
            response = requests.post(
                TOKEN_URL,
                data={'grant_type': GRANT, 'assertion': assertion},
                timeout=20,
            )
            payload = response.json()
        except Exception:
            _logger.exception('kormi push: could not reach Google for a token')
            return None

        token = payload.get('access_token')
        if not token:
            _logger.warning(
                'kormi push: Google refused the service account: %s',
                payload.get('error_description') or payload.get('error'))
            return None

        expires = time.time() + int(payload.get('expires_in') or 3600)
        _token_cache[email] = (token, expires)
        return token

    def _signed_jwt(self, email, private_key):
        """The RS256 assertion Google exchanges for an access token."""
        try:
            from cryptography.hazmat.primitives import hashes, serialization
            from cryptography.hazmat.primitives.asymmetric import padding
        except ImportError:  # pragma: no cover - cryptography ships with Odoo
            _logger.error('kormi push: cryptography is not installed')
            return None

        now = int(time.time())
        header = {'alg': 'RS256', 'typ': 'JWT'}
        claims = {
            'iss': email,
            'scope': SCOPE,
            'aud': TOKEN_URL,
            'iat': now,
            'exp': now + 3600,
        }
        signing_input = b'.'.join((
            _b64(json.dumps(header, separators=(',', ':')).encode()),
            _b64(json.dumps(claims, separators=(',', ':')).encode()),
        ))
        try:
            key = serialization.load_pem_private_key(
                private_key.encode(), password=None)
            signature = key.sign(
                signing_input, padding.PKCS1v15(), hashes.SHA256())
        except Exception:
            _logger.exception('kormi push: the private key could not be used')
            return None
        return b'.'.join((signing_input, _b64(signature))).decode()

    # ── Sending ─────────────────────────────────────────────────────────────

    def send(self, tokens, title, body, data=None, data_only=False, ttl=None):
        """Deliver one notification to [tokens]. Returns (sent, dead tokens).

        [data_only] sends no visible notification, only [data], so the app
        itself decides what to show — an incoming call rings full screen
        instead of arriving as a silent line in the tray. [ttl] (seconds)
        drops a message Firebase could not deliver in time: a call that rang
        a minute ago is no use to a phone that just came back online.

        Never raises. A company with no Firebase project, an expired key or a
        network that is down must not stop the notification being stored, or
        the leave being approved.
        """
        config = self.env['kormi.config'].sudo().get_singleton()
        if not config._push_ready():
            return 0, []

        access_token = self._access_token(config.push_service_account)
        if not access_token:
            return 0, []

        url = SEND_URL % config.push_project_id
        headers = {
            'Authorization': 'Bearer %s' % access_token,
            'Content-Type': 'application/json; charset=UTF-8',
        }
        sent = 0
        dead = []
        # HTTP v1 takes one token per call; there is no multicast. Companies
        # have tens of devices, not thousands, and this runs in a cron rather
        # than in the request that approved the leave.
        for token in tokens:
            android = {'priority': 'high'}
            if ttl:
                android['ttl'] = '%ds' % int(ttl)
            message = {'message': {'token': token, 'android': android}}
            if not data_only:
                message['message']['notification'] = {'title': title, 'body': body}
            if data:
                # FCM requires every data value to be a string.
                message['message']['data'] = {
                    key: str(value) for key, value in data.items()}
            try:
                response = requests.post(
                    url, headers=headers, json=message, timeout=20)
            except Exception:
                _logger.exception('kormi push: send failed')
                continue
            if response.status_code == 200:
                sent += 1
                continue
            reason = self._failure_reason(response)
            if reason in DEAD_TOKEN_ERRORS:
                dead.append(token)
            else:
                _logger.warning(
                    'kormi push: FCM refused a message (%s): %s',
                    response.status_code, reason)
        return sent, dead

    def _failure_reason(self, response):
        """Firebase's error code, e.g. UNREGISTERED, or the raw status."""
        try:
            error = response.json().get('error') or {}
        except ValueError:
            return 'HTTP %s' % response.status_code
        for detail in error.get('details') or []:
            code = detail.get('errorCode')
            if code:
                return code
        return error.get('status') or ('HTTP %s' % response.status_code)
