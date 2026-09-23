from odoo import models, fields, api
import logging
import html2text
import json

_logger = logging.getLogger(__name__)


class DiscussChannel(models.Model):
    _inherit = 'discuss.channel'

    # Track which messenger page this channel belongs to
    messenger_page_id = fields.Many2one(
        'messenger.page',
        string='Messenger Page',
        help='Facebook Page this conversation belongs to'
    )

    def message_post(self, **kwargs):
        """Override to handle voice messages and send to Facebook"""
        _logger.info(f"Message posted to channel {self.id}")

        # Let Odoo handle the message creation normally
        message = super(DiscussChannel, self).message_post(**kwargs)

        # Only process if this is a messenger-linked livechat channel
        if self.channel_type == 'livechat':
            messenger_sender = self.env['messenger.sender'].search([
                ('discuss_channel_id', '=', self.id)
            ], limit=1)

            if messenger_sender and message.author_id and not message.author_guest_id:
                _logger.info(f"Processing outgoing message to Facebook")

                # Extract text
                text = html2text.html2text(message.body) if message.body else ""
                text = text.strip()

                # Check if this is a voice message
                is_voice_message = False
                if message.attachment_ids:
                    for attachment in message.attachment_ids:
                        if (attachment.mimetype and attachment.mimetype.startswith('audio/') and
                            'voice' in attachment.name.lower()):
                            is_voice_message = True
                            break

                # Send to Facebook/Instagram
                if text or message.attachment_ids:
                    vals = {
                        'sender_id': messenger_sender.id,
                        'my_message_text': text,
                        'mail_message_id': message.id,
                        'is_voice_message': is_voice_message,
                    }
                    # Only include attachment_ids when there are actual attachments.
                    # Passing False for a Many2many field raises an ORM error in Odoo 18.
                    if message.attachment_ids:
                        vals['attachment_ids'] = [(6, 0, message.attachment_ids.ids)]

                    messenger_msg = self.env['messenger.message'].create(vals)

                    _logger.info(f"Created messenger message {messenger_msg.id} for Facebook")

        return message