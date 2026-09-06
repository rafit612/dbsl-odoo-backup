# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import api, fields, models


class MessengerAiConversation(models.Model):
    _name = 'messenger.ai.conversation'
    _description = 'AI Assistant Conversation History'
    _order = 'write_date desc'

    user_id = fields.Many2one(
        'res.users', string='User', required=True,
        default=lambda self: self.env.uid, index=True, ondelete='cascade')
    title = fields.Char(
        string='Title', default='New Conversation',
        help='Auto-generated from the first user message')
    messages = fields.Text(
        string='Messages (JSON)',
        help='JSON array of {role, content} objects')
    message_count = fields.Integer(
        string='Messages', compute='_compute_message_count', store=True)
    is_active = fields.Boolean(
        string='Active', default=True, index=True,
        help='Soft-delete flag; inactive conversations are hidden from the user')

    @api.depends('messages')
    def _compute_message_count(self):
        import json
        for rec in self:
            try:
                msgs = json.loads(rec.messages or '[]')
                rec.message_count = len(msgs)
            except (json.JSONDecodeError, TypeError):
                rec.message_count = 0

    def _auto_title(self, first_user_msg):
        """Set a short title from the first user message (max 60 chars)."""
        if not first_user_msg:
            return
        title = first_user_msg.strip()[:60]
        if len(first_user_msg.strip()) > 60:
            title += '…'
        self.write({'title': title})
