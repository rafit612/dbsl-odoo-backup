# -*- coding: utf-8 -*-
"""Blocking a person from chat, from calls, or both."""
from odoo import api, fields, models

from odoo.addons.dotbd_kormi_hr.models._access_setup import ensure_access_rules

CHAT_ACCESS_RULES = [
    # Blocks are set by kormiDotHRM staff; users only ever learn their own
    # through the API (sudo, filtered to themselves).
    ('kormi.chat.block', 'kormi.chat.block officer',
     'dotbd_kormi_hr.group_kormi_officer', 'r', None),
    ('kormi.chat.block', 'kormi.chat.block admin',
     'dotbd_kormi_hr.group_kormi_admin', 'crud', None),
    # Receipts and the call log are written by the server alone (sudo).
    ('kormi.chat.receipt', 'kormi.chat.receipt admin',
     'dotbd_kormi_hr.group_kormi_admin', 'r', None),
    ('kormi.call.log', 'kormi.call.log officer',
     'dotbd_kormi_hr.group_kormi_officer', 'r', None),
    ('kormi.call.log', 'kormi.call.log admin',
     'dotbd_kormi_hr.group_kormi_admin', 'rd', None),
]


class KormiChatBlock(models.Model):
    _name = 'kormi.chat.block'
    _description = 'kormiDotHRM Chat Block'
    _order = 'create_date desc'
    _rec_name = 'partner_id'

    partner_id = fields.Many2one(
        'res.partner', string='Person', required=True, index=True,
        ondelete='cascade',
        help='The contact of the internal or portal user being blocked.')
    user_id = fields.Many2one(
        'res.users', string='User', compute='_compute_user_id', store=True)
    scope = fields.Selection([
        ('chat', 'Chat (messages and files)'),
        ('calls', 'Voice and video calls'),
        ('all', 'Chat and calls'),
    ], required=True, default='all')
    reason = fields.Char(
        required=True,
        help='Shown to the person in the app: "You are blocked from chat: …"')
    until = fields.Datetime(
        'Blocked Until', help='Leave empty to block until lifted by hand.')
    active = fields.Boolean(default=True)

    @api.depends('partner_id.user_ids')
    def _compute_user_id(self):
        for block in self:
            block.user_id = block.partner_id.user_ids[:1]

    def _register_hook(self):
        super()._register_hook()
        ensure_access_rules(self.env, CHAT_ACCESS_RULES)

    @api.model
    def _current(self, partner, scope):
        """The block that stops [partner] doing [scope] ('chat' or 'calls'),
        or an empty recordset."""
        if not partner:
            return self.browse()
        now = fields.Datetime.now()
        return self.sudo().search([
            ('partner_id', '=', partner.id),
            ('scope', 'in', (scope, 'all')),
            '|', ('until', '=', False), ('until', '>', now),
        ], limit=1)

    @api.model
    def _blocked_partner_ids(self, scope):
        now = fields.Datetime.now()
        return set(self.sudo().search([
            ('scope', 'in', (scope, 'all')),
            '|', ('until', '=', False), ('until', '>', now),
        ]).partner_id.ids)
