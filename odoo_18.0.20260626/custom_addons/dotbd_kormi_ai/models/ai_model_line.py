# -*- coding: utf-8 -*-
"""AI model lines: several providers and models, tried in order.

An administrator adds lines (provider, key, model) and ticks what each line
is for: chat (answering), listen (voice → text), speak (text → voice) and
image. When a line is out — per-minute limit, daily quota, overloaded, a
timeout — it rests for a while and the next line with the same job answers.
When every line is out the assistant says so and stops.

"Add models from an API key" detects the provider from the key, reads the
key's own model list and adds the recommended models for each job, ordered
by answer quality, testing every chat model with a tool call first.
"""
import json
import logging
from datetime import timedelta

import requests

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from odoo.addons.dotbd_kormi_hr.models._access_setup import ensure_access_rules

_logger = logging.getLogger(__name__)

TIMEOUT = 60
USER_AGENT = 'KormiHR/1.1 (+https://www.dotbdsolutions.com)'

PROVIDERS = [
    ('gemini', 'Google Gemini'),
    ('groq', 'Groq'),
    ('openai', 'OpenAI'),
    ('anthropic', 'Anthropic (Claude)'),
    ('custom', 'Other OpenAI-compatible'),
]
BASE_URLS = {
    'gemini': 'https://generativelanguage.googleapis.com/v1beta/openai',
    'groq': 'https://api.groq.com/openai/v1',
    'openai': 'https://api.openai.com/v1',
    'anthropic': 'https://api.anthropic.com',
}

# What "Add models from an API key" adds, best answers first. A score orders
# lines across keys (lower = asked first); only models the key really lists
# are added. Checked against each provider's model list, 2026-09-25, and
# measured on the free tiers: Groq gpt-oss-120b answers HR questions well in
# 1–3 s; Gemini 3.6 Flash is as good but slow (10–30 s) with a small daily
# free quota, so it comes second; the Flash-Lite ones are quick backups.
RECOMMENDED = {
    'anthropic': [
        ('claude-sonnet-5', 10, {'chat', 'image'}),
        ('claude-haiku-4-5', 30, {'chat', 'image', 'quick'}),
    ],
    'openai': [
        ('gpt-5', 12, {'chat', 'image'}),
        ('gpt-5-mini', 22, {'chat', 'image', 'quick'}),
        ('gpt-4o-transcribe', 15, {'listen'}),
        ('gpt-4o-mini-transcribe', 25, {'listen'}),
        ('gpt-4o-mini-tts', 25, {'speak'}),
    ],
    'gemini': [
        ('gemini-3.6-flash', 26, {'chat', 'image', 'listen'}),
        ('gemini-3.5-flash-lite', 34, {'chat', 'quick', 'image'}),
        ('gemini-3.1-flash-lite', 36, {'chat', 'quick', 'image'}),
        ('gemini-3.8-flash-tts', 20, {'speak'}),
        ('gemini-3.1-flash-tts-preview', 30, {'speak'}),
    ],
    'groq': [
        ('openai/gpt-oss-120b', 18, {'chat'}),
        ('whisper-large-v3', 10, {'listen'}),
        ('whisper-large-v3-turbo', 18, {'listen'}),
        ('openai/gpt-oss-20b', 40, {'chat', 'quick'}),
    ],
}

CAPABILITIES = ('chat', 'quick', 'listen', 'speak', 'image')

AI_MODEL_ACCESS = [
    ('kormi.ai.model', 'kormi.ai.model admin', 'dotbd_kormi_hr.group_kormi_admin', 'crud', None),
    ('kormi.ai.setup', 'kormi.ai.setup admin', 'dotbd_kormi_hr.group_kormi_admin', 'crud', None),
]


def detect_provider(key):
    key = (key or '').strip()
    if key.startswith('gsk_'):
        return 'groq'
    if key.startswith('sk-ant-'):
        return 'anthropic'
    if key.startswith('sk-'):
        return 'openai'
    if key.startswith('AIza') or key.startswith('AQ.'):
        return 'gemini'
    return False


class ProviderError(Exception):
    """A provider answered with an error. `busy` means another line should
    try (limits, overload, timeouts); `rest` is how long this line rests."""

    def __init__(self, status, detail, busy=True, rest=60):
        super().__init__('provider answered %s: %s' % (status, detail))
        self.status = status
        self.detail = detail
        self.busy = busy
        self.rest = rest


def classify(status, detail):
    text = (detail or '').lower()
    if status == 429:
        daily = any(w in text for w in ('per day', 'daily', 'quota', 'credits', 'billing'))
        return ProviderError(status, detail, rest=3600 if daily else 60)
    if status in (500, 502, 503, 504, 529) or status is None:
        return ProviderError(status, detail, rest=30)
    if status in (401, 403):
        return ProviderError(status, 'The provider refused this API key. %s' % detail, rest=86400)
    if status == 404:
        return ProviderError(status, 'This model is not available to this key. %s' % detail,
                             rest=86400)
    # 400 and the like: this request, not this line — still let the next try.
    return ProviderError(status, detail, rest=0)


def post(url, headers, body=None, files=None, data=None, timeout=TIMEOUT):
    headers = dict(headers, **{'User-Agent': USER_AGENT})
    try:
        if files is not None:
            response = requests.post(url, headers=headers, files=files, data=data, timeout=timeout)
        else:
            response = requests.post(url, headers=headers, json=body, timeout=timeout)
    except requests.RequestException as exc:
        raise ProviderError(None, 'no answer: %s' % exc.__class__.__name__) from None
    if response.status_code >= 400:
        try:
            detail = response.json().get('error')
            if isinstance(detail, list):
                detail = detail[0].get('error', detail[0]) if detail else ''
            detail = detail.get('message') if isinstance(detail, dict) else detail
        except (ValueError, AttributeError):
            detail = response.text[:200]
        raise classify(response.status_code, str(detail)[:300])
    return response


class KormiAiModel(models.Model):
    _name = 'kormi.ai.model'
    _description = 'kormiDotHRM AI Model Line'
    _order = 'sequence, id'

    config_id = fields.Many2one('kormi.config', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10, help='Lower is asked first.')
    active = fields.Boolean(default=True)
    provider = fields.Selection(PROVIDERS, required=True, default='gemini')
    base_url = fields.Char(
        'API Base URL', help='Filled in for known providers. Other OpenAI-compatible '
                             'services: their base URL ending in /v1.')
    api_key = fields.Char('API Key', groups='dotbd_kormi_hr.group_kormi_admin', copy=False)
    model = fields.Char(required=True)
    for_chat = fields.Boolean('Chat', default=True, help='Answers questions.')
    for_listen = fields.Boolean('Listen', help='Turns speech into text (voice questions).')
    for_speak = fields.Boolean('Speak', help='Turns answers into speech.')
    for_image = fields.Boolean('Image', help='Can read images (receipts).')
    for_quick = fields.Boolean('Quick jobs', help='Short cheap jobs: daily insights, digests, '
                                                  'summaries. Tried before the chat lines.')
    resting_until = fields.Datetime(readonly=True, copy=False,
                                    help='Out of its limit until then; the next line answers.')
    last_error = fields.Char(readonly=True, copy=False)
    last_used = fields.Datetime(readonly=True, copy=False)
    status = fields.Char(compute='_compute_status')
    # For the list's row colours: view expressions can compare values but
    # not call string methods (Odoo 19's browser evaluator has no startswith).
    health = fields.Selection([('ready', 'Ready'), ('resting', 'Resting'), ('error', 'Error'),
                               ('off', 'Off')], compute='_compute_status')

    def _register_hook(self):
        super()._register_hook()
        ensure_access_rules(self.env, AI_MODEL_ACCESS)

    @api.depends('resting_until', 'last_error', 'active')
    def _compute_status(self):
        now = fields.Datetime.now()
        for line in self:
            if not line.active:
                line.status, line.health = 'Off', 'off'
            elif line.resting_until and line.resting_until > now:
                line.status = 'Resting until %s UTC' % line.resting_until.strftime('%H:%M')
                line.health = 'resting'
            elif line.last_error:
                line.status = 'Last error: %s' % line.last_error[:60]
                line.health = 'error'
            else:
                line.status, line.health = 'Ready', 'ready'

    @api.onchange('provider')
    def _onchange_provider(self):
        for line in self:
            line.base_url = BASE_URLS.get(line.provider) or line.base_url

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('base_url') and vals.get('provider') in BASE_URLS:
                vals['base_url'] = BASE_URLS[vals['provider']]
        return super().create(vals_list)

    # ── routing ─────────────────────────────────────────────────────────────
    def _url(self, path):
        self.ensure_one()
        base = (self.base_url or BASE_URLS.get(self.provider) or '').rstrip('/')
        return base + path

    def _key(self):
        return self.sudo().api_key or ''

    def _style(self):
        return 'anthropic' if self.provider == 'anthropic' else 'openai'

    def _rest(self, exc):
        self.ensure_one()
        vals = {'last_error': str(exc.detail or exc)[:250]}
        if exc.rest:
            vals['resting_until'] = fields.Datetime.now() + timedelta(seconds=exc.rest)
        # Same transaction: every provider failure is caught, so the request
        # ends normally and commits this mark with it.
        self.sudo().write(vals)

    def _ok(self):
        self.ensure_one()
        self.sudo().write({'last_used': fields.Datetime.now(), 'last_error': False,
                           'resting_until': False})

    @api.model
    def _ready(self, config, capability):
        now = fields.Datetime.now()
        lines = self.sudo().search([('config_id', '=', config.id), ('active', '=', True),
                                    ('for_' + capability, '=', True)])
        return lines.filtered(lambda l: l._key() and not (l.resting_until and l.resting_until > now))

    # ── actions ─────────────────────────────────────────────────────────────
    def action_test(self):
        """Ask the line one question that needs a tool, as a real question would."""
        self.ensure_one()
        ok, message = self._probe()
        self._ok() if ok else None
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'title': _('AI model test'), 'message': message,
            'type': 'success' if ok else 'warning', 'sticky': False}}

    def action_wake(self):
        self.sudo().write({'resting_until': False, 'last_error': False})

    def _probe(self):
        """(ok, message) — for chat lines a tool call, others a model check."""
        self.ensure_one()
        if not self.for_chat:
            return True, _('%s is set for voice/image; nothing to test here.') % self.model
        tool = {'name': 'count_on_leave', 'description': 'Number of employees on leave on a date',
                'schema': {'type': 'object', 'properties': {'date': {'type': 'string'}},
                           'required': ['date']}}
        question = 'How many employees are on leave on 2026-09-25? Use the tool.'
        try:
            if self._style() == 'anthropic':
                response = post(self._url('/v1/messages'), {
                    'x-api-key': self._key(), 'anthropic-version': '2023-06-01'}, {
                    'model': self.model, 'max_tokens': 200,
                    'tools': [{'name': tool['name'], 'description': tool['description'],
                               'input_schema': tool['schema']}],
                    'messages': [{'role': 'user', 'content': question}]}).json()
                called = any(b.get('type') == 'tool_use' for b in response.get('content') or [])
            else:
                response = post(self._url('/chat/completions'), {
                    'Authorization': 'Bearer %s' % self._key()}, {
                    'model': self.model,
                    'tools': [{'type': 'function', 'function': {
                        'name': tool['name'], 'description': tool['description'],
                        'parameters': tool['schema']}}],
                    'messages': [{'role': 'user', 'content': question}]}).json()
                message = ((response.get('choices') or [{}])[0]).get('message') or {}
                called = bool(message.get('tool_calls'))
        except ProviderError as exc:
            if exc.status in (503, 529, None):
                return True, _('%s is busy right now (%s) — kept, it will be retried.') % (
                    self.model, exc.status or 'no answer')
            return False, str(exc.detail or exc)[:250]
        if not called:
            return False, _('%s answered but did not call the HR tools; it cannot answer '
                            'HR questions reliably.') % self.model
        return True, _('%s answered with a tool call. It works.') % self.model


class KormiConfigAiLines(models.Model):
    _inherit = 'kormi.config'

    ai_model_ids = fields.One2many('kormi.ai.model', 'config_id', string='AI Models',
                                   context={'active_test': False})

    def action_ai_setup(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'kormi.ai.setup',
                'view_mode': 'form', 'target': 'new',
                'context': {'default_config_id': self.id}}

    def _ai_legacy_line(self):
        """Older versions had one provider/key/model on the settings; keep it
        working as the first line."""
        self.ensure_one()
        cfg = self.sudo()
        if cfg.ai_model_ids.with_context(active_test=False) or not cfg.ai_api_key:
            return
        provider = 'anthropic' if cfg.ai_provider == 'anthropic' else (
            detect_provider(cfg.ai_api_key) or 'custom')
        if provider == 'anthropic' and cfg.ai_provider != 'anthropic':
            provider = 'custom'
        self.env['kormi.ai.model'].sudo().create({
            'config_id': cfg.id, 'sequence': 1, 'provider': provider,
            'base_url': cfg.ai_base_url or BASE_URLS.get(provider),
            'api_key': cfg.ai_api_key, 'model': cfg._ai_model(), 'for_chat': True})


class KormiAiSetup(models.TransientModel):
    _name = 'kormi.ai.setup'
    _description = 'Add AI models from an API key'

    config_id = fields.Many2one('kormi.config', required=True)
    api_key = fields.Char('API Key', required=True)
    provider = fields.Selection(PROVIDERS, compute='_compute_provider', store=True,
                                readonly=False)
    base_url = fields.Char('Base URL', help='Only for "Other OpenAI-compatible".')
    # Two providers at once (say Groq for speed and Gemini for images): when
    # one is out, the other answers.
    api_key_2 = fields.Char('Second API Key',
                            help='Optional: a key from another provider, added the same way.')
    result = fields.Text(readonly=True)

    @api.depends('api_key')
    def _compute_provider(self):
        for wizard in self:
            wizard.provider = detect_provider(wizard.api_key) or wizard.provider or False

    def _available(self, key=None, provider=None, base_url=None):
        """Model ids the key may use, from the provider itself."""
        self.ensure_one()
        key = (key or self.api_key).strip()
        provider = provider or self.provider
        base_url = base_url if key != self.api_key.strip() else self.base_url
        if provider == 'anthropic':
            headers = {'x-api-key': key, 'anthropic-version': '2023-06-01',
                       'User-Agent': USER_AGENT}
            url = 'https://api.anthropic.com/v1/models?limit=100'
        else:
            headers = {'Authorization': 'Bearer %s' % key, 'User-Agent': USER_AGENT}
            url = (base_url or BASE_URLS.get(provider) or '').rstrip('/') + '/models'
        try:
            response = requests.get(url, headers=headers, timeout=30)
        except requests.RequestException as exc:
            raise UserError(_('Could not reach the provider: %s') % exc.__class__.__name__)
        if response.status_code >= 400:
            raise UserError(_('The provider refused this key (%s): %s') % (
                response.status_code, response.text[:200]))
        return {str(m.get('id', '')).replace('models/', '') for m in response.json().get('data', [])}

    def action_add(self):
        self.ensure_one()
        if not self.provider:
            raise UserError(_('Could not tell the provider from this key. Choose it.'))
        if self.provider == 'custom':
            raise UserError(_('For other providers add the line by hand: base URL, key, model.'))
        report = self._add_models(self.api_key.strip(), self.provider)
        second = (self.api_key_2 or '').strip()
        if second:
            provider = detect_provider(second)
            report.append('')
            if not provider or provider == 'custom':
                report.append(_('Second key: could not tell its provider — add it on its own '
                                'and choose the provider.'))
            else:
                try:
                    report += self._add_models(second, provider)
                except UserError as exc:
                    report.append(_('Second key (%s): %s') % (provider, exc.args[0]))
        if not any(r.startswith('✓') for r in report):
            report.append(_('Nothing was added.'))
        elif not self.config_id.ai_enabled:
            # Keys in, models tested: the assistant is ready to use.
            self.config_id.sudo().ai_enabled = True
            report.append(_('The AI assistant is now switched on.'))
        self.result = '\n'.join(report)
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
                'view_mode': 'form', 'target': 'new'}

    def _add_models(self, key, provider):
        """Add [provider]'s recommended models for [key]; one report line each."""
        available = self._available(key, provider)
        Line = self.env['kormi.ai.model'].sudo()
        existing = Line.with_context(active_test=False).search([('config_id', '=', self.config_id.id)])
        have = {(l.provider, l.model, l._key()) for l in existing}
        wanted = RECOMMENDED.get(provider) or []
        report = ['%s:' % dict(PROVIDERS).get(provider, provider)]
        for model, score, caps in wanted:
            if model not in available:
                report.append('–  %s: not offered to this key' % model)
                continue
            if (provider, model, key) in have:
                report.append('=  %s: already added' % model)
                continue
            line = Line.create({
                'config_id': self.config_id.id, 'sequence': score, 'provider': provider,
                'api_key': key, 'model': model,
                **{'for_' + cap: cap in caps for cap in CAPABILITIES}})
            ok, message = line._probe()
            if not ok:
                line.unlink()
                report.append('✗  %s: %s' % (model, message))
                continue
            report.append('✓  %s — %s' % (model, ', '.join(sorted(caps))))
        return report
