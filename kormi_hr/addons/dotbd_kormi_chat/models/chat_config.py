# -*- coding: utf-8 -*-
"""Chat & call settings, on the existing kormiDotHRM configuration."""
import re

from odoo import api, fields, models

# Handed out when a database has no call server at all. STUN only finds a
# phone's public address; it relays nothing, so calls between two different
# networks may still need the company's own TURN server.
# Odoo writes '<type>:<uri>' itself, so the URI carries no 'stun:' prefix.
DEFAULT_STUN = 'stun.l.google.com:19302'


class KormiConfig(models.Model):
    _inherit = 'kormi.config'

    # ── Who may chat and call ───────────────────────────────────────────────
    chat_enabled = fields.Boolean(
        'Enable Chat', default=True,
        help='Master switch for chat and calls in the app.')
    chat_portal_allowed = fields.Boolean(
        'Portal Users May Chat', default=True,
        help='Portal users with app access can message colleagues. Off: '
             'chat is for internal users only.')
    chat_portal_calls = fields.Boolean(
        'Portal Users May Call', default=True,
        help='Portal users may make and take voice and video calls.')
    call_audio_enabled = fields.Boolean('Voice Calls', default=True)
    call_video_enabled = fields.Boolean('Video Calls', default=True)
    chat_group_creators = fields.Selection([
        ('everyone', 'Everyone who may chat'),
        ('internal', 'Internal users only'),
        ('managers', 'Managers and HR only'),
    ], string='Who May Create Groups', default='internal', required=True)

    # ── Attachments ─────────────────────────────────────────────────────────
    chat_max_file_mb = fields.Integer(
        'Largest File (MB)', default=25,
        help='Largest single attachment, in megabytes. 0 means no limit.')
    chat_allow_images = fields.Boolean('Photos From Gallery', default=True)
    chat_allow_camera = fields.Boolean('Photos From Camera', default=True)
    chat_allow_documents = fields.Boolean('Documents', default=True)
    chat_allow_voice = fields.Boolean('Voice Notes', default=True)
    chat_allow_gif = fields.Boolean('GIFs and Stickers', default=True)
    chat_allow_download = fields.Boolean(
        'Allow Downloads', default=True,
        help='Off: attachments open inside the app but cannot be saved to '
             'the phone.')

    # ── Meeting recording ───────────────────────────────────────────────────
    chat_recording_enabled = fields.Boolean(
        'Meeting Recording', default=True,
        help='People in the "Record meetings" group can record calls from '
             'Odoo web. A recording is private to whoever made it until they '
             'share it; everyone in the call sees that it is being recorded.')

    # ── Call servers (Odoo's own mail.ice.server, edited here) ──────────────
    chat_ice_server_ids = fields.One2many(
        'mail.ice.server', 'kormi_config_id', string='Call Servers (STUN/TURN)')
    chat_turn_configured = fields.Boolean(
        'TURN Server Set', compute='_compute_chat_turn_configured')

    @api.depends('chat_ice_server_ids.server_type')
    def _compute_chat_turn_configured(self):
        turn = bool(self.env['mail.ice.server'].sudo().search_count(
            [('server_type', '=', 'turn')]))
        for config in self:
            config.chat_turn_configured = turn

    def action_chat_blocks(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Chat Blocks',
            'res_model': 'kormi.chat.block',
            'view_mode': 'list,form',
        }

    def action_call_logs(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Call Log',
            'res_model': 'kormi.call.log',
            'view_mode': 'list,form',
        }

    @api.model
    def _chat_ensure_ice(self):
        """Give a database with no call server a public STUN server, and link
        every server to the configuration so the settings page lists them."""
        Ice = self.env['mail.ice.server'].sudo()
        config = self.sudo().get_singleton()
        if not Ice.search_count([]):
            Ice.create({'server_type': 'stun', 'uri': DEFAULT_STUN})
        Ice.search([('kormi_config_id', '=', False)]).write(
            {'kormi_config_id': config.id})


class MailIceServer(models.Model):
    _inherit = 'mail.ice.server'

    kormi_config_id = fields.Many2one(
        'kormi.config', ondelete='set null',
        default=lambda self: self.env['kormi.config'].sudo().get_singleton())

    # Odoo puts '<type>:' in front of the URI itself. An address typed the
    # way TURN providers print it ("turn:host:3478") became "turn:turn:…",
    # which WebRTC rejects: every call then hung on "Connecting…".
    _SCHEME = re.compile(r'^\s*(?:(?:stuns?|turns?):)+', re.I)

    @classmethod
    def _kormi_clean_uri(cls, vals):
        if vals.get('uri'):
            vals['uri'] = cls._SCHEME.sub('', vals['uri']).strip()
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([self._kormi_clean_uri(dict(v)) for v in vals_list])

    def write(self, vals):
        return super().write(self._kormi_clean_uri(dict(vals)))
