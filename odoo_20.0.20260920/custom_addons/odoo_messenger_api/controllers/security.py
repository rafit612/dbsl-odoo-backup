# -*- coding: utf-8 -*-
"""Security / tamper-detection endpoints for the OdooHub mobile app."""
import json
import logging
from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)


def _ok(data):
    return {'success': True, 'data': data}


def _err(msg, code=400):
    return {'success': False, 'error': msg, 'code': code}


class MessengerSecurityController(http.Controller):

    @http.route('/messenger/api/v1/security/event', type='jsonrpc',
                auth='user', methods=['POST'], csrf=False)
    def security_event(self, **kw):
        """
        Mobile app reports a tamper / integrity signal.

        Expected payload (all optional except reason):
          reason             : 'startup' | 'login' | 'trip_start' | ...
          signature_valid    : bool
          signature_sha      : str  (SHA-256 fingerprint of installed APK)
          installer          : str  ('com.android.vending' for Play Store)
          trusted_installer  : bool
          is_rooted          : bool
          is_mock_location   : bool
          is_dev_mode        : bool
          is_debugger_attached : bool

        High-severity events also notify managers via the messaging stack.
        """
        try:
            env = request.env
            event = env['messenger.security.event'].sudo().create({
                'user_id': env.uid,
                'reason': kw.get('reason') or 'unknown',
                'signature_valid': bool(kw.get('signature_valid', True)),
                'signature_sha': kw.get('signature_sha') or '',
                'installer': kw.get('installer') or '',
                'trusted_installer': bool(kw.get('trusted_installer', False)),
                'is_rooted': bool(kw.get('is_rooted', False)),
                'is_mock_location': bool(kw.get('is_mock_location', False)),
                'is_dev_mode': bool(kw.get('is_dev_mode', False)),
                'is_debugger_attached': bool(kw.get('is_debugger_attached', False)),
                'raw': json.dumps(kw, default=str),
            })

            # Notify managers on high-severity events. Severity is computed
            # by the model itself.
            if event.severity in ('high', 'critical'):
                _logger.warning(
                    'Security event [%s] for user %s: signature_valid=%s rooted=%s '
                    'mock=%s installer=%s',
                    event.severity, env.user.name, event.signature_valid,
                    event.is_rooted, event.is_mock_location, event.installer,
                )
                # Best-effort: post in #fleet/admin channel if present
                try:
                    channel = env['discuss.channel'].sudo().search(
                        [('name', '=', 'fleet-admin')], limit=1)
                    if channel:
                        body = (
                            f"⚠️ <b>Security Alert</b> — {event.severity.upper()}<br/>"
                            f"User: {env.user.name}<br/>"
                            f"Trigger: {event.reason}<br/>"
                            f"Signature valid: {event.signature_valid}<br/>"
                            f"Rooted: {event.is_rooted} | "
                            f"Mock-location: {event.is_mock_location}<br/>"
                            f"Installer: {event.installer or '(sideloaded)'}"
                        )
                        channel.message_post(body=body, message_type='comment',
                                             subtype_xmlid='mail.mt_comment')
                except Exception:
                    _logger.exception('failed to post security alert to channel')

            return _ok({'logged': True, 'severity': event.severity, 'id': event.id})
        except Exception as e:
            _logger.exception('security_event error')
            return _err(str(e), 500)

    @http.route('/messenger/api/v1/security/integrity_check', type='jsonrpc',
                auth='user', methods=['POST'], csrf=False)
    def integrity_check(self, **kw):
        """
        Stub for Google Play Integrity API verification.

        The mobile app obtains an integrity token via the Play Integrity API
        and posts it here. Server-side verification requires a Google Cloud
        project with the Play Integrity API enabled — implement in
        messenger.config (cloud_project_number, decryption_key, …).

        Returns {'verified': False, 'reason': 'not_configured'} until set up.
        """
        # TODO: when Google Cloud project is configured:
        #   1. Read cloud_project_number from messenger.config
        #   2. POST https://playintegrity.googleapis.com/v1/<package>:decodeIntegrityToken
        #   3. Verify integrityToken response (deviceIntegrity, appIntegrity, accountDetails)
        #   4. Return verified=True only on full pass
        token = kw.get('integrity_token')
        if not token:
            return _err('integrity_token required')

        cfg = request.env['messenger.config'].sudo().search([], limit=1)
        if not cfg or not getattr(cfg, 'play_integrity_enabled', False):
            return _ok({'verified': False, 'reason': 'not_configured'})

        # Placeholder — a real implementation lives here.
        return _ok({'verified': False, 'reason': 'not_implemented'})
