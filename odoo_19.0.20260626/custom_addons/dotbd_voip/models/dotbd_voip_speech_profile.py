# -*- coding: utf-8 -*-
"""AI Providers: one list of API keys, used in order with automatic fallback.

Each line is one account (ElevenLabs, Vapi, Gemini or Groq). Odoo reads the
provider's model list and picks the best models for every job the provider
can do. When a job runs, Odoo tries the lines in order: if a model is out of
quota or fails, it tries the line's next model, then the next line. A line
that hit its limit rests for a while and is tried again afterwards.
"""
import json
import logging
import re
from datetime import datetime, timedelta
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

import psycopg2

import odoo
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError

from .utils import api_request

_logger = logging.getLogger(__name__)

# Jobs each provider can do, in the order Odoo prefers them.
# "phone_agent" = automated customer calls: Vapi places them itself; the
# voice providers place them through the managed Asterisk line instead
# (spoken message, the customer answers with keys), e.g. as Vapi's fallback.
TASKS = {
    'gemini': ('text', 'transcribe', 'speech', 'live', 'phone_agent'),
    'groq': ('text', 'transcribe', 'speech', 'phone_agent'),
    'elevenlabs': ('speech', 'phone_agent'),
    'vapi': ('phone_agent',),
}
# Jobs that are done with a model (each has a <job>_models list).
MODEL_JOBS = ('text', 'transcribe', 'speech', 'live')
TASK_LABELS = {
    'text': 'Text', 'transcribe': 'Transcription', 'speech': 'Voice',
    'live': 'Live call', 'phone_agent': 'Phone agent',
}
# Used until the provider's model list has been read.
DEFAULT_MODELS = {
    'gemini': {'text': 'gemini-3.8-flash,gemini-3.7-flash,gemini-2.5-flash',
               'transcribe': 'gemini-flash-latest,gemini-2.5-flash',
               'speech': 'gemini-3.8-flash-lite-tts,gemini-3.8-flash-tts,gemini-2.5-flash-preview-tts',
               'live': 'gemini-3.8-live,gemini-2.5-flash-native-audio-preview-12-2025'},
    'groq': {'text': 'openai/gpt-oss-120b,llama-3.3-70b-versatile',
             'transcribe': 'whisper-large-v3-turbo,whisper-large-v3',
             'speech': 'canopylabs/orpheus-v1-english'},
    'elevenlabs': {'speech': 'eleven_multilingual_v2,eleven_flash_v2_5'},
    'vapi': {},
}
MODELS_PER_TASK = 3            # switched on automatically, best first
MODELS_LISTED = 25             # kept (switched off) so the admin can pick others
RATE_LIMIT_REST = 60            # seconds, when the provider gives no Retry-After
QUOTA_REST = 30 * 60            # seconds, free quota used up (per-minute or per-day)


class AiLimitReached(Exception):
    """The provider refused because of quota or rate limit."""

    def __init__(self, message='', retry_after=None, exhausted=False):
        super().__init__(message)
        self.retry_after = retry_after
        self.exhausted = exhausted


class AiKeyRejected(Exception):
    """The provider refused the API key itself (401/403): no model of this line can work."""


MODEL_GONE_REST = 24 * 3600     # seconds, a retired / unknown model (404 model_not_found)


def _version_key(name):
    match = re.search(r'(\d+)\.(\d+)', name)
    return (int(match.group(1)), int(match.group(2))) if match else (0, 0)


def rank_gemini(listing):
    """Best Gemini models per job from a /v1beta/models listing."""
    by_task = {task: [] for task in MODEL_JOBS}
    for item in listing:
        name = item.get('name', '').removeprefix('models/')
        methods = item.get('supportedGenerationMethods', [])
        lower = name.lower()
        if not lower.startswith('gemini'):
            continue
        if 'bidiGenerateContent' in methods:
            if not any(tag in lower for tag in ('transcribe', 'translate', 'robotics', 'thinking')):
                by_task['live'].append(name)
            continue
        if 'generateContent' not in methods:
            continue
        if 'tts' in lower:
            by_task['speech'].append(name)
        elif not any(tag in lower for tag in ('image', 'embedding', 'robotics', 'computer-use',
                                              'research', 'customtools', 'omni')):
            if 'transcribe' in lower:
                by_task['transcribe'].append(name)
            elif 'flash' in lower:
                by_task['text'].append(name)
                by_task['transcribe'].append(name)

    def order(name):
        lower = name.lower()
        # Stable before preview, newest version first, "lite" after full flash.
        return ('preview' in lower, tuple(-n for n in _version_key(lower)),
                'lite' in lower, 'latest' not in lower, lower)
    return {task: sorted(dict.fromkeys(names), key=order)[:MODELS_LISTED]
            for task, names in by_task.items()}


def rank_groq(listing):
    names = [item.get('id') for item in listing if item.get('id') and item.get('active', True)]
    lower = {name: name.lower() for name in names}
    text = [n for n in names if not any(t in lower[n] for t in ('whisper', 'tts', 'orpheus', 'guard', 'embed',
                                                                  'playai', 'compound', 'prompt'))]
    preference = ('gpt-oss-120b', 'llama-4', 'llama-3.3-70b', 'qwen', 'kimi', 'gpt-oss-20b', 'llama-3.1-8b')
    text.sort(key=lambda n: (next((i for i, p in enumerate(preference) if p in lower[n]), 99), lower[n]))
    transcribe = sorted((n for n in names if 'whisper' in lower[n]),
                        key=lambda n: ('turbo' not in lower[n], lower[n]))
    speech = sorted((n for n in names if 'orpheus' in lower[n] or 'tts' in lower[n]),
                    key=lambda n: ('english' not in lower[n], lower[n]))
    return {'text': text[:MODELS_LISTED], 'transcribe': transcribe[:MODELS_LISTED],
            'speech': speech[:MODELS_LISTED]}


def rank_elevenlabs(listing):
    """Text-to-speech models, Bangla-capable first."""
    usable = [item for item in listing if item.get('can_do_text_to_speech')]
    preference = ('eleven_multilingual_v2', 'eleven_v3', 'eleven_flash_v2_5', 'eleven_turbo_v2_5')

    def order(item):
        langs = {lang.get('language_id') for lang in item.get('languages') or []}
        model_id = item.get('model_id', '')
        return ('bn' not in langs, preference.index(model_id) if model_id in preference else 99, model_id)
    return {'speech': [item['model_id'] for item in sorted(usable, key=order)][:MODELS_LISTED]}


class DotbdVoipSpeechProfile(models.Model):
    _name = 'dotbd.voip.speech.profile'
    _description = 'AI Provider'
    _order = 'sequence, id'

    name = fields.Char(compute='_compute_name', store=True, readonly=False)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    provider = fields.Selection([
        ('gemini', 'Gemini'), ('groq', 'Groq'), ('elevenlabs', 'ElevenLabs'), ('vapi', 'Vapi'),
    ], required=True, default='gemini', index=True)
    api_key = fields.Char(string='API Key', required=True, copy=False, groups='dotbd_voip.group_voip_manager')
    capabilities = fields.Char(compute='_compute_capabilities', string='Used For (summary)')

    text_models = fields.Char(string='Text Models')
    transcribe_models = fields.Char(string='Transcription Models')
    speech_models = fields.Char(string='Voice Models')
    live_models = fields.Char(string='Live Call Models')
    models_checked_at = fields.Datetime(string='Models Checked', readonly=True, copy=False)

    voice = fields.Char(string='Voice', help='Gemini or Groq voice name, e.g. Kore. Empty: the default voice.')
    voice_id = fields.Char(string='Voice ID', default='JBFqnCBsd6RMkjVDRZzb',
                           help='ElevenLabs voice. The default is the free "George" voice.')
    output_format = fields.Selection([
        ('pcm_16000', 'PCM 16 kHz'), ('pcm_22050', 'PCM 22.05 kHz'), ('pcm_24000', 'PCM 24 kHz'),
    ], default='pcm_24000')
    vapi_assistant_id = fields.Char(string='Assistant ID')
    vapi_phone_number_id = fields.Char(string='Phone Number ID')

    state = fields.Selection([
        ('ready', 'Ready'), ('resting', 'Resting'), ('error', 'Error'),
    ], compute='_compute_state', string='Status')
    retry_after = fields.Datetime(string='Resting Until', readonly=True, copy=False, index=True)
    last_success = fields.Datetime(readonly=True, copy=False)
    last_error = fields.Char(readonly=True, copy=False)
    last_failed_model = fields.Char(readonly=True, copy=False)
    last_failure_kind = fields.Selection([
        ('quota', 'Quota exceeded'), ('rate_limit', 'Rate limited'), ('provider_error', 'Provider error'),
    ], readonly=True, copy=False)
    last_model_failure_at = fields.Datetime(readonly=True, copy=False)

    monthly_character_limit = fields.Integer(
        string='Monthly Character Budget', default=0,
        help='Optional limit Odoo keeps for voice generation. Zero means no limit.')
    local_characters_used = fields.Integer(readonly=True, copy=False, default=0)
    local_usage_reset_at = fields.Datetime(readonly=True, copy=False)
    external_characters_used = fields.Integer(readonly=True, copy=False)
    external_character_limit = fields.Integer(readonly=True, copy=False)
    external_reset_at = fields.Datetime(readonly=True, copy=False)
    external_usage_checked_at = fields.Datetime(readonly=True, copy=False)
    usage_percent = fields.Float(compute='_compute_usage', string='Used')
    key_hint = fields.Char(compute='_compute_key_hint', string='Key')

    @api.depends('provider')
    def _compute_name(self):
        labels = dict(self._fields['provider'].selection)
        for line in self:
            if not line.name:
                line.name = labels.get(line.provider)

    @api.depends('provider')
    def _compute_capabilities(self):
        for line in self:
            line.capabilities = ', '.join(TASK_LABELS[task] for task in TASKS.get(line.provider, ()))

    @api.depends('retry_after', 'last_error', 'last_success', 'last_failure_kind')
    def _compute_state(self):
        now = fields.Datetime.now()
        for line in self:
            if line.retry_after and line.retry_after > now:
                line.state = 'resting'
            elif line.retry_after and line.retry_after <= now and line.last_failure_kind in (False, 'quota', 'rate_limit'):
                # Expired quota/rate-limit backoffs are retryable. Keep the
                # provider from remaining in Error because its old message
                # ('Limit reached, resting') was never cleared.
                line.state = 'ready'
            elif line.last_error:
                line.state = 'error'
            else:
                line.state = 'ready'

    @api.depends('api_key')
    def _compute_key_hint(self):
        for line in self:
            line.key_hint = ('••••' + line.api_key[-4:]) if line.api_key else ''

    @api.depends('local_characters_used', 'monthly_character_limit',
                 'external_characters_used', 'external_character_limit')
    def _compute_usage(self):
        for line in self:
            if line.external_character_limit:
                used, limit = line.external_characters_used, line.external_character_limit
            else:
                used, limit = line.local_characters_used, line.monthly_character_limit
            line.usage_percent = min(100.0, used / limit * 100.0) if limit else 0.0

    # ------------------------------------------------------------------
    # Setup
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        for line in lines:
            line._fill_default_models()
        lines._detect_quietly()
        return lines

    def write(self, vals):
        result = super().write(vals)
        if 'provider' in vals:
            for line in self:
                line._fill_default_models(force=True)
        if 'api_key' in vals or 'provider' in vals:
            self.write({'retry_after': False, 'last_error': False})
            self._detect_quietly()
        return result

    def _fill_default_models(self, force=False):
        defaults = DEFAULT_MODELS.get(self.provider, {})
        values = {f'{task}_models': defaults.get(task, False)
                  for task in ('text', 'transcribe', 'speech', 'live')
                  if force or not self[f'{task}_models']}
        if values:
            super(DotbdVoipSpeechProfile, self).write(values)

    def _detect_quietly(self):
        if self.env.context.get('dotbd_voip_no_detect') or odoo.modules.module.current_test:
            return
        for line in self:
            try:
                line._detect_models()
            except UserError as error:
                super(DotbdVoipSpeechProfile, line).write({'last_error': str(error)[:250]})

    def _check_manager(self):
        if not self.env.user.has_group('dotbd_voip.group_voip_manager'):
            raise AccessError(_('Only VoIP administrators can manage AI providers.'))

    def action_detect_models(self):
        self._check_manager()
        for line in self:
            line._detect_models()
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'title': _('AI provider checked'),
                           'message': _('The key works. Odoo picked the best models it offers.'),
                           'type': 'success', 'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}}}

    def _get_json(self, url, headers):
        try:
            with urlopen(api_request(url, headers=headers), timeout=20) as response:
                return json.loads(response.read().decode('utf-8'))
        except HTTPError as error:
            reason = self._http_error_reason(error)
            if error.code in (401, 403):
                raise UserError(_('%(name)s refused the request: %(reason)s', name=self.name,
                                  reason=reason or _('check the API key and save again.'))) from error
            raise UserError(_('%(name)s answered HTTP %(code)s. %(reason)s', name=self.name,
                              code=error.code, reason=reason)) from error
        except (URLError, TimeoutError, ValueError) as error:
            raise UserError(_('Could not reach %(name)s: %(error)s', name=self.name, error=error)) from error

    @staticmethod
    def _http_error_reason(error):
        """The provider's own explanation (ElevenLabs: detail.message, Vapi:
        message), e.g. which permission the key is missing."""
        try:
            body = error.read(4096).decode('utf-8', 'replace')
        except Exception:  # noqa: BLE001 - the reason is only a hint
            return ''
        try:
            data = json.loads(body)
        except ValueError:
            return body.strip()[:200]
        detail = data.get('detail') if isinstance(data, dict) else None
        message = (detail.get('message') if isinstance(detail, dict) else detail) or \
            (data.get('message') if isinstance(data, dict) else '')
        if isinstance(message, list):
            message = '; '.join(map(str, message))
        return str(message or '')[:300]

    def _detect_models(self):
        """Read the provider's model list and keep the best models per job."""
        self.ensure_one()
        line = self.sudo()
        if line.provider == 'gemini':
            listing, token = [], ''
            while True:
                page = line._get_json(
                    'https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000'
                    + (f'&pageToken={token}' if token else ''), {'x-goog-api-key': line.api_key})
                listing += page.get('models', [])
                token = page.get('nextPageToken')
                if not token:
                    break
            ranked = rank_gemini(listing)
        elif line.provider == 'groq':
            ranked = rank_groq(line._get_json('https://api.groq.com/openai/v1/models',
                                              {'Authorization': f'Bearer {line.api_key}'}).get('data', []))
        elif line.provider == 'elevenlabs':
            ranked = rank_elevenlabs(line._get_json('https://api.elevenlabs.io/v1/models',
                                                    {'xi-api-key': line.api_key}))
            try:
                line._refresh_elevenlabs_usage()
            except UserError as error:
                _logger.info('ElevenLabs usage not readable for %s: %s', line.name, error)
        else:
            headers = {'Authorization': f'Bearer {line.api_key}'}
            assistants = line._get_json('https://api.vapi.ai/assistant?limit=100', headers)
            phones = line._get_json('https://api.vapi.ai/phone-number?limit=100', headers)
            values = {}
            if not line.vapi_assistant_id and isinstance(assistants, list) and assistants:
                values['vapi_assistant_id'] = assistants[0].get('id')
            if not line.vapi_phone_number_id and isinstance(phones, list) and phones:
                values['vapi_phone_number_id'] = phones[0].get('id')
            super(DotbdVoipSpeechProfile, line).write(
                {**values, 'models_checked_at': fields.Datetime.now(), 'last_error': False})
            return
        values = {f'{task}_models': ','.join(names) or False for task, names in ranked.items()}
        values.update(models_checked_at=fields.Datetime.now(), last_error=False)
        super(DotbdVoipSpeechProfile, line).write(values)

    def _refresh_elevenlabs_usage(self):
        payload = self._get_json('https://api.elevenlabs.io/v1/user/subscription', {'xi-api-key': self.api_key})
        reset_epoch = payload.get('next_character_count_reset_unix')
        super(DotbdVoipSpeechProfile, self).write({
            'external_characters_used': int(payload.get('character_count') or 0),
            'external_character_limit': int(payload.get('character_limit') or 0),
            'external_reset_at': datetime.utcfromtimestamp(int(reset_epoch)) if reset_epoch else False,
            'external_usage_checked_at': fields.Datetime.now(),
        })

    def action_clear_pause(self):
        self._check_manager()
        self.write({'retry_after': False, 'last_error': False, 'last_failed_model': False,
                    'last_failure_kind': False, 'last_model_failure_at': False})
        if 'model_ids' in self._fields:
            self.sudo().model_ids.write({'retry_after': False, 'failure_kind': False})
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    # ------------------------------------------------------------------
    # Running a job with fallback
    # ------------------------------------------------------------------

    def _models(self, task, include_resting=False):
        self.ensure_one()
        if task == 'phone_agent':
            if self.provider == 'vapi':
                return [''] if self.vapi_assistant_id and self.vapi_phone_number_id else []
            # In Vapi-first mode, a configured voice provider can fall back to
            # originating the prepared WAV through the managed Asterisk trunk.
            return ['asterisk-fallback'] if self.speech_models else []
        return [name.strip() for name in (self[f'{task}_models'] or '').split(',') if name.strip()]

    @api.model
    def _ready(self, company, task):
        now = fields.Datetime.now()
        lines = self.sudo().search([
            ('company_id', '=', company.id), ('active', '=', True), ('api_key', '!=', False),
            ('provider', 'in', [p for p, tasks in TASKS.items() if task in tasks]),
            ('job_ids.code', '=', task),
            '|', ('retry_after', '=', False), ('retry_after', '<=', now),
        ], order='sequence, id')
        return lines.filtered(lambda line: line._models(task) and not line._over_budget(now))

    @api.model
    def _next_retry_at(self, company, task, provider_filter=None):
        """Return the earliest known reset among configured providers for a task."""
        now = fields.Datetime.now()
        lines = self.sudo().search([
            ('company_id', '=', company.id), ('active', '=', True), ('api_key', '!=', False),
            ('provider', 'in', [provider for provider, tasks in TASKS.items() if task in tasks]),
            ('job_ids.code', '=', task),
        ])
        if provider_filter:
            lines = lines.filtered(lambda line: line.provider in provider_filter)
        retry_times = []
        if 'model_ids' in self._fields:
            resting = lines.sudo().model_ids.filtered(
                lambda row: row.task == task and row.enabled and row.retry_after and row.retry_after > now)
            retry_times += resting.mapped('retry_after')
        for line in lines.filtered(lambda item: item._models(task, include_resting=True)):
            if line.retry_after and line.retry_after > now:
                retry_times.append(line.retry_after)
            if (line.monthly_character_limit
                    and line.local_characters_used >= line.monthly_character_limit
                    and line.local_usage_reset_at and line.local_usage_reset_at > now):
                retry_times.append(line.local_usage_reset_at)
            if (line.external_character_limit
                    and line.external_characters_used >= line.external_character_limit
                    and line.external_reset_at and line.external_reset_at > now):
                retry_times.append(line.external_reset_at)
        return min(retry_times) if retry_times else False

    def _over_budget(self, now):
        if self.local_usage_reset_at and self.local_usage_reset_at <= now:
            self._set_status({'local_characters_used': 0, 'local_usage_reset_at': False})
        if self.monthly_character_limit and self.local_characters_used >= self.monthly_character_limit:
            return True
        return bool(self.external_character_limit
                    and self.external_characters_used >= self.external_character_limit
                    and (not self.external_reset_at or self.external_reset_at > now))

    def _set_status(self, values):
        """Save rest/error status on its own cursor: it must survive the
        rollback when the job that ran into it fails."""
        self._write_isolated(self, values, plain_write=True)

    @api.model
    def _write_isolated(self, records, values, plain_write=False):
        """Write on a separate cursor so the status survives a rollback.

        The current transaction may already hold the row lock (an earlier
        success in the same cron run wrote ``last_success``); the separate
        cursor would then wait for it forever. A short lock timeout falls
        back to writing in the current transaction instead of hanging.
        """
        def do_write(target):
            if plain_write:
                super(DotbdVoipSpeechProfile, target).write(values)
            else:
                target.write(values)
        if not records:
            return
        if odoo.modules.module.current_test:
            do_write(records)
            return
        try:
            with self.env.registry.cursor() as cr:
                cr.execute("SET LOCAL lock_timeout = '3s'")
                # Check the lock without waiting (SKIP LOCKED never raises): a row
                # held by the running transaction is written in that transaction.
                cr.execute(f'SELECT id FROM "{records._table}" WHERE id IN %s FOR UPDATE SKIP LOCKED',
                           [tuple(records.ids)])
                if len(cr.fetchall()) < len(records):
                    cr.rollback()
                    locked = True
                else:
                    do_write(records.with_env(records.env(cr=cr)))
                    locked = False
        except psycopg2.errors.LockNotAvailable:
            locked = True
        if locked:
            do_write(records)
            return
        records.invalidate_recordset(list(values))

    def _record_model_failure(self, model, kind, retry_seconds=None):
        """Keep safe model-failure metadata; never save provider response bodies here.

        Quotas are per model (Gemini free tier especially), so a limited model
        rests on its own row and the provider's other models keep working.
        """
        now = fields.Datetime.now()
        self._set_status({
            'last_failed_model': (model or '')[:256],
            'last_failure_kind': kind,
            'last_model_failure_at': now,
        })
        if kind in ('quota', 'rate_limit') and model and 'model_ids' in self._fields:
            rows = self.sudo().model_ids.filtered(lambda row: row.name == model)
            seconds = retry_seconds or (QUOTA_REST if kind == 'quota' else RATE_LIMIT_REST)
            self._write_isolated(rows, {'retry_after': now + timedelta(seconds=seconds),
                                        'failure_kind': kind})

    @api.model
    def _run(self, company, task, job, preferred_model_id=None,
             preferred_provider=None, provider_filter=None, exclude_models=None):
        """Run ``job(line, model)`` on the first line and model that works.

        ``job`` returns the result, raises ``AiLimitReached`` for quota/rate
        limits and ``UserError`` for anything else. Returns (line, model,
        result), or None when every line is resting on its limit.
        """
        lines = self._ready(company, task)
        if provider_filter:
            provider_filter = set(provider_filter)
            lines = lines.filtered(lambda line: line.provider in provider_filter)
        if preferred_provider:
            preferred_lines = lines.filtered(lambda line: line.provider == preferred_provider)
            lines = preferred_lines + (lines - preferred_lines)
        preferred = self.env['dotbd.voip.speech.model'].sudo().browse(preferred_model_id).exists()
        if preferred and (preferred.task != task
                          or preferred.company_id.id != company.id or not preferred.enabled):
            preferred = self.env['dotbd.voip.speech.model']
        preferred_line = lines.filtered(lambda line: line.id == preferred.profile_id.id) if preferred else lines[:0]
        if preferred_line:
            lines = preferred_line + (lines - preferred_line)
        if not lines:
            candidates = self.sudo().search([
                ('company_id', '=', company.id), ('active', '=', True), ('api_key', '!=', False),
                ('provider', 'in', [provider for provider, tasks in TASKS.items() if task in tasks]),
                ('job_ids.code', '=', task),
            ])
            if provider_filter:
                candidates = candidates.filtered(lambda line: line.provider in provider_filter)
            if candidates.filtered(lambda line: line._models(task, include_resting=True)):
                return None
            raise UserError(_(
                'No eligible provider is configured for "%s". Check the API key, Used For job, enabled models, '
                'and provider-specific settings (Vapi needs both an assistant and phone number ID).',
                TASK_LABELS[task]))
        excluded = set(exclude_models or ())
        errors, limited, attempted_lines = [], 0, 0
        for line in lines:
            rest = None
            models = [model for model in line._models(task)
                      if (line.id, model) not in excluded]
            if not models:
                continue
            attempted_lines += 1
            if preferred and line.id == preferred.profile_id.id and preferred.name in models:
                models = [preferred.name] + [name for name in models if name != preferred.name]
            # A model that recently failed may recover, but try the other
            # enabled models first on the next call.
            failed_at = fields.Datetime.to_datetime(line.last_model_failure_at)
            if (line.last_failed_model in models and failed_at
                    and failed_at > fields.Datetime.now() - timedelta(minutes=10)
                    and len(models) > 1):
                models = [name for name in models if name != line.last_failed_model] + [line.last_failed_model]
            for model in models:
                try:
                    result = job(line, model)
                except AiLimitReached as limit:
                    # Retry as soon as the first model in this provider can be tried again.
                    model_rest = limit.retry_after or (QUOTA_REST if limit.exhausted else RATE_LIMIT_REST)
                    rest = min(rest or float('inf'), model_rest)
                    errors.append(f'{line.name} {model}: {limit}')
                    line._record_model_failure(model, 'quota' if limit.exhausted else 'rate_limit', model_rest)
                    continue
                except AiKeyRejected as rejected:
                    # Every model of this key would fail the same way: rest the
                    # whole line for an hour and tell the admin on its form.
                    errors.append(f'{line.name}: API key refused by the provider ({str(rejected)[:150]})')
                    line._set_status({'retry_after': fields.Datetime.now() + timedelta(hours=1),
                                      'last_error': _('API key refused by the provider: %s', str(rejected)[:180]),
                                      'last_failure_kind': 'provider_error',
                                      'last_model_failure_at': fields.Datetime.now()})
                    rest = None
                    break
                except UserError as error:
                    errors.append(f'{line.name} {model}: {error}')
                    line._record_model_failure(model, 'provider_error')
                    continue
                success_values = {'last_success': fields.Datetime.now(), 'last_error': False,
                                  'retry_after': False}
                if line.last_failed_model == model:
                    success_values.update(last_failed_model=False, last_failure_kind=False,
                                          last_model_failure_at=False)
                # Same path as the failure status: a failure of an earlier model was
                # committed on another cursor, and writing this row from the main
                # transaction afterwards fails with "could not serialize access".
                line._set_status(success_values)
                return line, model, result
            if rest:
                limited += 1
                line._set_status({'retry_after': fields.Datetime.now() + timedelta(seconds=rest),
                                  'last_error': _('Limit reached, resting')})
            elif errors:
                line._set_status({'last_error': errors[-1][:250]})
        if not attempted_lines or limited == attempted_lines:
            return None
        raise UserError(_('Every AI provider failed:\n%s', '\n'.join(errors[-6:])))

    @api.model
    def _post(self, url, headers, data, timeout=60, raw=False):
        """POST and return the JSON (or raw bytes); AiLimitReached on quota."""
        try:
            with urlopen(api_request(url, data=data, headers=headers, method='POST'), timeout=timeout) as response:
                body = response.read(32 * 1024 * 1024 + 1)
        except HTTPError as error:
            text = error.read(4096).decode('utf-8', errors='ignore')
            lower = text.lower()
            # Gemini 402 = prepaid credits used up; ElevenLabs reports a used-up
            # quota as 401 "quota_exceeded" (provider error docs).
            exhausted = error.code == 402 or any(mark in lower for mark in (
                'resource_exhausted', 'quota', 'insufficient_quota', 'credit limit', 'insufficient credits',
                'payment_required', 'credit balance'))
            # Temporary failures (Gemini/Groq docs: 408, 5xx, Groq 498 flex capacity):
            # rest that model briefly instead of retrying it first on every call.
            overloaded = (error.code in (408, 498, 500, 502, 503, 504, 529)
                          or 'overloaded' in lower or 'high demand' in lower)
            # A retired model (404) or one this account may not use (ElevenLabs
            # 403 model_access_denied) rests alone; the key's other models stay in use.
            if ((error.code == 404 and ('model' in lower or 'not_found' in lower))
                    or (error.code == 403 and 'model' in lower)):
                raise AiLimitReached(text[:200], retry_after=MODEL_GONE_REST) from error
            if error.code in (401, 403) and not exhausted:
                raise AiKeyRejected(text[:200]) from error
            if exhausted or overloaded or error.code == 429 or 'rate limit' in lower or 'rate_limit' in lower:
                retry = None
                header = error.headers.get('Retry-After') if error.headers else None
                try:
                    retry = int(float(header)) if header else None
                except (TypeError, ValueError):
                    retry = None
                if retry is None:
                    # Gemini puts the wait in the body: "retryDelay": "37s".
                    delay = re.search(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"', text)
                    retry = int(float(delay.group(1))) + 1 if delay else None
                # None lets the caller pick the long quota rest instead of
                # retrying an exhausted daily quota every few seconds.
                retry = max(10, min(86400, retry)) if retry is not None else None
                raise AiLimitReached(text[:200], retry_after=retry, exhausted=exhausted) from error
            try:
                data = json.loads(text)
                details = (data.get('error') or {}).get('message') if isinstance(data.get('error'), dict) \
                    else data.get('error') or data.get('message') or data.get('detail')
            except (TypeError, ValueError, AttributeError):
                details = False
            details = ' '.join(str(details or error.reason).split())[:300]
            raise UserError(_('HTTP %(status)s: %(details)s', status=error.code, details=details)) from error
        except TimeoutError as error:
            raise AiLimitReached(_('The provider did not answer in time.')) from error
        except URLError as error:
            if isinstance(getattr(error, 'reason', None), TimeoutError):
                raise AiLimitReached(_('The provider did not answer in time.')) from error
            raise UserError(_('Could not connect: %s', error)) from error
        if raw:
            return body
        try:
            return json.loads(body.decode('utf-8'))
        except ValueError as error:
            raise UserError(_('The provider sent an unreadable answer.')) from error

    def _count_characters(self, count):
        """Add to this month's character count atomically.

        The increment runs in SQL on its own cursor: a long cron transaction
        still sees its old snapshot of the row, so "old value + count" computed
        in Python would lose updates when several messages are generated.
        """
        self.ensure_one()
        now = fields.Datetime.now()
        year, month = (now.year + 1, 1) if now.month == 12 else (now.year, now.month + 1)
        query = """
            UPDATE dotbd_voip_speech_profile
               SET local_characters_used = CASE WHEN local_usage_reset_at IS NULL OR local_usage_reset_at <= %s
                                                THEN %s ELSE COALESCE(local_characters_used, 0) + %s END,
                   local_usage_reset_at = CASE WHEN local_usage_reset_at IS NULL OR local_usage_reset_at <= %s
                                               THEN %s ELSE local_usage_reset_at END
             WHERE id = %s"""
        params = [now, count, count, now, datetime(year, month, 1), self.id]
        if odoo.modules.module.current_test:
            self.env.cr.execute(query, params)
        else:
            try:
                with self.env.registry.cursor() as cr:
                    cr.execute("SET LOCAL lock_timeout = '3s'")
                    cr.execute(query, params)
            except psycopg2.errors.LockNotAvailable:
                self.env.cr.execute(query, params)
        self.invalidate_recordset(['local_characters_used', 'local_usage_reset_at'])
