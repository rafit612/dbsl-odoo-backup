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
