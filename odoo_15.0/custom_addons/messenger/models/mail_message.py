from odoo import models, api
import logging
import html2text

_logger = logging.getLogger(__name__)


class MailMessage(models.Model):
    _inherit = 'mail.message'

    @api.model_create_multi
    def create(self, vals_list):
        _logger.info(f"Creating {len(vals_list)} mail messages")
        messages = super(MailMessage, self).create(vals_list)
        # REMOVE ALL THE MESSENGER LOGIC FROM HERE
        return messages