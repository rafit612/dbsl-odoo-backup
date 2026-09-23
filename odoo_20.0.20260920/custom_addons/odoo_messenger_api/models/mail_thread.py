import json
import logging
import os
import glob
import re

from odoo import models, api

_logger = logging.getLogger(__name__)


class MailThread(models.AbstractModel):
    _inherit = 'mail.thread'

    def _notify_thread(self, message, **kwargs):
        """Override to trigger FCM push notifications to mobile devices."""
        # Odoo 20 dropped the msg_vals argument and validates the kwargs it
        # receives (mail_thread._raise_for_invalid_parameters), so passing it
        # through raises on every webclient bootstrap.
        recipients_data = super()._notify_thread(message, **kwargs)

        # Extract partner IDs to notify (exclude the message author)
        partner_ids = []
        author_id = message.author_id.id if message.author_id else False

        if isinstance(recipients_data, list):
            for r in recipients_data:
                pid = r.get('id')
                if pid and r.get('active') and pid != author_id:
                    partner_ids.append(pid)

        # Fallback: use message.partner_ids (mentions, DMs)
        if not partner_ids and message.partner_ids:
            partner_ids = [p.id for p in message.partner_ids if p.id != author_id]

        if partner_ids:
            try:
                self.sudo()._send_fcm_notification(partner_ids, message)
            except Exception:
                _logger.exception("FCM notification failed (non-blocking)")

        return recipients_data

    @staticmethod
    def _find_firebase_credentials():
        """Auto-discover and decrypt Firebase credentials from the module directory."""
        import tempfile
        module_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

        # 1. Try encrypted .enc file first (production)
        enc_pattern = os.path.join(module_dir, 'firebase_credentials.enc')
        if os.path.isfile(enc_pattern):
            try:
                import base64
                with open(enc_pattern, 'r') as f:
                    encoded = f.read().strip()
                encrypted = base64.b64decode(encoded)
                key = b'OdooMessengerFCM2025SecretKey!@#'
                decrypted = bytes([encrypted[i] ^ key[i % len(key)] for i in range(len(encrypted))])
                # Write decrypted JSON to a temp file for firebase_admin
                tmp = tempfile.NamedTemporaryFile(
                    mode='w', suffix='.json', delete=False, prefix='fcm_cred_'
                )
                tmp.write(decrypted.decode('utf-8'))
                tmp.close()
                _logger.info("FCM: Decrypted credentials from %s", enc_pattern)
                return tmp.name
            except Exception as e:
                _logger.warning("FCM: Failed to decrypt %s: %s", enc_pattern, e)

        # 2. Fallback: raw JSON (development only)
        json_pattern = os.path.join(module_dir, '*firebase*adminsdk*.json')
        matches = glob.glob(json_pattern)
        if matches:
            _logger.info("FCM: Using unencrypted credentials at %s", matches[0])
            return matches[0]

        return None

    def _send_fcm_notification(self, partner_ids, message=None, fcm_payload=None):
        """Send FCM push notification to registered mobile devices.
        If fcm_payload is provided, it is sent directly (useful for data-only messages like calls).
        Otherwise, a standard notification payload is built from the message.
        """
        tokens = self.env['messenger.device.token'].search([
            ('partner_id', 'in', partner_ids),
            ('active', '=', True),
        ])
        if not tokens:
            return

        payload = fcm_payload
        if not payload and message:
            # Build standard message notification payload
            author_name = message.author_id.name or "Odoo Messenger"
            body = message.body or "New Message"
            clean_body = re.sub(r'<[^>]+>', '', body)[:150]

            channel_id = ''
            channel_name = ''
            if message.model == 'discuss.channel' and message.res_id:
                channel_id = str(message.res_id)
                try:
                    channel = self.env['discuss.channel'].browse(message.res_id)
                    channel_name = channel.name or ''
                except Exception:
                    pass

            payload = {
                'notification': {
                    'title': channel_name or author_name,
                    'body': f"{author_name}: {clean_body}" if channel_name else clean_body,
                },
                'data': {
                    'channel_id': channel_id,
                    'message_id': str(message.id),
                    'model': message.model or '',
                    'author_name': author_name,
                    'click_action': 'FLUTTER_NOTIFICATION_CLICK',
                    'type': 'message',
                },
            }

        if not payload:
            return

        token_list = [t.token for t in tokens]

        # ─── Firebase Admin SDK (auto-configured from module directory) ───
        try:
            import firebase_admin
            from firebase_admin import credentials, messaging

            if not firebase_admin._apps:
                cred_path = self._find_firebase_credentials()
                if cred_path:
                    cred = credentials.Certificate(cred_path)
                    firebase_admin.initialize_app(cred)
                else:
                    _logger.warning(
                        "FCM: No Firebase credentials JSON found in module directory. "
                        "Place your *firebase*adminsdk*.json file in the odoo_messenger_api folder."
                    )
                    return

            if firebase_admin._apps:
                # If there's a notification block, send it. Otherwise, send data-only.
                has_notification = 'notification' in payload
                fcm_message = messaging.MulticastMessage(
                    notification=messaging.Notification(
                        title=payload['notification']['title'],
                        body=payload['notification']['body'],
                    ) if has_notification else None,
                    android=messaging.AndroidConfig(
                        priority='high',
                        notification=messaging.AndroidNotification(
                            channel_id='high_importance_channel',
                            sound='notification_sound',
                        ) if has_notification else None,
                    ),
                    data=payload.get('data', {}),
                    tokens=token_list,
                )
                response = messaging.send_each_for_multicast(fcm_message)
                _logger.info(
                    "FCM: sent %d/%d successfully",
                    response.success_count, len(token_list)
                )
                # Deactivate tokens that failed with unregistered error
                for idx, send_response in enumerate(response.responses):
                    if send_response.exception and 'UNREGISTERED' in str(send_response.exception):
                        bad_token = self.env['messenger.device.token'].search(
                            [('token', '=', token_list[idx])], limit=1
                        )
                        if bad_token:
                            bad_token.active = False
        except ImportError:
            _logger.warning("firebase-admin not installed. Run: pip install firebase-admin")
        except Exception as e:
            _logger.exception("FCM send error: %s", e)
