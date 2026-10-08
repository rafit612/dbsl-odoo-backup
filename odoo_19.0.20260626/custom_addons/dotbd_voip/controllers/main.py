# -*- coding: utf-8 -*-
import base64
import json
import ipaddress
import logging
import re
from datetime import datetime, timedelta, timezone

from markupsafe import Markup, escape
from psycopg2 import IntegrityError
from werkzeug.exceptions import BadRequest, Forbidden, NotFound

from odoo import fields, http
from odoo.exceptions import UserError
from odoo.http import request

from ..models.dotbd_voip_desk_phone import GS_EVENTS

_logger = logging.getLogger(__name__)

MAX_RECORDING_BYTES = 64 * 1024 * 1024
MAX_LIVE_TRANSCRIPTION_BYTES = 4 * 1024 * 1024
MAX_INBOUND_SMS_BYTES = 64 * 1024


def _provider_request_ip():
    """Return the client IP, accounting for Odoo's trusted loopback proxy."""
    http_request = request.httprequest
    remote_addr = http_request.remote_addr or ''
    try:
        remote_ip = ipaddress.ip_address(remote_addr)
    except ValueError:
        return remote_addr
    if remote_ip.is_loopback:
        # The Odoo vhost overwrites this header from Nginx's Cloudflare-aware
        # real-IP value. Odoo itself sees the proxy socket as REMOTE_ADDR.
        proxy_ip = (http_request.headers.get('X-Real-IP') or '').strip()
        try:
            return str(ipaddress.ip_address(proxy_ip))
        except ValueError:
            pass
    return str(remote_ip)


class DotbdVoipController(http.Controller):

    @http.route('/dotbd_voip/sms/inbound/<string:token>', type='http', auth='public',
                methods=['POST'], csrf=False, save_session=False)
    def inbound_sms(self, token, **params):
        """Forward a gateway SMS to the configured support user in Discuss.

        This endpoint only acknowledges receipt to the gateway. It never sends
        an SMS or other response to the customer.
        """
        if not token or len(token) < 32:
            raise NotFound()
        if request.httprequest.content_length and request.httprequest.content_length > MAX_INBOUND_SMS_BYTES:
            raise BadRequest('Message payload too large')
        company = request.env['res.company'].sudo().search([
            ('dotbd_voip_sms_webhook_token', '=', token),
        ], limit=1)
        if not company:
            raise NotFound()
        data = request.httprequest.get_json(silent=True)
        data = data if isinstance(data, dict) else request.httprequest.form
        sender = str(data.get('sender') or data.get('from') or data.get('phone') or '').strip()[:128]
        # SIP MESSAGE sender: "Name" <sip:01XXXXXXXXX@carrier>
        sip_user = re.search(r'sips?:([^@;>]+)', sender)
        if sip_user:
            sender = sip_user.group(1)
        message = str(data.get('message') or data.get('body') or data.get('text') or '').strip()
        sender_name = str(data.get('name') or data.get('sender_name') or '').strip()[:256]
        gateway_message_id = str(data.get('message_id') or data.get('sms_id') or '').strip()[:256] or False
        if not sender or not message:
            if sender or message:
                request.env['dotbd.voip.sms.log'].sudo().create({
                    'company_id': company.id,
                    'sender': sender or '(missing sender)',
                    'sender_name': sender_name,
                    'body': message or '(missing message text)',
                    'status': 'failed',
                    'error_message': 'Webhook payload requires sender and message.',
                })
            raise BadRequest('Required fields: sender and message')
        message = message[:10000]

        SmsLog = request.env['dotbd.voip.sms.log'].sudo()
        sms_log = SmsLog.search([
            ('company_id', '=', company.id), ('gateway_message_id', '=', gateway_message_id),
        ], limit=1) if gateway_message_id else SmsLog
        if sms_log and sms_log.status in ('forwarded', 'disabled'):
            return request.make_response('Duplicate acknowledged', headers=[
                ('Content-Type', 'text/plain; charset=utf-8'), ('Cache-Control', 'no-store')])
        if sms_log:
            # Retry only the internal handoff. Keep the first copy of the sender,
            # body, contact and CRM link as the canonical gateway event.
            sender, sender_name, message = sms_log.sender, sms_log.sender_name, sms_log.body
            partner = sms_log.partner_id
        else:
            partner = request.env['dotbd.voip.call'].sudo()._find_partner(sender)
            if not sender_name:
                sender_name = partner.name if partner else ''
            values = {
                'company_id': company.id,
                'sender': sender,
                'sender_name': sender_name,
                'body': message,
                'partner_id': partner.id if partner else False,
                'gateway_message_id': gateway_message_id,
                'status': 'received' if company.dotbd_voip_enable_inbound_sms_forwarding else 'disabled',
                'error_message': (False if company.dotbd_voip_enable_inbound_sms_forwarding
                                  else 'Inbound SMS forwarding is disabled in Phone settings.'),
            }
            try:
                with request.env.cr.savepoint():
                    sms_log = SmsLog.create(values)
            except IntegrityError:
                if not gateway_message_id:
                    raise
                sms_log = SmsLog.search([
                    ('company_id', '=', company.id), ('gateway_message_id', '=', gateway_message_id),
                ], limit=1)
                if not sms_log:
                    raise
                if sms_log.status in ('forwarded', 'disabled'):
                    return request.make_response('Duplicate acknowledged', headers=[
                        ('Content-Type', 'text/plain; charset=utf-8'), ('Cache-Control', 'no-store')])
                sender, sender_name, message = sms_log.sender, sms_log.sender_name, sms_log.body
                partner = sms_log.partner_id
        if not partner:
            partner = request.env['dotbd.voip.call'].sudo()._find_partner(sender)
            if partner:
                sms_log.write({'partner_id': partner.id})
        if not sender_name and partner:
            sender_name = partner.name
            sms_log.write({'sender_name': sender_name})
        opportunity_url = False
        if 'crm.lead' in request.env and sms_log.crm_lead_ref and sms_log.crm_lead_ref._name == 'crm.lead':
            lead = sms_log.crm_lead_ref
            opportunity_url = f'/web#id={lead.id}&model=crm.lead&view_type=form'
        if (not partner and company.dotbd_voip_sms_create_opportunity
                and 'crm.lead' in request.env):
            # A first-time sender becomes a customer and an opportunity only
            # when the administrator explicitly enables this integration.
            partner_values = {
                'name': sender_name or sender,
                'phone': sender,
                'company_id': company.id,
            }
            if 'mobile' in request.env['res.partner']._fields:
                partner_values['mobile'] = sender
            partner = request.env['res.partner'].sudo().create(partner_values)
            lead_values = {
                'name': request.env._('SMS inquiry from %s', partner.name),
                'type': 'opportunity',
                'partner_id': partner.id,
                'phone': sender,
                'description': request.env._('Incoming customer SMS:\n\n%s', message),
                'company_id': company.id,
            }
            if 'user_id' in request.env['crm.lead']._fields:
                owner = company.dotbd_voip_call_request_user_id
                if not owner and company.dotbd_voip_call_request_department_id:
                    owner = company.dotbd_voip_call_request_department_id._pick_available_agent()
                if not owner:
                    owner = request.env.ref('dotbd_voip.group_voip_manager').sudo().user_ids.filtered(
                        lambda user: user.active and not user.share)[:1]
                if owner:
                    lead_values['user_id'] = owner.id
            lead = request.env['crm.lead'].sudo().create(lead_values)
            sms_log.write({'partner_id': partner.id, 'crm_lead_ref': f'crm.lead,{lead.id}'})
            opportunity_url = f'/web#id={lead.id}&model=crm.lead&view_type=form'

        if not company.dotbd_voip_enable_inbound_sms_forwarding:
            sms_log.write({
                'status': 'disabled',
                'error_message': 'Inbound SMS forwarding is disabled in Phone settings.',
            })
            return request.make_response('Logged; forwarding is disabled', headers=[
                ('Content-Type', 'text/plain; charset=utf-8'), ('Cache-Control', 'no-store')])

        recipient = company.dotbd_voip_call_request_user_id.sudo()
        if not recipient and company.dotbd_voip_call_request_department_id:
            recipient = company.dotbd_voip_call_request_department_id._pick_available_agent().sudo()
        if not recipient:
            recipient = request.env.ref('dotbd_voip.group_voip_manager').sudo().user_ids.filtered(
                lambda user: user.active and not user.share)[:1]
        if not recipient:
            sms_log.write({'status': 'failed', 'error_message': 'No internal SMS recipient is configured.'})
            return request.make_response('No internal SMS recipient is configured', status=503,
                                         headers=[('Content-Type', 'text/plain; charset=utf-8')])

        sender_label = (f'{sender_name} ({sender})' if sender_name else sender)

        try:
            bot = request.env.ref('base.user_root', raise_if_not_found=False)
            if not bot:
                bot = request.env.ref('base.user_admin')
            discuss = request.env['discuss.channel'].with_user(bot).sudo()
            channel = discuss._get_or_create_chat(partners_to=[recipient.partner_id.id])
            body = Markup('<p><strong>Incoming SMS from %s</strong></p><p>%s</p>') % (
                escape(sender_label), escape(message).replace('\n', Markup('<br/>')))
            if opportunity_url:
                body += Markup('<p><a href="%s">Open the new CRM opportunity</a></p>') % escape(opportunity_url)
            channel.message_post(body=body, message_type='comment', subtype_xmlid='mail.mt_comment')
        except Exception as error:
            _logger.exception('Could not forward inbound SMS log %s to Discuss', sms_log.id)
            sms_log.write({'status': 'failed', 'error_message': str(error)[:500]})
            return request.make_response('Could not forward message to Discuss', status=500,
                                         headers=[('Content-Type', 'text/plain; charset=utf-8')])
        sms_log.write({'status': 'forwarded', 'assigned_user_id': recipient.id, 'channel_id': channel.id})
        return request.make_response('OK', headers=[('Content-Type', 'text/plain; charset=utf-8'),
                                                    ('Cache-Control', 'no-store')])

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
        if name not in ('pjsip', 'extensions', 'contacts') or not token or len(token) < 16:
            raise NotFound()
        provider = request.env['dotbd.voip.provider'].sudo().search(
            [('config_token', '=', token), ('pbx_managed', '=', True)], limit=1)
        if not provider:
            _logger.info('Asterisk configuration asked with an unknown token from %s',
                         request.httprequest.remote_addr)
            raise NotFound()
        if not provider._check_config_source(_provider_request_ip()):
            _logger.warning('Provider %s: refused Asterisk configuration to %s', provider.name,
                            request.httprequest.remote_addr)
            raise Forbidden()
        if name == 'pjsip':
            body, content_type = provider._asterisk_pjsip_conf(), 'text/plain; charset=utf-8'
        elif name == 'extensions':
            body, content_type = provider._asterisk_extensions_conf(), 'text/plain; charset=utf-8'
        else:
            body = json.dumps(provider._asterisk_contact_directory())
            content_type = 'application/json; charset=utf-8'
        return request.make_response(body, headers=[('Content-Type', content_type),
                                                    ('Cache-Control', 'no-store')])

    @http.route('/dotbd_voip/asterisk/<string:token>/route', type='http', auth='public',
                methods=['GET'], csrf=False, save_session=False)
    def asterisk_inbound_route(self, token, **params):
        """Return online support extensions for a managed Asterisk call."""
        provider = request.env['dotbd.voip.provider'].sudo().search(
            [('config_token', '=', token), ('pbx_managed', '=', True)], limit=1)
        if not provider:
            raise NotFound()
        if not provider._check_config_source(_provider_request_ip()):
            _logger.warning('Provider %s: refused call-routing lookup to %s', provider.name,
                            request.httprequest.remote_addr)
            raise Forbidden()
        company = provider.company_id or request.env.company
        option_id = params.get('option')
        try:
            offset = min(max(int(params.get('offset') or 0), 0), 100000)
        except (TypeError, ValueError):
            offset = 0
        department = None
        ai_session = str(params.get('ai') or '')
        if ai_session and re.fullmatch(r'[0-9a-f-]{36}', ai_session):
            department = request.env['dotbd.voip.call'].sudo().search([
                ('ai_agent_uuid', '=', ai_session), ('ai_agent_provider_id', '=', provider.id),
            ], limit=1).ai_agent_department_id or None
        extensions = (provider._pick_inbound_agents(option_id, offset, department=department)
                      if company.dotbd_voip_enable_support_routing else [])
        dial_targets = '&'.join(f'PJSIP/{extension}' for extension in extensions)
        return request.make_response(dial_targets, headers=[('Content-Type', 'text/plain; charset=utf-8'),
                                                               ('Cache-Control', 'no-store')])

    @http.route('/dotbd_voip/asterisk/<string:token>/callback', type='http', auth='public',
                methods=['GET'], csrf=False, save_session=False)
    def asterisk_create_callback(self, token, **params):
        provider = request.env['dotbd.voip.provider'].sudo().search([
            ('config_token', '=', token), ('pbx_managed', '=', True)], limit=1)
        if not provider:
            raise NotFound()
        if not provider._check_config_source(_provider_request_ip()):
            raise Forbidden()
        phone = re.sub(r'[^0-9+*#]', '', str(params.get('phone') or ''))[:32]
        if not phone or not any(character.isdigit() for character in phone):
            raise BadRequest('A caller phone number is required for a callback request.')
        if not provider.inbound_callback_on_timeout:
            return request.make_response('DISABLED', headers=[('Content-Type', 'text/plain; charset=utf-8'),
                                                              ('Cache-Control', 'no-store')])
        callback = provider._create_callback_request(phone, params.get('option'))
        return request.make_response(str(callback.id), headers=[('Content-Type', 'text/plain; charset=utf-8'),
                                                               ('Cache-Control', 'no-store')])

    def _asterisk_provider(self, token):
        provider = request.env['dotbd.voip.provider'].sudo().search([
            ('config_token', '=', token), ('pbx_managed', '=', True)], limit=1)
        if not provider or not token:
            raise NotFound()
        if not provider._check_config_source(_provider_request_ip()):
            _logger.warning('Provider %s: refused AI agent request from %s', provider.name,
                            request.httprequest.remote_addr)
            raise Forbidden()
        return provider

    def _ai_agent_call(self, provider, session_id):
        call = request.env['dotbd.voip.call'].sudo().search([
            ('ai_agent_uuid', '=', session_id), ('ai_agent_provider_id', '=', provider.id)], limit=1)
        if not call:
            raise NotFound()
        return call

    def _json_response(self, payload):
        return request.make_response(json.dumps(payload, ensure_ascii=False, default=str), headers=[
            ('Content-Type', 'application/json; charset=utf-8'), ('Cache-Control', 'no-store')])

    @http.route('/dotbd_voip/asterisk/<string:token>/ai-agent/start', type='http', auth='public',
                methods=['GET'], csrf=False, save_session=False)
    def asterisk_ai_agent_start(self, token, **params):
        """Called by the dialplan: an AI session UUID, or empty for the recorded prompts."""
        provider = self._asterisk_provider(token)
        session_id = provider._ai_agent_start(
            params.get('phone'), params.get('reason'), params.get('option'), params.get('lang'),
            params.get('greeted') == '1', params.get('cached_name'),
            outbound_job_id=params.get('outbound_job'))
        return request.make_response(session_id, headers=[('Content-Type', 'text/plain; charset=utf-8'),
                                                          ('Cache-Control', 'no-store')])

    @http.route('/dotbd_voip/asterisk/<string:token>/ai-agent/<string:session_id>/<string:step>',
                type='http', auth='public', methods=['GET', 'POST'], csrf=False, save_session=False)
    def asterisk_ai_agent_step(self, token, session_id, step, **params):
        """Called by odoo-ai-agent.py: session, tool, turns and end of an AI phone call;
        and by the dialplan (GET next) after the AI: "agents" to connect a person."""
        provider = self._asterisk_provider(token)
        call = self._ai_agent_call(provider, session_id)
        if request.httprequest.method == 'GET':
            if step != 'next':
                raise NotFound()
            return request.make_response(call._ai_agent_next(), headers=[
                ('Content-Type', 'text/plain; charset=utf-8'), ('Cache-Control', 'no-store')])
        try:
            data = json.loads(request.httprequest.get_data(as_text=True) or '{}')
        except ValueError as error:
            raise BadRequest('The body must be JSON.') from error
        if step == 'session':
            return self._json_response(call._ai_agent_take_session())
        if step == 'session_retry':
            return self._json_response(call._ai_agent_retry_session())
        if step == 'tool':
            name = str(data.get('name') or '')
            try:
                result = call._ai_agent_tool(name, data.get('args') or {})
            except UserError as error:
                result = {'error': str(error)}
            # One line per AI action, so a wrong answer on a real call can be traced.
            _logger.info('AI call %s tool %s %s -> %s', call.id, name,
                         json.dumps(data.get('args') or {}, ensure_ascii=False)[:300],
                         (result.get('status') or result.get('error') or 'ok') if isinstance(result, dict) else 'ok')
            return self._json_response(result)
        if step == 'turns':
            return self._json_response({'saved': call._ai_agent_add_turns(data.get('turns'))})
        if step == 'end':
            usage = data.get('usage') if isinstance(data.get('usage'), dict) else {}
            # Only the first "end" of an ongoing call counts; cap absurd values.
            if call.state == 'ongoing' and (usage.get('total') or usage.get('prompt') or usage.get('response')):
                usage = {key: (min(50_000_000, max(0, int(value))) if key != 'model' and str(value).isdigit()
                               else value) for key, value in usage.items()}
                request.env['dotbd.voip.ai.usage'].sudo()._record_units(
                    provider.company_id, 'gemini', str(usage.get('model') or 'gemini-live')[:256], 'live',
                    prompt=usage.get('prompt'), response=usage.get('response'),
                    total=usage.get('total'), call=call)
            call._ai_agent_end(
                str(data.get('status') or ('completed' if not data else 'incomplete')),
                str(data.get('reason') or '')[:500])
            return self._json_response({'ended': True})
        raise NotFound()

    @http.route('/dotbd_voip/asterisk/<string:token>/outbound-verification/<int:job_id>',
                type='http', auth='public', methods=['GET'], csrf=False, save_session=False)
    def asterisk_record_order_verification(self, token, job_id, **params):
        provider = request.env['dotbd.voip.provider'].sudo().search([
            ('config_token', '=', token), ('pbx_managed', '=', True),
        ], limit=1)
        if not provider:
            raise NotFound()
        if not provider._check_config_source(_provider_request_ip()):
            raise Forbidden()
        job = request.env['dotbd.voip.outbound.call'].sudo().search([
            ('id', '=', job_id), ('company_id', '=', provider.company_id.id),
            ('event_type', '=', 'order_verification'),
        ], limit=1)
        if not job:
            raise NotFound()
        if job.verification_status != 'pending':
            return request.make_response(job.verification_status, headers=[
                ('Content-Type', 'text/plain; charset=utf-8'), ('Cache-Control', 'no-store')])
        digit = str(params.get('digit') or '').strip()
        digit = digit if digit in ('1', '2') else ''
        status = {'1': 'confirmed', '2': 'review'}.get(digit, 'no_response')
        job.write({'verification_status': status, 'verification_digit': digit if digit in ('1', '2') else False})
        source = job._source_record()
        if source and hasattr(source, 'message_post'):
            source.message_post(body=request.env._(
                'Website order verification by phone: %(status)s.',
                status=dict(job._fields['verification_status'].selection).get(status, status)))
        if status in ('review', 'no_response'):
            admins = request.env.ref('dotbd_voip.group_voip_manager').sudo().user_ids.filtered(
                lambda user: user.active and job.company_id in user.company_ids)
            for admin in admins:
                admin.partner_id.sudo().activity_schedule(
                    'mail.mail_activity_data_todo', user_id=admin.id,
                    summary=request.env._('Review website order verification'),
                    note=request.env._(
                        'Outbound verification call %(job)s for %(phone)s resulted in %(status)s. '
                        'Review the order before fulfilment.',
                        job=job.display_name, phone=job.phone_number, status=status))
        return request.make_response(status, headers=[
            ('Content-Type', 'text/plain; charset=utf-8'), ('Cache-Control', 'no-store')])

    @http.route('/dotbd_voip/asterisk/<string:token>/outbound-complete/<int:job_id>',
                type='http', auth='public', methods=['GET'], csrf=False, save_session=False)
    def asterisk_outbound_complete(self, token, job_id, **params):
        """Release one outbound queue slot when Asterisk leaves the call context."""
        provider = request.env['dotbd.voip.provider'].sudo().search([
            ('config_token', '=', token), ('pbx_managed', '=', True),
        ], limit=1)
        if not provider or not provider._check_config_source(_provider_request_ip()):
            raise NotFound()
        job = request.env['dotbd.voip.outbound.call'].sudo().search([
            ('id', '=', job_id), ('company_id', '=', provider.company_id.id),
            ('state', '=', 'sent'), ('call_started', '!=', False),
        ], limit=1)
        if not job:
            return request.make_response('already-finished', headers=[
                ('Content-Type', 'text/plain; charset=utf-8'), ('Cache-Control', 'no-store')])
        disposition = str(params.get('disposition') or '').upper()[:24]
        try:
            pbx_billsec = max(0, min(86400, int(params.get('billsec') or 0)))
        except (TypeError, ValueError):
            pbx_billsec = 0
        values = {'state': 'completed', 'call_finished_at': fields.Datetime.now(),
                  'external_call_status': 'ended', 'pbx_billsec': pbx_billsec,
                  'pbx_disposition': disposition}
        if job.event_type != 'marketing_campaign' and disposition and disposition != 'ANSWERED':
            # Nobody heard the message: never report it as completed.
            values.update(job._unanswered_values(disposition))
        if job.event_type == 'marketing_campaign' and job.campaign_recipient_id:
            billsec = pbx_billsec
            outcome = {
                'ANSWERED': 'answered', 'NO ANSWER': 'no_answer', 'BUSY': 'busy',
                'CHANUNAVAIL': 'rejected', 'CONGESTION': 'failed', 'CANCEL': 'rejected',
            }.get(disposition, 'failed')
            answered = outcome == 'answered'
            playback_completed = answered and str(params.get('playback_complete') or '') == '1'
            response_digit = str(params.get('campaign_digit') or '')
            if response_digit not in ('1', '2', '9') or not answered:
                response_digit = False
            values.update({
                'campaign_call_outcome': outcome,
                'campaign_connected_seconds': billsec if answered else 0,
                'campaign_playback_completed': playback_completed,
                'campaign_response_digit': response_digit,
                'state': 'completed' if answered else 'failed',
            })
            job.campaign_recipient_id.write({
                'state': ('played_full' if playback_completed else 'answered' if answered else outcome),
                'answered': answered,
                'connected_seconds': billsec if answered else 0,
                'playback_completed': playback_completed,
                'response_digit': response_digit,
                'result_note': False if answered else request.env._('PBX outcome: %s', disposition or 'unknown'),
            })
            if response_digit == '9':
                job.partner_id.sudo().write({'dotbd_voip_marketing_call_opt_out': True})
        job.write(values)
        live_call = request.env['dotbd.voip.call'].sudo().search([
            ('ai_agent_outbound_job_id', '=', job.id), ('company_id', '=', job.company_id.id),
        ], order='id desc', limit=1)
        if live_call and live_call.transcript and not job.external_transcript:
            job.external_transcript = live_call.transcript
        if live_call and live_call.ai_agent_outbound_decision:
            if (job.company_id.dotbd_voip_enable_recording
                    and provider.recording_policy == 'always'
                    and not job.recording_attachment_id):
                job.message_post(body=request.env._(
                    'Customer decision captured; waiting for the required Asterisk recording before applying it.'))
            else:
                job._apply_live_voice_decision(live_call.ai_agent_outbound_decision)
        elif job.quotation_decision == 'pending' or job.appointment_decision == 'pending':
            job.message_post(body=request.env._(
                'No clear live voice decision was received. The quotation or appointment was left unchanged.'))
            if job.quotation_decision == 'pending':
                job.write({'quotation_decision': 'review'})
            if job.appointment_decision == 'pending':
                job.write({'appointment_decision': 'review'})
        return request.make_response('completed', headers=[
            ('Content-Type', 'text/plain; charset=utf-8'), ('Cache-Control', 'no-store')])

    @http.route('/dotbd_voip/asterisk/<string:token>/ivr-audio/<int:menu_id>', type='http',
                auth='public', methods=['GET'], csrf=False, save_session=False)
    def asterisk_ivr_audio(self, token, menu_id, **params):
        provider = request.env['dotbd.voip.provider'].sudo().search([
            ('config_token', '=', token), ('pbx_managed', '=', True)], limit=1)
        if not provider:
            raise NotFound()
        if not provider._check_config_source(_provider_request_ip()):
            raise Forbidden()
        company = provider.company_id or request.env.company
        menu = request.env['dotbd.voip.ivr.menu'].sudo().search([
            ('id', '=', menu_id), ('company_id', '=', company.id), ('active', '=', True),
        ], limit=1)
        if not menu or not menu.prompt_binary or not (menu.prompt_filename or '').lower().endswith('.wav'):
            raise NotFound()
        raw = base64.b64decode(menu.prompt_binary)
        if len(raw) > 32 * 1024 * 1024 or not raw.startswith(b'RIFF'):
            raise BadRequest('IVR audio must be a WAV file no larger than 32 MB.')
        return request.make_response(raw, headers=[('Content-Type', 'audio/wav'),
                                                   ('Cache-Control', 'no-store')])

    @http.route('/dotbd_voip/asterisk/<string:token>/audio/<int:audio_id>', type='http', auth='public',
                methods=['GET'], csrf=False, save_session=False)
    def asterisk_audio(self, token, audio_id, **params):
        """Serve an admin-approved prompt only to the configured managed PBX."""
        provider = request.env['dotbd.voip.provider'].sudo().search(
            [('config_token', '=', token), ('pbx_managed', '=', True)], limit=1)
        if not provider:
            raise NotFound()
        if not provider._check_config_source(_provider_request_ip()):
            raise Forbidden()
        company = provider.company_id or request.env.company
        audio = request.env['dotbd.voip.audio.prompt'].sudo().search([
            ('id', '=', audio_id), ('company_id', '=', company.id), ('active', '=', True),
        ], limit=1)
        if not audio or not audio.audio_binary or not (audio.audio_filename or '').lower().endswith('.wav'):
            raise NotFound()
        raw = base64.b64decode(audio.audio_binary)
        if len(raw) > 32 * 1024 * 1024 or not raw.startswith(b'RIFF'):
            raise BadRequest('Audio must be a WAV file no larger than 32 MB.')
        return request.make_response(raw, headers=[('Content-Type', 'audio/wav'),
                                                   ('Cache-Control', 'no-store')])

    @http.route('/dotbd_voip/asterisk/<string:token>/outbound-audio/<int:outbound_id>',
                type='http', auth='public', methods=['GET'], csrf=False, save_session=False)
    def asterisk_outbound_audio(self, token, outbound_id, **params):
        provider = request.env['dotbd.voip.provider'].sudo().search(
            [('config_token', '=', token), ('pbx_managed', '=', True)], limit=1)
        if not provider:
            raise NotFound()
        if not provider._check_config_source(_provider_request_ip()):
            raise Forbidden()
        job = request.env['dotbd.voip.outbound.call'].sudo().search([
            ('id', '=', outbound_id), ('company_id', '=', provider.company_id.id),
            ('state', 'in', ('ready', 'sent')),
        ], limit=1)
        if not job or not job.audio_binary or not (job.audio_filename or '').lower().endswith('.wav'):
            raise NotFound()
        raw = base64.b64decode(job.audio_binary)
        if len(raw) > 32 * 1024 * 1024 or not raw.startswith(b'RIFF'):
            raise BadRequest('Outbound speech must be a WAV file no larger than 32 MB.')
        return request.make_response(raw, headers=[('Content-Type', 'audio/wav'),
                                                   ('Cache-Control', 'no-store')])

    @http.route('/dotbd_voip/asterisk/<string:token>/campaign-audio/<int:campaign_id>',
                type='http', auth='public', methods=['GET'], csrf=False, save_session=False)
    def asterisk_campaign_audio(self, token, campaign_id, **params):
        provider = request.env['dotbd.voip.provider'].sudo().search(
            [('config_token', '=', token), ('pbx_managed', '=', True)], limit=1)
        if not provider:
            raise NotFound()
        if not provider._check_config_source(_provider_request_ip()):
            raise Forbidden()
        campaign = request.env['dotbd.voip.voice.campaign'].sudo().search([
            ('id', '=', campaign_id), ('company_id', '=', provider.company_id.id),
        ], limit=1)
        active_jobs = request.env['dotbd.voip.outbound.call'].sudo().search_count([
            ('campaign_id', '=', campaign_id), ('company_id', '=', provider.company_id.id),
            ('state', '=', 'sent'),
        ]) if campaign and campaign.state == 'cancelled' else 0
        may_fetch = campaign and (campaign.state in ('queued', 'running') or active_jobs)
        if not may_fetch or not campaign.audio_binary or not (campaign.audio_filename or '').lower().endswith('.wav'):
            raise NotFound()
        raw = base64.b64decode(campaign.audio_binary)
        if len(raw) > 32 * 1024 * 1024 or not raw.startswith(b'RIFF'):
            raise BadRequest('Campaign audio must be a WAV file no larger than 32 MB.')
        return request.make_response(raw, headers=[('Content-Type', 'audio/wav'),
                                                   ('Cache-Control', 'no-store')])

    @http.route('/dotbd_voip/live_transcription/<int:call_id>', type='http', auth='user',
                methods=['POST'])
    def upload_live_transcription_segment(self, call_id, audio_segment=None, **kwargs):
        call = request.env['dotbd.voip.call'].browse(call_id).exists()
        if not call:
            raise NotFound()
        call._check_own()
        if not call.company_id.dotbd_voip_enable_transcription:
            raise Forbidden()
        if audio_segment is None:
            raise BadRequest()
        data = audio_segment.read(MAX_LIVE_TRANSCRIPTION_BYTES + 1)
        if not data:
            return request.make_json_response({'text': '', 'paused': False})
        if len(data) > MAX_LIVE_TRANSCRIPTION_BYTES:
            raise BadRequest('Live transcription segment too large')
        mimetype = (audio_segment.mimetype or 'audio/webm').split(';')[0]
        if mimetype not in ('audio/webm', 'audio/ogg', 'audio/mp4', 'audio/mpeg', 'audio/wav'):
            raise BadRequest('Unsupported live audio format')
        transcript = call._dotbd_voip_transcribe_live_segment(data, mimetype)
        if transcript is False:
            return request.make_json_response({'text': '', 'paused': True})
        return request.make_json_response({'text': transcript, 'paused': False})

    @http.route('/dotbd_voip/recording/<int:call_id>', type='http', auth='user', methods=['POST'])
    def upload_recording(self, call_id, recording=None, **kwargs):
        call = request.env['dotbd.voip.call'].browse(call_id).exists()
        if not call:
            raise NotFound()
        call._check_own()
        provider = call.user_id.dotbd_voip_provider_id
        permitted = call.company_id.dotbd_voip_enable_recording and provider and (
            provider.recording_policy == 'always'
            or (provider.recording_policy == 'user' and call.user_id.dotbd_voip_record_calls))
        if not permitted:
            raise Forbidden()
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

    @http.route('/dotbd_voip/asterisk/<string:token>/recording', type='http', auth='public',
                methods=['POST'], csrf=False, save_session=False)
    def upload_asterisk_recording(self, token, recording=None, **params):
        """Store a MixMonitor WAV on the matching Odoo call (or create its log)."""
        provider = request.env['dotbd.voip.provider'].sudo().search([
            ('config_token', '=', token), ('pbx_managed', '=', True), ('active', '=', True),
        ], limit=1)
        if not provider or not provider._check_config_source(_provider_request_ip()):
            raise NotFound()
        company = provider.company_id or request.env.company
        if not (company.dotbd_voip_enable_recording and provider.recording_policy == 'always'):
            raise Forbidden()
        if recording is None:
            raise BadRequest('A MixMonitor recording file is required.')
        uniqueid = str(params.get('uniqueid') or '')
        if not re.fullmatch(r'[A-Za-z0-9_.-]{1,80}', uniqueid):
            raise BadRequest('Invalid Asterisk unique ID.')
        phone = re.sub(r'[^0-9+]', '', str(params.get('phone') or ''))[:32]
        extension = re.sub(r'[^0-9]', '', str(params.get('extension') or ''))[:20]
        direction = params.get('direction')
        if direction not in ('incoming', 'outgoing'):
            raise BadRequest('Invalid call direction.')
        try:
            started_epoch = int(params.get('started') or 0)
        except (TypeError, ValueError):
            raise BadRequest('Invalid call start time.')
        if started_epoch <= 0:
            raise BadRequest('Invalid call start time.')
        data = recording.read(MAX_RECORDING_BYTES + 1)
        if len(data) > MAX_RECORDING_BYTES:
            raise BadRequest('Recording too large.')
        if len(data) <= 44 or not data.startswith(b'RIFF'):
            raise BadRequest('Asterisk must upload a valid WAV recording.')

        job_id = str(params.get('job_id') or '')
        if job_id:
            if not job_id.isdigit():
                raise BadRequest('Invalid outbound call job ID.')
            job = request.env['dotbd.voip.outbound.call'].sudo().search([
                ('id', '=', int(job_id)), ('company_id', '=', company.id),
                ('state', 'in', ('sent', 'completed')),
            ], limit=1)
            if not job:
                raise NotFound()
            attachment = request.env['ir.attachment'].sudo().create({
                'name': f'asterisk-outbound-{uniqueid}.wav', 'type': 'binary', 'raw': data,
                'mimetype': 'audio/wav', 'res_model': job._name, 'res_id': job.id,
            })
            previous = job.recording_attachment_id
            job.recording_attachment_id = attachment
            if previous and previous != attachment:
                previous.unlink()
            job.message_post(body=request.env._('Automated customer call recording uploaded from Asterisk.'),
                             attachment_ids=attachment.ids)
            if job.state == 'completed':
                live_call = request.env['dotbd.voip.call'].sudo().search([
                    ('ai_agent_outbound_job_id', '=', job.id),
                    ('ai_agent_outbound_decision', 'in', ('confirmed', 'cancelled', 'review')),
                ], order='id desc', limit=1)
                if live_call:
                    job._apply_live_voice_decision(live_call.ai_agent_outbound_decision)
            return request.make_response(str(job.id), headers=[
                ('Content-Type', 'text/plain; charset=utf-8'), ('Cache-Control', 'no-store')])

        Call = request.env['dotbd.voip.call'].sudo()
        call = Call.search([('asterisk_uniqueid', '=', uniqueid)], limit=1)
        if call and call.recording_attachment_id:
            return request.make_response('Recording already saved', headers=[
                ('Content-Type', 'text/plain; charset=utf-8'), ('Cache-Control', 'no-store')])

        users = (provider.user_ids.filtered(
            lambda user: user.active and (user.dotbd_voip_username or '').strip() == extension)
                 if extension else provider.user_ids.browse())
        user = users[:1]
        phone = phone or request.env._('Unknown')
        started = datetime.fromtimestamp(started_epoch, tz=timezone.utc).replace(tzinfo=None)
        ended = datetime.now(timezone.utc).replace(tzinfo=None)
        if not call and phone != request.env._('Unknown'):
            nearby = Call.search([
                ('company_id', '=', company.id),
                ('direction', '=', direction), ('state', '=', 'terminated'),
                ('asterisk_uniqueid', '=', False), ('recording_attachment_id', '=', False),
                ('start_date', '>=', started - timedelta(minutes=3)),
                ('start_date', '<=', ended),
            ], order='start_date desc, id desc', limit=40)
            tail = re.sub(r'\D', '', phone)[-8:]
            call = nearby.filtered(lambda item: re.sub(r'\D', '', item.phone_number or '')[-8:] == tail)[:1]
            if call:
                user = call.user_id or user

        if not user and direction == 'incoming':
            user = provider.inbound_user_ids[:1] or provider.user_ids.filtered('active')[:1]
        if not user:
            user = request.env.ref('dotbd_voip.group_voip_manager').sudo().user_ids.filtered(
                lambda item: item.active and not item.share)[:1]
        if not user:
            raise BadRequest('No internal Odoo user is available for the call log.')

        if not call:
            partner = Call._find_partner(phone)
            call = Call.create({
                'phone_number': phone, 'direction': direction, 'state': 'terminated',
                'source': 'asterisk', 'user_id': user.id, 'company_id': company.id,
                'partner_id': partner.id or False, 'start_date': started, 'end_date': ended,
                'asterisk_uniqueid': uniqueid,
            })
        else:
            call.write({'asterisk_uniqueid': uniqueid, 'user_id': call.user_id.id or user.id})
        attachment = request.env['ir.attachment'].sudo().create({
            'name': f'asterisk-call-{uniqueid}.wav', 'type': 'binary', 'raw': data,
            'mimetype': 'audio/wav', 'res_model': call._name, 'res_id': call.id,
        })
        call.recording_attachment_id = attachment
        call.message_post(body=request.env._('Call recording uploaded from the managed Asterisk PBX.'),
                          attachment_ids=attachment.ids)
        return request.make_response(str(call.id), headers=[
            ('Content-Type', 'text/plain; charset=utf-8'), ('Cache-Control', 'no-store')])
