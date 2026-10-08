# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class DotbdVoipProvider(models.Model):
    _name = 'dotbd.voip.provider'
    _description = 'VoIP Provider (PBX)'
    _order = 'sequence, id'

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', string='Company')
    mode = fields.Selection(
        [('demo', 'Demo'), ('prod', 'Production')],
        default='demo', required=True,
        help='Demo simulates calls in the softphone without a PBX, to try the '
             'interface. Production registers to the PBX below.',
    )
    ws_server = fields.Char(
        string='WebSocket URL',
        help='SIP over WebSocket address of the PBX, e.g. '
             'wss://pbx.example.com:8089/ws (Asterisk) or '
             'wss://ucm.example.com:8089/ws (Grandstream UCM). Browsers only '
             'allow wss:// when Odoo itself is served over https.',
    )
    pbx_domain = fields.Char(
        string='SIP Domain',
        help='Domain or IP used in SIP addresses (sip:1001@domain). Usually the '
             'PBX host name.',
    )
    stun_servers = fields.Char(
        string='STUN/TURN Servers',
        help='Comma-separated ICE servers, e.g. stun:stun.l.google.com:19302. '
             'Leave empty on a LAN where the browser and PBX see each other.',
    )
    recording_policy = fields.Selection(
        [('disabled', 'Disabled'), ('user', 'Each user decides'), ('always', 'Always')],
        default='disabled', required=True,
        help='Softphone recordings are saved as call attachments. On a managed Asterisk PBX, '
             'Always also records bridged calls on the PBX and uploads them to Odoo. '
             'Check the call recording law in your country before enabling.',
    )
    queue_login_code = fields.Char(
        string='Queue Log-in Code',
        help='Number the phone dials to join the support queue, e.g. *45 (see '
             'pbx/asterisk/extensions.conf). Leave empty if agents are always in the queue.')
    queue_logout_code = fields.Char(string='Queue Log-out Code', help='E.g. *46.')
    user_ids = fields.One2many('res.users', 'dotbd_voip_provider_id', string='Users')
    user_count = fields.Integer(compute='_compute_user_count')

    @api.depends('user_ids')
    def _compute_user_count(self):
        for provider in self:
            provider.user_count = len(provider.user_ids)

    @api.constrains('mode', 'ws_server', 'pbx_domain')
    def _check_prod_settings(self):
        for provider in self.filtered(lambda p: p.mode == 'prod'):
            if not provider.ws_server or not provider.pbx_domain:
                raise ValidationError(_(
                    'Provider "%(name)s": production mode needs both a WebSocket URL '
                    'and a SIP domain.', name=provider.name))
            if not provider.ws_server.startswith(('ws://', 'wss://')):
                raise ValidationError(_(
                    'Provider "%(name)s": the WebSocket URL must start with wss:// '
                    '(or ws:// for local testing).', name=provider.name))

    def _get_ice_servers(self):
        self.ensure_one()
        return [{'urls': url.strip()} for url in (self.stun_servers or '').split(',') if url.strip()]
