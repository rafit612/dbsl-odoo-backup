from odoo import models, api
import logging

_logger = logging.getLogger(__name__)


class MailMessage(models.Model):
    _inherit = 'mail.message'

    @api.model_create_multi
    def create(self, vals_list):
        _logger.info(f"Creating {len(vals_list)} mail messages")
        messages = super(MailMessage, self).create(vals_list)
        # Conversation routing: customer messages start the waiting timer (and reopen or
        # route the chat), team replies stop it. Internal notes are not chat traffic.
        chat_messages = messages.filtered(
            lambda m: m.model == 'discuss.channel' and m.res_id and m.message_type == 'comment')
        if chat_messages:
            channels = self.env['discuss.channel'].sudo().browse(chat_messages.mapped('res_id')).exists()
            meta_channels = channels.filtered('messenger_page_id')
            for message in chat_messages:
                channel = meta_channels.filtered(lambda c: c.id == message.res_id)
                if channel:
                    channel._messenger_track(message)
        return messages
