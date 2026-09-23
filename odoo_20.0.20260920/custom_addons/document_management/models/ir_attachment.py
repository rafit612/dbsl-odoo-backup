# -*- coding: utf-8 -*-
from odoo import api, models


class IrAttachment(models.Model):
    _inherit = 'ir.attachment'

    @api.model_create_multi
    def create(self, vals_list):
        attachments = super().create(vals_list)
        # Files Centralization: file new business attachments as documents
        if self.env.context.get('skip_document_centralize'):
            return attachments
        Rule = self.env['document.centralize.rule'].sudo()
        for attachment in attachments:
            if (not attachment.res_model
                    or attachment.res_model == 'document.document'
                    or not attachment.res_id
                    or attachment.res_field
                    or attachment.type != 'binary'):
                continue
            rule = Rule._get_rule_for_model(attachment.res_model)
            if rule:
                rule._create_document_for_attachment(attachment)
        return attachments
