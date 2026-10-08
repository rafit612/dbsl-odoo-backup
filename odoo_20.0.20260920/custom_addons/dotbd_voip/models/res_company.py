# -*- coding: utf-8 -*-
import base64
import io
import json
import logging
import re
import uuid
import wave
import pytz

from odoo import SUPERUSER_ID, api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools.binary import BinaryBytes

from .utils import (AiProvidersCoolingDown, external_transfer_numbers,
                    normalize_external_transfer_number)

_logger = logging.getLogger(__name__)


class ResCompany(models.Model):
    _inherit = 'res.company'

    dotbd_voip_log_calls = fields.Boolean(
        string='Log Calls in Chatter', default=True,
        help='When a call ends, post its summary (duration, outcome, note) in the '
             'chatter of the record it was made from, or of the contact.')

    # Each customer-support subsystem has its own explicit admin switch.
    dotbd_voip_enable_recording = fields.Boolean(string='Enable Call Recording', default=True)
    dotbd_voip_recording_notice = fields.Boolean(string='Announce Recording Notice', default=True)
    dotbd_voip_outbound_recording_notice = fields.Boolean(
        string='Also Announce It on Automated Outbound Calls', default=False,
        help='Off: an automated call (order, delivery, invoice, appointment) starts straight with its '
             'message. Turn on only where the law requires telling the customer before recording their voice.')
    dotbd_voip_recording_notice_text = fields.Char(
        string='Recording Notice', default='This call may be recorded for service quality and training.')
    dotbd_voip_auto_delete_recordings = fields.Boolean(string='Auto-delete Old Recordings', default=False)
    dotbd_voip_recording_retention_days = fields.Integer(string='Keep Recordings (days)', default=180)
    dotbd_voip_enable_support_routing = fields.Boolean(string='Enable Support Call Routing', default=False)
    dotbd_voip_enable_staff_external_transfer = fields.Boolean(
        string='Allow Staff to Transfer Calls to Approved External Numbers', default=False,
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_enable_ai_external_transfer = fields.Boolean(
        string='Allow AI to Transfer Calls to Approved External Numbers', default=False,
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_external_transfer_numbers = fields.Text(
        string='Approved External Transfer Numbers',
        help='One phone number per line (or comma-separated). Only these destinations are offered to the AI '
             'and accepted by the staff transfer control. Include the format your SIP carrier expects.',
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_enable_ivr = fields.Boolean(
        string='Enable Language and Support Menus', default=False,
        help='Optional keypad menus for managed inbound calls. The AI detects the caller\'s spoken language '
             'automatically by default; enable this only when callers should choose a menu option.')
    dotbd_voip_enable_greetings = fields.Boolean(string='Enable Greetings and Hold Music', default=False)
    dotbd_voip_ai_greeting_enabled = fields.Boolean(
        string='Use AI Greeting for Inbound Calls', default=False,
        help='When the PBX is set to AI answers every call, the live assistant speaks the opening greeting and saved greeting WAVs are skipped. In fallback mode, a saved AI Greeting WAV can play before agents ring; the live AI speaks when it takes over.')
    dotbd_voip_enable_ai_assistant = fields.Boolean(string='Enable AI Call Assistant', default=False)
    dotbd_voip_ai_allow_interruptions = fields.Boolean(
        string='Allow Caller to Interrupt AI Speech', default=False,
        help='When enabled, caller audio is sent to the AI while it speaks and may interrupt it. '
             'Keep disabled to ignore line noise and echo until the AI finishes speaking.')
    dotbd_voip_enable_transcription = fields.Boolean(string='Enable Call Transcription', default=False)
    dotbd_voip_enable_ai_sales_actions = fields.Boolean(string='Enable AI CRM and Sales Actions', default=False)
    dotbd_voip_ai_enable_inventory_lookup = fields.Boolean(
        string='Allow AI Inventory and Product Lookup', default=False)
    dotbd_voip_ai_enable_invoice_status = fields.Boolean(
        string='Allow AI Invoice Status Lookup', default=False)
    dotbd_voip_ai_enable_appointments = fields.Boolean(
        string='Allow AI Calendar Appointments', default=False)
    dotbd_voip_ai_max_order_total = fields.Monetary(
        string='Maximum AI Quotation Total', currency_field='currency_id', default=5000,
        help='Do not let AI prepare a quotation above this amount in the company currency.')
    dotbd_voip_ai_max_order_quantity = fields.Float(
        string='Maximum Total AI Quotation Quantity', default=5,
        help='Maximum sum of all item quantities in one AI quotation.')
    dotbd_voip_ai_daily_order_limit = fields.Integer(
        string='AI Quotations per Customer per Day', default=1,
        help='After this many same-day AI quotations, send another request to a representative for review.')
    dotbd_voip_ai_flag_repeat_appointments = fields.Boolean(
        string='Flag Repeat Same-Day Appointments', default=True)
    dotbd_voip_ai_order_mode = fields.Selection(
        [('quotation', 'Draft Quotation'), ('confirmed', 'Confirm Sales Order')],
        string='AI Sales Action', default='quotation', required=True)
    dotbd_voip_enable_outbound_automation = fields.Boolean(string='Enable Automated Outbound Calls', default=False)
    dotbd_voip_outbound_call_provider = fields.Selection(
        [('asterisk', 'Managed Asterisk'), ('vapi', 'Vapi AI Calling')],
        string='Automated Call Provider', default='asterisk',
        groups='dotbd_voip.group_voip_manager',
        help='Choose which service places automated customer notification calls.')
    dotbd_voip_outbound_delay_minutes = fields.Integer(
        string='Outbound Call Delay (Minutes)', default=10,
        help='Wait this many minutes before an automated order, delivery, appointment or invoice call is due. '
             'An administrator can still set an exact Scheduled At time on an individual call.')
    dotbd_voip_outbound_max_parallel = fields.Integer(
        string='Maximum Parallel Outbound Calls', default=1,
        help='Calls are queued in batches up to this limit. Keep 1 for a single-call queue unless your SIP '
             'provider confirms a higher simultaneous-call capacity.')
    dotbd_voip_outbound_spacing_enabled = fields.Boolean(
        string='Space Outbound Calls Apart', default=True,
        help='Place automated calls one after another with a gap, like a PBX queue, instead of all at once.')
    dotbd_voip_outbound_spacing_minutes = fields.Integer(
        string='Gap Between Calls (Minutes)', default=2,
        help='Minimum minutes between the start of two automated calls when spacing is on.')
    dotbd_voip_outbound_hours_enabled = fields.Boolean(
        string='Restrict AI Outbound Calls to a Daily Time Window', default=True,
        help='Calls outside this daily window stay queued and are automatically sent when the window opens.')
    dotbd_voip_outbound_start_hour = fields.Float(
        string='AI Calling Starts', default=10.0, digits=(2, 2),
        help='Local time when automated customer calls may start.')
    dotbd_voip_outbound_end_hour = fields.Float(
        string='AI Calling Ends', default=21.0, digits=(2, 2),
        help='Local time when automated customer calls must stop. Supports overnight windows.')
    dotbd_voip_outbound_timezone = fields.Char(
        string='AI Calling Time Zone', default='Asia/Dhaka',
        help='IANA time zone used for the daily outbound calling window, such as Asia/Dhaka.')
    dotbd_voip_outbound_opening_bn = fields.Char(
        string='Automated Call Opening (Bengali)',
        default='আসসালামু আলাইকুম। আমি এআই সহকারী; আমি প্রতিদিন শিখছি।',
        help='Opening words for automated calls. Available placeholders: {customer}, {company}, {reference}.')
    dotbd_voip_outbound_opening_en = fields.Char(
        string='Automated Call Opening (English)',
        default='Hello. I am the AI assistant, and I learn every day.',
        help='Opening words for automated calls. Available placeholders: {customer}, {company}, {reference}.')
    dotbd_voip_outbound_closing_bn = fields.Char(
        string='Automated Call Closing (Bengali)',
        default='ধন্যবাদ। আপনার দিনটি ভালো কাটুক।',
        help='Closing words for automated calls. Available placeholders: {customer}, {company}, {reference}.')
    dotbd_voip_outbound_closing_en = fields.Char(
        string='Automated Call Closing (English)', default='Thank you. Have a nice day.',
        help='Closing words for automated calls. Available placeholders: {customer}, {company}, {reference}.')
    dotbd_voip_outbound_closing_language = fields.Selection(
        [('same', 'Use the customer’s detected language'), ('english', 'Finish in English'),
         ('secondary', 'Finish in the configured secondary language')],
        string='Call Closing Language', default='same', required=True,
        help='The final greeting can use the customer language, English, or the configured secondary language. The secondary closing text must be translated in the field below.')
    dotbd_voip_outbound_closing_secondary = fields.Char(
        string='Automated Call Closing (Secondary Language)',
        help='Write this closing in the configured secondary language. Generate its reusable WAV in Greetings and Call Audio.')
    dotbd_voip_outbound_order_confirmation = fields.Boolean(string='Call After Sales Order Confirmation', default=False)
    dotbd_voip_outbound_quote_followup = fields.Boolean(
        string='One Call per Human-Created Quotation', default=False,
        help='Wait the configured outbound delay, read the latest quotation/order/delivery/invoice state, and place at most one customer call for that sales order. OdooBot and website-created orders are excluded. This replaces separate confirmation and delivery calls for those sales orders.')
    dotbd_voip_outbound_quote_voice_confirmation = fields.Boolean(
        string='Let Customer Confirm or Cancel a Draft Quotation by Voice', default=False,
        help='Ask for an explicit spoken yes/no on draft quotations. The managed PBX uses an available Gemini Live model first; Vapi is a fallback. Speech-only models can generate announcements but cannot interpret a spoken decision. Unclear answers leave the quotation unchanged for staff review.')
    dotbd_voip_outbound_quote_prompt_bn = fields.Char(
        string='Quotation Confirmation Question (Bengali)',
        default='আপনি কি quotation {reference} নিশ্চিত করে order করতে চান? হ্যাঁ বা না বলুন।',
        help='Available placeholders: {customer}, {company}, {reference}, {items}, {total}.')
    dotbd_voip_outbound_quote_prompt_en = fields.Char(
        string='Quotation Confirmation Question (English)',
        default='Would you like to confirm quotation {reference} as an order? Please say yes or no.',
        help='Available placeholders: {customer}, {company}, {reference}, {items}, {total}.')
    dotbd_voip_outbound_appointment_voice_confirmation = fields.Boolean(
        string='Let Customer Confirm or Cancel an Appointment by Voice', default=False,
        help='Ask the attendee to confirm or decline by voice. The managed PBX uses an available Gemini Live model first; Vapi is a fallback. Speech-only models cannot interpret a spoken decision. A clear no archives the calendar event; unclear answers leave it unchanged for staff review.')
    dotbd_voip_outbound_appointment_prompt_bn = fields.Char(
        string='Appointment Confirmation Question (Bengali)',
        default='আপনি কি {appointment} অ্যাপয়েন্টমেন্টটি নিশ্চিত করছেন? হ্যাঁ বললে নিশ্চিত থাকবে, না বললে বাতিল হিসেবে চিহ্নিত হবে।',
        help='Available placeholders: {customer}, {company}, {appointment}, {appointment_time}, {location}.')
    dotbd_voip_outbound_appointment_prompt_en = fields.Char(
        string='Appointment Confirmation Question (English)',
        default='Would you like to confirm {appointment} at {appointment_time}? Say yes to keep it or no to mark it cancelled.',
        help='Available placeholders: {customer}, {company}, {appointment}, {appointment_time}, {location}.')
    dotbd_voip_outbound_appointment_confirmation = fields.Boolean(
        string='Call for Staff-Created Appointments', default=False,
        help='Place one confirmation call for a future calendar appointment after the configured outbound delay. OdooBot-created appointments are excluded.')
    dotbd_voip_outbound_order_verification = fields.Boolean(
        string='Verify Website Orders by Call', default=False,
        help='Requires Odoo Website/eCommerce. Calls customers after website checkout and records keypad responses through Asterisk or spoken responses through Vapi. Unclear, negative, or missing answers are assigned to an administrator for review. Vapi uses a transcript to classify the answer; Odoo retains the transcript only when call transcription is enabled.')
    dotbd_voip_outbound_delivery_update = fields.Boolean(string='Call After Delivery Update', default=False)
    dotbd_voip_outbound_invoice_reminder = fields.Boolean(string='Call for Overdue Invoices', default=False)
    dotbd_voip_outbound_invoice_frequency = fields.Selection(
        [('weekly', 'Once per week'), ('monthly', 'Once per month')],
        string='Overdue Invoice Call Frequency', default='monthly', required=True,
        help='Combine all overdue balances for one customer and currency into one reminder in each period.')

    @api.constrains('dotbd_voip_outbound_delay_minutes', 'dotbd_voip_outbound_max_parallel',
                    'dotbd_voip_outbound_spacing_minutes',
                    'dotbd_voip_outbound_start_hour', 'dotbd_voip_outbound_end_hour',
                    'dotbd_voip_outbound_timezone',
                    'dotbd_voip_outbound_quote_voice_confirmation',
                    'dotbd_voip_outbound_appointment_voice_confirmation',
                    'dotbd_voip_outbound_call_provider')
    def _check_outbound_call_queue_settings(self):
        for company in self:
            if not 0 <= company.dotbd_voip_outbound_delay_minutes <= 10080:
                raise ValidationError(_('Outbound call delay must be between 0 and 10,080 minutes.'))
            if not 1 <= company.dotbd_voip_outbound_spacing_minutes <= 1440:
                raise ValidationError(_('The gap between outbound calls must be between 1 and 1,440 minutes.'))
            if not 1 <= company.dotbd_voip_outbound_max_parallel <= 100:
                raise ValidationError(_('Maximum parallel outbound calls must be between 1 and 100.'))
            for label, hour in ((_('AI calling start'), company.dotbd_voip_outbound_start_hour),
                                (_('AI calling end'), company.dotbd_voip_outbound_end_hour)):
                if not 0 <= hour < 24:
                    raise ValidationError(_('%s must be between 00:00 and 23:59.', label))
            if company.dotbd_voip_outbound_start_hour == company.dotbd_voip_outbound_end_hour:
                raise ValidationError(_('AI calling start and end times must be different.'))
            try:
                pytz.timezone(company.dotbd_voip_outbound_timezone or 'Asia/Dhaka')
            except pytz.UnknownTimeZoneError:
                raise ValidationError(_('Enter a valid IANA time zone, such as Asia/Dhaka.'))
    dotbd_voip_enable_call_dashboard = fields.Boolean(string='Enable Support Dashboard', default=False)
    dotbd_voip_enable_call_costing = fields.Boolean(
        string='Enable PBX Call Costing', default=False,
        help='Rate and report PBX call costs by provider. Every completed call keeps an immutable rate snapshot.')
    dotbd_voip_enable_call_requests = fields.Boolean(string='Enable Customer Call Requests', default=False)
    dotbd_voip_enable_inbound_sms_forwarding = fields.Boolean(
        string='Forward Incoming SMS to Discuss', default=False)
    dotbd_voip_sms_create_opportunity = fields.Boolean(
        string='Create CRM Opportunity for New SMS Customers', default=False,
        help='When CRM is installed, create a customer contact and opportunity for an incoming SMS '
             'from an unknown phone number. Later messages from that number reuse the contact.')
    dotbd_voip_sms_webhook_token = fields.Char(
        string='Inbound SMS Webhook Token', default=lambda self: uuid.uuid4().hex,
        copy=False, groups='dotbd_voip.group_voip_manager',
        help='Secret token for the incoming SMS gateway URL. Share it only with the gateway.')
    dotbd_voip_call_request_user_id = fields.Many2one(
        'res.users', string='Default Customer Request Owner', domain=[('share', '=', False)])
    dotbd_voip_call_request_department_id = fields.Many2one(
        'dotbd.voip.department', string='Customer Support Department')

    dotbd_voip_ai_name = fields.Char(
        string='AI Assistant Name (English)', default='Odoo Assistant', required=True)
    dotbd_voip_ai_secondary_language = fields.Selection([
        ('bn', 'Bengali'), ('ar', 'Arabic'), ('hi', 'Hindi'), ('ur', 'Urdu'),
        ('es', 'Spanish'), ('fr', 'French'), ('other', 'Other'),
    ], string='Secondary Name Language', default='bn',
        help='Language used only for the assistant’s alternate name. This does not restrict the languages the AI can understand or speak.')
    dotbd_voip_ai_secondary_name = fields.Char(string='AI Assistant Name (Secondary Language)')
    dotbd_voip_ai_company_name_from_odoo = fields.Boolean(
        string='Use Company Name from Odoo', default=True)
    dotbd_voip_ai_company_name_en = fields.Char(string='AI Company Name (English)')
    dotbd_voip_ai_company_name_bn = fields.Char(string='AI Company Name (Bangla)')
    dotbd_voip_ai_tts_voice = fields.Char(string='AI Speech Voice', default='Kore')
    dotbd_voip_ai_confidence = fields.Float(string='Minimum AI Action Confidence', default=0.85)
    dotbd_voip_ai_monthly_token_budget = fields.Integer(
        string='Monthly AI Token Budget', default=0,
        help='Optional local limit based on token counts reported by Gemini or Groq. Zero means no local limit.')
    dotbd_voip_ai_tokens_used = fields.Integer(compute='_compute_dotbd_voip_ai_token_usage',
                                               string='AI Tokens Used This Month')
    dotbd_voip_ai_tokens_remaining = fields.Integer(compute='_compute_dotbd_voip_ai_token_usage',
                                                   string='AI Tokens Remaining This Month')
    dotbd_voip_ai_token_reset_at = fields.Date(compute='_compute_dotbd_voip_ai_token_usage',
                                               string='AI Token Budget Resets')

    @api.depends('dotbd_voip_ai_monthly_token_budget')
    def _compute_dotbd_voip_ai_token_usage(self):
        Usage = self.env['dotbd.voip.ai.usage'].sudo() if 'dotbd.voip.ai.usage' in self.env else False
        today = fields.Date.today()
        next_month = today.replace(year=today.year + (today.month == 12),
                                   month=1 if today.month == 12 else today.month + 1, day=1)
        for company in self:
            used = Usage._monthly_total(company) if Usage else 0
            company.dotbd_voip_ai_tokens_used = used
            company.dotbd_voip_ai_tokens_remaining = max(company.dotbd_voip_ai_monthly_token_budget - used, 0) \
                if company.dotbd_voip_ai_monthly_token_budget else 0
            company.dotbd_voip_ai_token_reset_at = next_month


    def _dotbd_voip_pause_ai_for_quota(self, reason=None):
        local_budget = reason == 'local_budget'
        for company in self.sudo():
            company.write({
                'dotbd_voip_enable_ai_assistant': False,
                'dotbd_voip_ai_greeting_enabled': False,
                'dotbd_voip_enable_transcription': False,
                'dotbd_voip_enable_ai_sales_actions': False,
                'dotbd_voip_enable_outbound_automation': False,
            })
            admins = self.env.ref('dotbd_voip.group_voip_manager').sudo().user_ids
            for admin in admins:
                admin.partner_id.sudo().activity_schedule(
                    'mail.mail_activity_data_todo', user_id=admin.id,
                    summary=_('VoIP AI paused: monthly token budget reached') if local_budget else
                    _('VoIP AI paused: provider quota exhausted'),
                    note=_('The configured local monthly AI token budget was reached for %(company)s. '
                           'AI features are paused; review usage and re-enable them when appropriate.',
                           company=company.display_name) if local_budget else
                    _('The AI provider returned a quota or rate-limit error. AI features were '
                      'disabled for %(company)s. Check the provider account before re-enabling.',
                      company=company.display_name))

    def _dotbd_voip_generate_tts_wav(self, script):
        """A WAV of ``script`` from the first AI provider that can speak it."""
        self.ensure_one()
        company = self.sudo()
        if not script or len(script) > 4000:
            raise UserError(_('Enter an AI audio script of 1 to 4,000 characters.'))
        Provider = self.env['dotbd.voip.speech.profile']
        bangla = any('\u0980' <= char <= '\u09ff' for char in script)

        def job(line, model):
            if line.provider == 'elevenlabs':
                output_format = line.output_format or 'pcm_24000'
                pcm = Provider._post(
                    f'https://api.elevenlabs.io/v1/text-to-speech/{line.voice_id or "JBFqnCBsd6RMkjVDRZzb"}'
                    f'?output_format={output_format}',
                    {'xi-api-key': line.api_key, 'Content-Type': 'application/json',
                     'Accept': 'application/octet-stream'},
                     json.dumps({'text': script, 'model_id': model,
                                'voice_settings': {'stability': 0.55, 'similarity_boost': 0.75,
                                                   'speed': 1.15}},
                               ensure_ascii=False).encode('utf-8'), timeout=90, raw=True)
                wav_buffer = io.BytesIO()
                with wave.open(wav_buffer, 'wb') as wav_file:
                    wav_file.setnchannels(1)
                    wav_file.setsampwidth(2)
                    wav_file.setframerate(int(output_format.rsplit('_', 1)[1]))
                    wav_file.writeframes(pcm)
                audio = wav_buffer.getvalue()
            elif line.provider == 'groq':
                if bangla:
                    raise UserError(_('Groq voices speak English only.'))
                audio = Provider._post(
                    'https://api.groq.com/openai/v1/audio/speech',
                    {'Authorization': f'Bearer {line.api_key}', 'Content-Type': 'application/json'},
                    json.dumps({'model': model, 'input': script, 'voice': line.voice or 'austin',
                                'response_format': 'wav'}).encode('utf-8'),
                    timeout=90, raw=True)
            else:
                payload = Provider._post(
                    f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',
                    {'x-goog-api-key': line.api_key, 'Content-Type': 'application/json'},
                    json.dumps({
                            # Only the words to speak: newer Gemini TTS models read a
                            # style instruction aloud (heard on a real test call).
                            'contents': [{'parts': [{'text': script}]}],
                        'generationConfig': {
                            'responseModalities': ['AUDIO'],
                            'speechConfig': {'voiceConfig': {'prebuiltVoiceConfig': {
                                'voiceName': line.voice or company.dotbd_voip_ai_tts_voice or 'Kore'}}},
                        },
                    }, ensure_ascii=False).encode('utf-8'), timeout=90)
                inline = next((part.get('inlineData') for part in
                               payload.get('candidates', [{}])[0].get('content', {}).get('parts', [])
                               if part.get('inlineData')), None)
                if not inline:
                    raise UserError(_('Gemini returned no audio.'))
                pcm = base64.b64decode(inline.get('data') or '')
                rate = re.search(r'rate=(\d+)', inline.get('mimeType') or '')
                wav_buffer = io.BytesIO()
                with wave.open(wav_buffer, 'wb') as wav_file:
                    wav_file.setnchannels(1)
                    wav_file.setsampwidth(2)
                    wav_file.setframerate(int(rate.group(1)) if rate else 24000)
                    wav_file.writeframes(pcm)
                audio = wav_buffer.getvalue()
            if len(audio) > 32 * 1024 * 1024 or not audio.startswith(b'RIFF'):
                raise UserError(_('The voice model did not return a valid WAV file.'))
            line._count_characters(len(script))
            if line.provider == 'gemini':
                self.env['dotbd.voip.ai.usage']._record_provider_usage(
                    company, 'gemini', model, payload, purpose='speech')
            else:
                self.env['dotbd.voip.ai.usage']._record_units(
                    company, line.provider, model, 'speech', characters=len(script))
            return audio

        done = Provider._run(company, 'speech', job)
        if not done:
            retry_at = Provider._next_retry_at(company, 'speech')
            if retry_at:
                raise AiProvidersCoolingDown(retry_at)
            raise UserError(_('Every voice provider is resting on its free limit. Try again in a few minutes.'))
        return BinaryBytes(done[2], filename='dotbd-voip-ai.wav')

    @api.constrains('dotbd_voip_external_transfer_numbers',
                    'dotbd_voip_enable_staff_external_transfer',
                    'dotbd_voip_enable_ai_external_transfer')
    def _check_dotbd_voip_external_transfer_numbers(self):
        for company in self:
            raw_numbers = re.split(r'[\n,;]+', company.dotbd_voip_external_transfer_numbers or '')
            entries = [item.strip() for item in raw_numbers if item.strip()]
            normalized = [normalize_external_transfer_number(item) for item in entries]
            if any(not number for number in normalized):
                raise ValidationError(_('Use valid phone numbers with 6 to 20 digits and an optional leading +.'))
            numbers = external_transfer_numbers(company.dotbd_voip_external_transfer_numbers)
            if (company.dotbd_voip_enable_staff_external_transfer
                    or company.dotbd_voip_enable_ai_external_transfer) and not numbers:
                scoped_destinations = False
                if company.dotbd_voip_enable_ai_external_transfer:
                    scoped_destinations = bool(
                        self.env['dotbd.voip.department'].sudo().search_count([
                            ('company_id', '=', company.id), ('active', '=', True),
                            '|', ('external_transfer_number', '!=', False),
                                 ('external_transfer_numbers', '!=', False),
                        ]) or self.env['res.users'].sudo().search_count([
                            ('company_ids', 'in', company.id), ('active', '=', True),
                            ('dotbd_voip_support_external_number', '!=', False),
                        ]))
                if company.dotbd_voip_enable_staff_external_transfer or not scoped_destinations:
                    raise ValidationError(_('Add an approved company, department or agent number before enabling external call transfers.'))
            feature_codes = [number.lstrip('+') for number in numbers]
            if len(feature_codes) != len(set(feature_codes)):
                raise ValidationError(_('Approved numbers must not produce duplicate PBX transfer codes.'))

    def write(self, vals):
        refresh_fields = {
            'dotbd_voip_enable_staff_external_transfer',
            'dotbd_voip_enable_ai_external_transfer',
            'dotbd_voip_external_transfer_numbers',
        }
        should_refresh = bool(refresh_fields.intersection(vals))
        result = super().write(vals)
        if should_refresh:
            provider_ids = self.env['dotbd.voip.provider'].sudo().search([
                ('company_id', 'in', self.ids), ('active', '=', True),
            ]).ids
            if provider_ids:
                registry = self.env.registry

                def refresh_external_transfer_routes():
                    try:
                        with registry.cursor() as cr:
                            env = api.Environment(cr, SUPERUSER_ID, {})
                            providers = env['dotbd.voip.provider'].browse(provider_ids).exists()
                            for provider in providers:
                                if provider.middleware_tenant_slug:
                                    provider.action_sync_middleware()
                                elif provider.pbx_managed:
                                    provider.action_apply_asterisk()
                            cr.commit()
                    except Exception:
                        _logger.exception('Could not refresh PBX external-transfer routes for provider IDs %s',
                                          provider_ids)

                self.env.cr.postcommit.add(refresh_external_transfer_routes)
        return result


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    dotbd_voip_log_calls = fields.Boolean(related='company_id.dotbd_voip_log_calls', readonly=False)
    dotbd_voip_enable_recording = fields.Boolean(related='company_id.dotbd_voip_enable_recording', readonly=False)
    dotbd_voip_recording_notice = fields.Boolean(related='company_id.dotbd_voip_recording_notice', readonly=False)
    dotbd_voip_outbound_recording_notice = fields.Boolean(
        related='company_id.dotbd_voip_outbound_recording_notice', readonly=False)
    dotbd_voip_recording_notice_text = fields.Char(related='company_id.dotbd_voip_recording_notice_text', readonly=False)
    dotbd_voip_auto_delete_recordings = fields.Boolean(related='company_id.dotbd_voip_auto_delete_recordings', readonly=False)
    dotbd_voip_recording_retention_days = fields.Integer(related='company_id.dotbd_voip_recording_retention_days', readonly=False)
    dotbd_voip_enable_support_routing = fields.Boolean(related='company_id.dotbd_voip_enable_support_routing', readonly=False)
    dotbd_voip_enable_staff_external_transfer = fields.Boolean(
        related='company_id.dotbd_voip_enable_staff_external_transfer', readonly=False,
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_enable_ai_external_transfer = fields.Boolean(
        related='company_id.dotbd_voip_enable_ai_external_transfer', readonly=False,
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_external_transfer_numbers = fields.Text(
        related='company_id.dotbd_voip_external_transfer_numbers', readonly=False,
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_enable_ivr = fields.Boolean(related='company_id.dotbd_voip_enable_ivr', readonly=False)
    dotbd_voip_enable_greetings = fields.Boolean(related='company_id.dotbd_voip_enable_greetings', readonly=False)
    dotbd_voip_ai_greeting_enabled = fields.Boolean(
        related='company_id.dotbd_voip_ai_greeting_enabled', readonly=False)
    dotbd_voip_enable_ai_assistant = fields.Boolean(related='company_id.dotbd_voip_enable_ai_assistant', readonly=False)
    dotbd_voip_ai_allow_interruptions = fields.Boolean(
        related='company_id.dotbd_voip_ai_allow_interruptions', readonly=False)
    dotbd_voip_enable_transcription = fields.Boolean(related='company_id.dotbd_voip_enable_transcription', readonly=False)
    dotbd_voip_enable_ai_sales_actions = fields.Boolean(related='company_id.dotbd_voip_enable_ai_sales_actions', readonly=False)
    dotbd_voip_ai_enable_inventory_lookup = fields.Boolean(
        related='company_id.dotbd_voip_ai_enable_inventory_lookup', readonly=False)
    dotbd_voip_ai_enable_invoice_status = fields.Boolean(
        related='company_id.dotbd_voip_ai_enable_invoice_status', readonly=False)
    dotbd_voip_ai_enable_appointments = fields.Boolean(
        related='company_id.dotbd_voip_ai_enable_appointments', readonly=False)
    dotbd_voip_company_currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id', readonly=True, string='Phone Currency')
    dotbd_voip_ai_max_order_total = fields.Monetary(
        related='company_id.dotbd_voip_ai_max_order_total', readonly=False,
        currency_field='dotbd_voip_company_currency_id')
    dotbd_voip_ai_max_order_quantity = fields.Float(
        related='company_id.dotbd_voip_ai_max_order_quantity', readonly=False)
    dotbd_voip_ai_daily_order_limit = fields.Integer(
        related='company_id.dotbd_voip_ai_daily_order_limit', readonly=False)
    dotbd_voip_ai_flag_repeat_appointments = fields.Boolean(
        related='company_id.dotbd_voip_ai_flag_repeat_appointments', readonly=False)
    dotbd_voip_ai_order_mode = fields.Selection(related='company_id.dotbd_voip_ai_order_mode', readonly=False)
    dotbd_voip_enable_outbound_automation = fields.Boolean(related='company_id.dotbd_voip_enable_outbound_automation', readonly=False)
    dotbd_voip_outbound_order_confirmation = fields.Boolean(related='company_id.dotbd_voip_outbound_order_confirmation', readonly=False)
    dotbd_voip_outbound_opening_bn = fields.Char(related='company_id.dotbd_voip_outbound_opening_bn', readonly=False)
    dotbd_voip_outbound_opening_en = fields.Char(related='company_id.dotbd_voip_outbound_opening_en', readonly=False)
    dotbd_voip_outbound_closing_bn = fields.Char(related='company_id.dotbd_voip_outbound_closing_bn', readonly=False)
    dotbd_voip_outbound_closing_en = fields.Char(related='company_id.dotbd_voip_outbound_closing_en', readonly=False)
    dotbd_voip_outbound_closing_language = fields.Selection(
        related='company_id.dotbd_voip_outbound_closing_language', readonly=False)
    dotbd_voip_outbound_closing_secondary = fields.Char(
        related='company_id.dotbd_voip_outbound_closing_secondary', readonly=False)
    dotbd_voip_outbound_quote_followup = fields.Boolean(
        related='company_id.dotbd_voip_outbound_quote_followup', readonly=False)
    dotbd_voip_outbound_quote_voice_confirmation = fields.Boolean(
        related='company_id.dotbd_voip_outbound_quote_voice_confirmation', readonly=False,
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_outbound_quote_prompt_bn = fields.Char(
        related='company_id.dotbd_voip_outbound_quote_prompt_bn', readonly=False,
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_outbound_quote_prompt_en = fields.Char(
        related='company_id.dotbd_voip_outbound_quote_prompt_en', readonly=False,
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_outbound_appointment_voice_confirmation = fields.Boolean(
        related='company_id.dotbd_voip_outbound_appointment_voice_confirmation', readonly=False,
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_outbound_appointment_prompt_bn = fields.Char(
        related='company_id.dotbd_voip_outbound_appointment_prompt_bn', readonly=False,
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_outbound_appointment_prompt_en = fields.Char(
        related='company_id.dotbd_voip_outbound_appointment_prompt_en', readonly=False,
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_outbound_appointment_voice_confirmation = fields.Boolean(
        related='company_id.dotbd_voip_outbound_appointment_voice_confirmation', readonly=False,
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_outbound_appointment_confirmation = fields.Boolean(
        related='company_id.dotbd_voip_outbound_appointment_confirmation', readonly=False)
    dotbd_voip_outbound_order_verification = fields.Boolean(
        related='company_id.dotbd_voip_outbound_order_verification', readonly=False)
    dotbd_voip_website_sale_available = fields.Boolean(compute='_compute_dotbd_voip_website_sale_available')
    dotbd_voip_outbound_delivery_update = fields.Boolean(related='company_id.dotbd_voip_outbound_delivery_update', readonly=False)
    dotbd_voip_outbound_invoice_reminder = fields.Boolean(related='company_id.dotbd_voip_outbound_invoice_reminder', readonly=False)
    dotbd_voip_outbound_invoice_frequency = fields.Selection(
        related='company_id.dotbd_voip_outbound_invoice_frequency', readonly=False)
    dotbd_voip_enable_call_dashboard = fields.Boolean(related='company_id.dotbd_voip_enable_call_dashboard', readonly=False)
    dotbd_voip_enable_call_costing = fields.Boolean(
        related='company_id.dotbd_voip_enable_call_costing', readonly=False,
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_enable_call_requests = fields.Boolean(related='company_id.dotbd_voip_enable_call_requests', readonly=False)
    dotbd_voip_enable_inbound_sms_forwarding = fields.Boolean(
        related='company_id.dotbd_voip_enable_inbound_sms_forwarding', readonly=False)
    dotbd_voip_sms_create_opportunity = fields.Boolean(
        related='company_id.dotbd_voip_sms_create_opportunity', readonly=False)
    dotbd_voip_sms_webhook_token = fields.Char(
        related='company_id.dotbd_voip_sms_webhook_token', readonly=False,
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_sms_webhook_url = fields.Char(
        string='Inbound SMS Webhook URL', compute='_compute_dotbd_voip_sms_webhook_url',
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_call_request_user_id = fields.Many2one(related='company_id.dotbd_voip_call_request_user_id', readonly=False)
    dotbd_voip_call_request_department_id = fields.Many2one(related='company_id.dotbd_voip_call_request_department_id', readonly=False)

    @api.depends('dotbd_voip_sms_webhook_token')
    def _compute_dotbd_voip_sms_webhook_url(self):
        base_url = (self.env['ir.config_parameter'].sudo().get_str('web.base.url') or '').rstrip('/')
        for settings in self:
            settings.dotbd_voip_sms_webhook_url = (
                f'{base_url}/dotbd_voip/sms/inbound/{settings.dotbd_voip_sms_webhook_token}'
                if base_url and settings.dotbd_voip_sms_webhook_token else False)
    dotbd_voip_ai_name = fields.Char(related='company_id.dotbd_voip_ai_name', readonly=False)
    dotbd_voip_ai_secondary_language = fields.Selection(
        related='company_id.dotbd_voip_ai_secondary_language', readonly=False)
    dotbd_voip_ai_secondary_name = fields.Char(
        related='company_id.dotbd_voip_ai_secondary_name', readonly=False)
    dotbd_voip_ai_company_name_from_odoo = fields.Boolean(
        related='company_id.dotbd_voip_ai_company_name_from_odoo', readonly=False)
    dotbd_voip_ai_company_name_en = fields.Char(
        related='company_id.dotbd_voip_ai_company_name_en', readonly=False)
    dotbd_voip_ai_company_name_bn = fields.Char(
        related='company_id.dotbd_voip_ai_company_name_bn', readonly=False)
    dotbd_voip_ai_tts_voice = fields.Char(related='company_id.dotbd_voip_ai_tts_voice', readonly=False)
    dotbd_voip_ai_provider_summary = fields.Char(compute='_compute_dotbd_voip_ai_provider_summary',
                                                 string='AI Providers in Use')

    @api.depends('company_id')
    def _compute_dotbd_voip_ai_provider_summary(self):
        Provider = self.env['dotbd.voip.speech.profile'].sudo()
        for settings in self:
            lines = Provider.search([('company_id', '=', settings.company_id.id), ('active', '=', True)])
            settings.dotbd_voip_ai_provider_summary = ' → '.join(lines.mapped('name')) or _(
                'None yet. Add a free Gemini or Groq key to start.')
    dotbd_voip_outbound_call_provider = fields.Selection(
        related='company_id.dotbd_voip_outbound_call_provider', readonly=False,
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_outbound_delay_minutes = fields.Integer(
        related='company_id.dotbd_voip_outbound_delay_minutes', readonly=False,
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_outbound_max_parallel = fields.Integer(
        related='company_id.dotbd_voip_outbound_max_parallel', readonly=False,
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_outbound_spacing_enabled = fields.Boolean(
        related='company_id.dotbd_voip_outbound_spacing_enabled', readonly=False,
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_outbound_spacing_minutes = fields.Integer(
        related='company_id.dotbd_voip_outbound_spacing_minutes', readonly=False,
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_outbound_hours_enabled = fields.Boolean(
        related='company_id.dotbd_voip_outbound_hours_enabled', readonly=False,
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_outbound_start_hour = fields.Float(
        related='company_id.dotbd_voip_outbound_start_hour', readonly=False,
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_outbound_end_hour = fields.Float(
        related='company_id.dotbd_voip_outbound_end_hour', readonly=False,
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_outbound_timezone = fields.Char(
        related='company_id.dotbd_voip_outbound_timezone', readonly=False,
        groups='dotbd_voip.group_voip_manager')
    dotbd_voip_ai_confidence = fields.Float(related='company_id.dotbd_voip_ai_confidence', readonly=False)
    dotbd_voip_ai_monthly_token_budget = fields.Integer(
        related='company_id.dotbd_voip_ai_monthly_token_budget', readonly=False)
    dotbd_voip_ai_tokens_used = fields.Integer(related='company_id.dotbd_voip_ai_tokens_used', readonly=True)
    dotbd_voip_ai_tokens_remaining = fields.Integer(
        related='company_id.dotbd_voip_ai_tokens_remaining', readonly=True)
    dotbd_voip_ai_token_reset_at = fields.Date(related='company_id.dotbd_voip_ai_token_reset_at', readonly=True)

    @api.depends_context('uid')
    def _compute_dotbd_voip_website_sale_available(self):
        available = 'sale.order' in self.env and 'website_id' in self.env['sale.order']._fields
        for settings in self:
            settings.dotbd_voip_website_sale_available = available
