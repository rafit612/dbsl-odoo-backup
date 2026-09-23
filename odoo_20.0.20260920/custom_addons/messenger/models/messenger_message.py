from odoo import models, fields, api
import requests
import json
import logging
import base64

_logger = logging.getLogger(__name__)


class MessengerMessage(models.Model):
    _name = 'messenger.message'
    _description = 'Messenger Message'

    message_text = fields.Text(string="Incoming Message")
    my_message_text = fields.Text(string="My Message")
    received_at = fields.Datetime(string="Received At", default=fields.Datetime.now)
    sender_id = fields.Many2one('messenger.sender', string="Sender", required=True, ondelete="cascade")
    # Field to link to mail.message
    mail_message_id = fields.Many2one('mail.message', string="Mail Message", ondelete="set null")
    # Track if message was sent to Facebook
    sent_to_facebook = fields.Boolean(string="Sent to Facebook", default=False)
    # Store Facebook message ID to prevent duplicates
    facebook_message_id = fields.Char(string="Facebook Message ID")
    # Track message direction
    is_outgoing = fields.Boolean(string="Is Outgoing", default=False)
    attachment_data = fields.Text(string="Attachment Data", help="JSON data of attachments")
    attachment_urls = fields.Text(string="Attachment URLs", help="JSON array of attachment URLs")
    attachment_ids = fields.Many2many('ir.attachment', string="Attachments")
    is_voice_message = fields.Boolean(string="Is Voice Message", default=False)

    @api.model_create_multi
    def create(self, vals_list):
        """Override create to handle outgoing messages automatically"""
        _logger.info(f"Creating messenger message: {vals_list}")

        # Process each vals dictionary to mark outgoing messages
        for vals in vals_list:
            # An outgoing message:
            # Case 1: Has my_message_text but no message_text (text reply)
            # Case 2: Has attachment_ids (file/audio/image)
            # Case 3: Both text and attachments
            if ((vals.get('my_message_text') and not vals.get('message_text')) or
                    vals.get('attachment_ids')):
                vals['is_outgoing'] = True
                _logger.info("Detected outgoing message")

        # In Odoo 18, @api.model_create_multi always passes a list and returns a recordset
        messages = super(MessengerMessage, self).create(vals_list)

        # Auto-send outgoing messages to Messenger / Instagram
        for message in messages:
            if message.is_outgoing and not message.sent_to_facebook:
                has_content = message.my_message_text or message.attachment_ids
                _logger.info(
                    f"Message {message.id}: has_content={has_content}, "
                    f"text='{message.my_message_text}', attachments={message.attachment_ids.ids}")

                if has_content:
                    _logger.info(f"Auto-sending message {message.id} to Facebook")
                    try:
                        success = message.send_message_to_messenger()
                        _logger.info(f"Auto-send result for message {message.id}: {success}")
                    except Exception as e:
                        _logger.error(f"Failed to auto-send message {message.id}: {e}", exc_info=True)
                else:
                    _logger.warning(f"Message {message.id} has no content to send to Facebook")

        return messages

    def send_message_to_messenger(self):
        """Send message with attachments to Facebook Messenger"""
        self.ensure_one()
        _logger.info(f"=== START: Sending message {self.id} to Facebook ===")
        _logger.info(f"Message content: text='{self.my_message_text}', attachments={self.attachment_ids.ids}")

        # Check if this message has already been sent to Facebook
        if self.sent_to_facebook:
            _logger.info(f"Message {self.id} has already been sent to Facebook. Skipping.")
            return True

        # Get sender
        sender = self.sender_id
        if not sender:
            _logger.error("No sender found for message")
            return False
        _logger.info(f"Sender: {sender.id}, PSID: {sender.sender}")

        # Get page from sender to get the correct page access token
        page = self.env['messenger.page'].sudo().search([('name', '=', sender.page_id)], limit=1)

        # Fallback: for Instagram senders, page_id is the Instagram Account ID, not the Facebook Page ID
        if not page and sender.platform == 'instagram':
            instagram_account = self.env['messenger.instagram.account'].sudo().search(
                [('instagram_id', '=', sender.page_id)], limit=1
            )
            if instagram_account and instagram_account.page_id:
                page = instagram_account.page_id
                _logger.info(f"Found page via Instagram account: {page.page_name} (ID: {page.name})")

        if not page:
            _logger.error(f"No page found for page_id: {sender.page_id}")
            return False
        _logger.info(f"Found page: {page.page_name} (ID: {page.name})")

        # Use page-specific access token (CRITICAL for multi-page support)
        access_token = page.access_token
        if not access_token:
            _logger.error(f"No access token found for page: {page.page_name}")
            return False
        _logger.info(f"Using page-specific access token: {access_token[:5]}...")

        # Get graph URL based on platform (Instagram or Facebook)
        if sender.platform == 'instagram':
            _logger.info("Detected Instagram platform, using instagram.setup")
            setup = self.env['instagram.setup'].sudo().search([('active', '=', True)], limit=1)
            if not setup:
                _logger.error("No active Instagram setup found")
                return False
            
            # OVERRIDE access_token with Instagram Setup Token (Required for correct Instagram auth)
            access_token = setup.access_token
        else:
            _logger.info("Using default messenger.setup for Facebook")
            setup = self.env['messenger.setup'].search([], limit=1)
            if not setup:
                _logger.error("No messenger setup found")
                return False

        graph_url = setup.graph_url
        _logger.info(f"Graph URL: {graph_url}")

        senderid = sender.sender  # This is the PSID (Page-Scoped ID) of the user

        # Construct the API URL properly
        if not graph_url.endswith('/'):
            graph_url = graph_url + '/'

        success = True
        platform = sender.platform  # 'instagram' or 'facebook'

        # Send text message if exists
        if self.my_message_text:
            _logger.info(f"Sending text message: '{self.my_message_text}'")
            success = self._send_text_message(graph_url, access_token, senderid, platform)
            _logger.info(f"Text message send result: {success}")

        # Send attachments if any
        if self.attachment_ids:
            _logger.info(f"Sending {len(self.attachment_ids)} attachments")
            for i, attachment in enumerate(self.attachment_ids, 1):
                _logger.info(
                    f"Sending attachment {i}/{len(self.attachment_ids)}: {attachment.name} (ID: {attachment.id})")
                attachment_success = self._send_attachment(graph_url, access_token, senderid, attachment, platform)
                _logger.info(f"Attachment {i} send result: {attachment_success}")
                if not attachment_success:
                    _logger.error(f"Failed to send attachment {i}, stopping")
                    success = False
                    break
        else:
            _logger.info("No attachments to send")

        if success:
            _logger.info(f"Successfully sent message {self.id} to Facebook, updating status")
            self.write({'sent_to_facebook': True})
            # Reset sender's new_count since we're responding
            self.sender_id.write({'new_count': 0})
            _logger.info(f"Message {self.id} marked as sent to Facebook")
        else:
            _logger.error(f"Failed to send message {self.id} to Facebook")

        _logger.info(f"=== END: Sending message {self.id} result: {success} ===")
        return success

    def _send_text_message(self, graph_url, access_token, recipient_id, platform='facebook'):
        """Send text message to Facebook/Instagram"""
        url = f"{graph_url}me/messages"

        # Instagram requires Authorization: Bearer; Facebook accepts both Bearer and query param
        if platform == 'instagram':
            headers = {
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {access_token}'
            }
        else:
            headers = {'Content-Type': 'application/json'}
            url = f"{url}?access_token={access_token}"

        # RESPONSE = reply within the 24-hour standard messaging window (no App Review needed).
        # MESSAGE_TAG + HUMAN_AGENT requires Facebook App Review approval and will return
        # error 2018276 if the app is not approved. Always use RESPONSE for operator replies.
        payload = {
            'recipient': {'id': recipient_id},
            'message': {'text': self.my_message_text},
            'messaging_type': 'RESPONSE',
        }

        _logger.info(f"Sending text message: {self.my_message_text}")

        try:
            response = requests.post(url, headers=headers, data=json.dumps(payload))
            _logger.info(f"Text message response: Status {response.status_code}")

            if response.status_code == 200:
                response_data = response.json()
                facebook_msg_id = response_data.get('message_id')
                if facebook_msg_id:
                    self.write({'facebook_message_id': facebook_msg_id})
                return True
            else:
                _logger.error(f"Failed to send text message: {response.text}")
                return False

        except Exception as e:
            _logger.error(f"Exception sending text message: {str(e)}")
            return False

    def _send_attachment(self, graph_url, access_token, recipient_id, attachment, platform='facebook'):
        """Send attachment to Facebook Messenger / Instagram"""
        _logger.info(f"Sending attachment: {attachment.name}")

        # Instagram requires Authorization: Bearer; Facebook uses query param
        if platform == 'instagram':
            headers = {'Authorization': f'Bearer {access_token}'}
            upload_url = f"{graph_url}me/message_attachments"
        else:
            headers = {}
            upload_url = f"{graph_url}me/message_attachments?access_token={access_token}"

        # Prepare the attachment data
        # Odoo 20: raw already holds the decoded bytes.
        attachment_data = attachment.raw

        # Determine attachment type based on mimetype
        attachment_type = self._get_facebook_attachment_type(attachment.mimetype)
        files = {
            'message': (None, json.dumps({
                'attachment': {
                    'type': attachment_type,
                    'payload': {
                        'is_reusable': True
                    }
                }
            }), 'application/json'),
            'filedata': (attachment.name, attachment_data, attachment.mimetype)
        }

        try:
            upload_response = requests.post(upload_url, headers=headers, files=files)
            _logger.info(f"Upload response: Status {upload_response.status_code}")

            if upload_response.status_code != 200:
                _logger.error(f"Failed to upload attachment: {upload_response.text}")
                return False

            upload_data = upload_response.json()
            attachment_id = upload_data.get('attachment_id')

            if not attachment_id:
                _logger.error("No attachment_id received from Facebook")
                return False

            # Now send the message with the uploaded attachment
            message_url = f"{graph_url}me/messages"

            payload = {
                'recipient': {'id': recipient_id},
                'message': {
                    'attachment': {
                        'type': attachment_type,
                        'payload': {
                            'attachment_id': attachment_id
                        }
                    }
                }
            }

            payload['messaging_type'] = 'RESPONSE'

            if platform == 'instagram':
                send_headers = {
                    'Content-Type': 'application/json',
                    'Authorization': f'Bearer {access_token}'
                }
            else:
                send_headers = {'Content-Type': 'application/json'}
                message_url = f"{message_url}?access_token={access_token}"

            response = requests.post(message_url, headers=send_headers, data=json.dumps(payload))
            _logger.info(f"Attachment message response: Status {response.status_code}")

            if response.status_code == 200:
                _logger.info(f"Successfully sent attachment: {attachment.name}")
                return True
            else:
                _logger.error(f"Failed to send attachment message: {response.text}")
                return False

        except Exception as e:
            _logger.error(f"Exception sending attachment: {str(e)}")
            return False

    def _get_facebook_attachment_type(self, mimetype):
        """Convert MIME type to Facebook attachment type"""
        if mimetype.startswith('image/'):
            return 'image'
        elif mimetype.startswith('audio/'):
            return 'audio'
        elif mimetype.startswith('video/'):
            return 'video'
        else:
            return 'file'

    @api.model
    def find_by_facebook_id(self, facebook_message_id):
        """Find a messenger message by its Facebook message ID"""
        return self.search([('facebook_message_id', '=', facebook_message_id)], limit=1)

    def mark_as_sent(self, facebook_message_id=None):
        """Mark message as sent to Facebook"""
        self.ensure_one()
        update_vals = {'sent_to_facebook': True}
        if facebook_message_id:
            update_vals['facebook_message_id'] = facebook_message_id  # Fixed: was facebook_msg_id
        self.write(update_vals)