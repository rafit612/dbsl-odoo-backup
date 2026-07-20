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

    @api.model
    def create(self, vals_list):
        """Override create to handle outgoing messages automatically"""
        # Odoo 18: create() receives a dict or list depending on how it's called
        # Make it compatible with both
        is_single = not isinstance(vals_list, list)
        if is_single:
            vals_list = [vals_list]

        _logger.info(f"Creating messenger message: {vals_list}")

        # Process each vals dictionary
        for vals in vals_list:
            # Check if this is an outgoing message
            # Case 1: Has my_message_text but no message_text (text message)
            # Case 2: Has attachment_ids (file/audio message)
            # Case 3: Both text and attachments
            if ((vals.get('my_message_text') and not vals.get('message_text')) or
                    vals.get('attachment_ids')):
                vals['is_outgoing'] = True
                _logger.info("Detected outgoing message")

        # Call super with the correct format for Odoo 18
        if is_single:
            messages = super(MessengerMessage, self).create(vals_list[0])
        else:
            messages = super(MessengerMessage, self).create(vals_list)

        # Auto-send outgoing messages to Facebook
        # Ensure messages is iterable
        if not hasattr(messages, '__iter__'):
            messages = [messages]

        for message in messages:
            if message.is_outgoing and not message.sent_to_facebook:
                # Check if message has content to send
                has_content = message.my_message_text or message.attachment_ids
                _logger.info(
                    f"Message {message.id}: has_content={has_content}, text='{message.my_message_text}', attachments={message.attachment_ids.ids}")

                if has_content:
                    _logger.info(f"Auto-sending message {message.id} to {message.sender_id.platform.upper() if message.sender_id else 'UNKNOWN'}")
                    try:
                        success = message.send_message_to_messenger()
                        _logger.info(f"Auto-send result for message {message.id}: {success}")
                    except Exception as e:
                        _logger.error(f"Failed to auto-send message {message.id}: {e}", exc_info=True)
                else:
                    _logger.warning(f"Message {message.id} has no content to send to Facebook")

        return messages

    def send_message_to_messenger(self):
        """Send message to Facebook Messenger or Instagram via Messenger API"""
        self.ensure_one()
        platform_label = self.sender_id.platform.upper() if self.sender_id else 'UNKNOWN'
        _logger.info(f"=== START: Sending message {self.id} to {platform_label} ===")
        _logger.info(f"Message content: text='{self.my_message_text}', attachments={self.attachment_ids.ids}")

        # Check if this message has already been sent
        if self.sent_to_facebook:
            _logger.info(f"Message {self.id} has already been sent to {platform_label}. Skipping.")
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

        # Token + URL selection per platform:
        # Instagram: uses Instagram Access Token (IGAAq...) + graph.instagram.com
        #   - IGAAq token has instagram_manage_messages from Instagram Business Login OAuth
        #   - Requires Authorization: Bearer header (NOT ?access_token= query param)
        # Facebook: uses Facebook Page Access Token (EAAKe...) + graph.facebook.com
        if sender.platform == 'instagram':
            _logger.info("Instagram platform — using Instagram Access Token + instagram.setup graph URL")
            instagram_setup = self.env['instagram.setup'].sudo().search([('active', '=', True)], limit=1)
            if not instagram_setup or not instagram_setup.access_token:
                _logger.error("No active Instagram setup or access token found")
                return False
            access_token = instagram_setup.access_token
            graph_url = instagram_setup.graph_url
            _logger.info(f"Using Instagram access token: {access_token[:5]}... | Graph URL: {graph_url}")
        else:
            messenger_setup = self.env['messenger.setup'].search([], limit=1)
            if not messenger_setup:
                _logger.error("No messenger setup found")
                return False
            access_token = page.access_token
            if not access_token:
                _logger.error(f"No access token found for page: {page.page_name}")
                return False
            graph_url = messenger_setup.graph_url
            _logger.info(f"Using Facebook Page access token: {access_token[:5]}... | Graph URL: {graph_url}")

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
            _logger.info(f"Successfully sent message {self.id} to {platform_label}, updating status")
            self.write({'sent_to_facebook': True})
            # Reset sender's new_count since we're responding
            self.sender_id.write({'new_count': 0})
            _logger.info(f"Message {self.id} marked as sent to {platform_label}")
        else:
            _logger.error(f"Failed to send message {self.id} to {platform_label}")

        _logger.info(f"=== END: Sending message {self.id} to {platform_label} result: {success} ===")
        return success

    def _send_text_message(self, graph_url, access_token, recipient_id, platform='facebook'):
        """Send text message to Facebook or Instagram via Messenger API"""

        # Instagram requires Authorization: Bearer header (not ?access_token= query param)
        # Facebook accepts query param
        if platform == 'instagram':
            url = f"{graph_url}me/messages"
            headers = {
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {access_token}'
            }
        else:
            url = f"{graph_url}me/messages?access_token={access_token}"
            headers = {'Content-Type': 'application/json'}

        # Instagram triggers 'Human Agent' App Review errors if this tag is present
        payload = {
            'recipient': {'id': recipient_id},
            'message': {'text': self.my_message_text}
        }

        if platform != 'instagram':
            payload['messaging_type'] = 'MESSAGE_TAG'
            payload['tag'] = 'HUMAN_AGENT'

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
        """Send attachment to Facebook or Instagram via Messenger API"""
        _logger.info(f"Sending attachment: {attachment.name}")

        # Instagram requires Authorization: Bearer header; Facebook uses query param
        if platform == 'instagram':
            upload_url = f"{graph_url}me/message_attachments"
            upload_headers = {'Authorization': f'Bearer {access_token}'}
        else:
            upload_url = f"{graph_url}me/message_attachments?access_token={access_token}"
            upload_headers = {}

        # Prepare the attachment data
        attachment_data = base64.b64decode(attachment.datas)

        # Determine attachment type based on mimetype
        attachment_type = self._get_facebook_attachment_type(attachment.mimetype)

        # Upload the attachment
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
            upload_response = requests.post(upload_url, headers=upload_headers, files=files)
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
            if platform == 'instagram':
                message_url = f"{graph_url}me/messages"
                headers = {
                    'Content-Type': 'application/json',
                    'Authorization': f'Bearer {access_token}'
                }
            else:
                message_url = f"{graph_url}me/messages?access_token={access_token}"
                headers = {'Content-Type': 'application/json'}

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

            # Instagram triggers 'Human Agent' App Review errors if this tag is present
            if platform != 'instagram':
                payload['messaging_type'] = 'MESSAGE_TAG'
                payload['tag'] = 'HUMAN_AGENT'

            response = requests.post(message_url, headers=headers, data=json.dumps(payload))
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