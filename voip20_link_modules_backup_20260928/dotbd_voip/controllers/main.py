# -*- coding: utf-8 -*-
import logging

from werkzeug.exceptions import BadRequest, Forbidden, NotFound

from odoo import http
from odoo.http import request

from ..models.dotbd_voip_desk_phone import GS_EVENTS

_logger = logging.getLogger(__name__)

MAX_RECORDING_BYTES = 64 * 1024 * 1024


class DotbdVoipController(http.Controller):

    @http.route(['/dotbd_voip/gs/<string:token>/<string:event>'], type='http', auth='public',
                methods=['GET', 'POST'], csrf=False, save_session=False)
    def grandstream_action_url(self, token, event, **params):
        """Action URL target for Grandstream desk phones. The phone is not an
        Odoo user: the secret token in the path identifies it."""
        if event not in GS_EVENTS and event != 'setup_completed':
            raise NotFound()
        if not token or len(token) < 16:
            raise NotFound()
        phone = request.env['dotbd.voip.desk.phone'].sudo().search([('token', '=', token)], limit=1)
        if not phone:
            _logger.info('Desk phone event %s with an unknown token from %s', event,
                         request.httprequest.remote_addr)
            raise NotFound()
        refused = phone._check_event_source(params.get('mac'), request.httprequest.remote_addr)
        if refused:
            _logger.warning('Desk phone %s: refused %s event from %s (%s check failed)', phone.name,
                            event, request.httprequest.remote_addr, refused)
            raise Forbidden()
        # Phones send the literal "$remote" when a variable does not apply
        # to the event; drop those so they are not taken for numbers.
        clean = {key: value for key, value in params.items()
                 if isinstance(value, str) and not value.startswith('$')}
        phone._handle_event(event, clean)
        return request.make_response('OK', headers=[('Content-Type', 'text/plain')])

    @http.route('/dotbd_voip/asterisk/<string:token>/<string:name>', type='http', auth='public',
                methods=['GET'], csrf=False, save_session=False)
    def asterisk_config(self, token, name, **params):
        """Configuration a managed Asterisk bridge reads at start and reload
        (#exec in its pjsip.conf / extensions.conf). The secret token in the
        path identifies the provider; the caller's IP must be allowed."""
        if name not in ('pjsip', 'extensions') or not token or len(token) < 16:
            raise NotFound()
        provider = request.env['dotbd.voip.provider'].sudo().search(
            [('config_token', '=', token), ('pbx_managed', '=', True)], limit=1)
        if not provider:
            _logger.info('Asterisk configuration asked with an unknown token from %s',
                         request.httprequest.remote_addr)
            raise NotFound()
        if not provider._check_config_source(request.httprequest.remote_addr):
            _logger.warning('Provider %s: refused Asterisk configuration to %s', provider.name,
                            request.httprequest.remote_addr)
            raise Forbidden()
        body = provider._asterisk_pjsip_conf() if name == 'pjsip' else provider._asterisk_extensions_conf()
        return request.make_response(body, headers=[('Content-Type', 'text/plain; charset=utf-8'),
                                                    ('Cache-Control', 'no-store')])

    @http.route('/dotbd_voip/recording/<int:call_id>', type='http', auth='user', methods=['POST'])
    def upload_recording(self, call_id, recording=None, **kwargs):
        call = request.env['dotbd.voip.call'].browse(call_id).exists()
        if not call:
            raise NotFound()
        call._check_own()
        if recording is None:
            raise BadRequest()
        data = recording.read(MAX_RECORDING_BYTES + 1)
        if len(data) > MAX_RECORDING_BYTES:
            raise BadRequest('Recording too large')
        mimetype = (recording.mimetype or 'audio/webm').split(';')[0]
        extension = 'ogg' if 'ogg' in mimetype else 'webm'
        attachment = request.env['ir.attachment'].create({
            'name': f'call-{call.id}-{call.phone_number}.{extension}',
            'raw': data,
            'mimetype': mimetype,
            'res_model': call._name,
            'res_id': call.id,
        })
        call.sudo().recording_attachment_id = attachment
        call.message_post(body=request.env._('Call recording'), attachment_ids=attachment.ids)
        return request.make_json_response({'attachment_id': attachment.id})
