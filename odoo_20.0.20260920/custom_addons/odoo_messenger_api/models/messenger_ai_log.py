# -*- coding: utf-8 -*-
from datetime import date
from odoo import models, fields, api


class MessengerAiUsageLog(models.Model):
    """One row per AI call. Used for cost tracking + per-user rate limiting."""
    _name = 'messenger.ai.usage.log'
    _description = 'Mobile App AI Usage Log'
    _order = 'create_date desc'

    user_id = fields.Many2one('res.users', required=True, ondelete='cascade',
                              default=lambda self: self.env.user)
    feature = fields.Selection([
        ('transcribe', 'Voice Transcription'),
        ('translate', 'Translation'),
        ('summarize', 'Summarization'),
        ('ocr', 'OCR'),
        ('chat', 'Chat / Q&A'),
        ('tts', 'Text-to-Speech'),
    ], required=True)
    provider = fields.Selection([
        ('gemini', 'Gemini'), ('openai', 'OpenAI'), ('glm', 'GLM'),
    ], required=True)
    model = fields.Char()
    success = fields.Boolean(default=True)
    error_msg = fields.Char()
    input_tokens = fields.Integer()
    output_tokens = fields.Integer()
    duration_ms = fields.Integer()

    @api.model
    def count_today_for_user(self, uid):
        return self.sudo().search_count([
            ('user_id', '=', uid),
            ('create_date', '>=', fields.Datetime.to_string(
                fields.Datetime.from_string(
                    fields.Date.context_today(self).isoformat() + ' 00:00:00'))),
        ])
