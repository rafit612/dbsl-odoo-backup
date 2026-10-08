# -*- coding: utf-8 -*-
"""The assistant: one question in, one answer out, tools in between.

Questions go to the first ready "Chat" model line; when it is out (limit,
overload, timeout) the next line answers, and when every line is out the
person is told so. Voice uses the "Listen" and "Speak" lines the same way.

Two wire formats cover the providers people use:

* Anthropic Messages API (Claude) — ``tool_use`` / ``tool_result`` blocks;
* OpenAI chat completions — ``tool_calls`` / ``role: tool``; OpenAI itself,
  Google Gemini's OpenAI endpoint and Zhipu GLM all speak it.

The model never sees Odoo directly: it can only ask for the tools in
ai_tools.py, which read with the asking person's own rights.
"""
import json
import logging
import time as systime

import base64
import io
import re
import wave
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

from .ai_model_line import ProviderError, post
from .ai_memory import gist
from .ai_tools import LABELS, tools_for

_logger = logging.getLogger(__name__)

MAX_ROUNDS = 6
TIMEOUT = 60

SYSTEM = """You are the HR assistant inside kormiDotHRM, an HR app on Odoo.

Scope — strictly this app and this company:
* Answer only about this company's HR and the kormiDotHRM app: attendance,
  lateness, working hours, overtime, time off and balances, payroll, expenses,
  approvals, employees, departments, headcount, KPIs, reports, and the
  company's own policies and documents.
* Take every fact from the tools or the company documents below. If the
  person states numbers or facts themselves, do not repeat them as if they
  came from the app — check them with the tools first. Never use
  general knowledge, the internet or guesses — not for numbers, names, dates,
  laws or policies. If the tools and documents do not have it, say you do not
  have that information in the app.
* For anything else (general knowledge, coding, news, personal advice, other
  companies) reply in one sentence that you only help with this company's HR
  here.
* Tools return only what this person's Odoo account may see. If a tool says
  "No access", tell them plainly their account cannot see that; never suggest
  the data covers the whole company unless the tool says so.
* When you use a company document, name it in square brackets, e.g.
  [Leave Policy 2026].

* To change anything in Odoo (create, add, approve, refuse, generate, check in,
  call…) call the matching propose_* tool — never claim something is done.
  If the reply lists missing details or choices, ask the person (one short
  question, e.g. which of the matching emails or schedules) and call the tool
  again with its action_id. When it is ready, show the key details and tell
  them to press Confirm on the card. Missing optional details (job position,
  emergency contact…) may be added later: say so and let them decide.
* Attached files arrive as text in the message with their file_id; pass the
  file_ids to the propose tool that should keep them.
* Call the remember tool only when the person explicitly asks you to remember
  something about themselves or how they like answers. Never store data about
  other people, money or salaries there.

Reply in the language of the person's latest message (English when unsure), even when
names, documents or data are in another language. Be short: lead with the answer, then a
compact list or table (Markdown) when there are several rows. Dates as
"24 Sep 2026", money with 2 decimals, hours with 1 decimal.{rules}{skills}{documents}{voice}

Today is {today}. The person asking is {name} ({role}), company {company}.{memories}{context}"""

# Whisper names the language it heard; the app's phone voice needs a code.
WHISPER_LANGUAGES = {
    'english': 'en', 'bengali': 'bn', 'bangla': 'bn', 'hindi': 'hi', 'urdu': 'ur',
    'arabic': 'ar', 'chinese': 'zh', 'mandarin': 'zh', 'spanish': 'es', 'french': 'fr',
    'german': 'de', 'japanese': 'ja', 'korean': 'ko', 'russian': 'ru', 'portuguese': 'pt',
    'indonesian': 'id', 'malay': 'ms', 'tamil': 'ta', 'telugu': 'te', 'nepali': 'ne',
    'turkish': 'tr', 'italian': 'it', 'thai': 'th', 'vietnamese': 'vi', 'persian': 'fa',
    'tagalog': 'tl', 'filipino': 'tl', 'punjabi': 'pa', 'marathi': 'mr', 'gujarati': 'gu',
    'sinhala': 'si', 'burmese': 'my', 'dutch': 'nl', 'polish': 'pl', 'ukrainian': 'uk',
    'swahili': 'sw', 'kannada': 'kn', 'malayalam': 'ml',
}

VOICE_STYLE = """

The person is talking by voice and will hear your reply: answer in one to
three short spoken sentences, no tables, no Markdown, no lists; round
numbers the way people say them."""

class AiRefused(UserError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class KormiAiAgent(models.AbstractModel):
    _name = 'kormi.ai.agent'
    _description = 'kormiDotHRM AI Assistant'

    # ── Who may ask ─────────────────────────────────────────────────────────

    @api.model
    def _config(self):
        return self.env['kormi.config'].sudo().get_singleton()

    @api.model
    def _role(self, user):
        if user.has_group('dotbd_kormi_hr.group_kormi_admin'):
            return 'kormiDotHRM administrator'
        if user.has_group('hr.group_hr_user') or user.has_group('dotbd_kormi_hr.group_kormi_officer'):
            return 'HR officer'
        if user._is_internal():
            if self.env['hr.employee'].sudo().search_count([('parent_id.user_id', '=', user.id)]):
                return 'manager'
            return None
        grant = self.env['kormi.access.grant'].sudo()._resolve_for_user(user.id)
        return 'manager' if grant and grant.is_manager else None

    @api.model
    def check(self, user=None):
        """The person's role, or AiRefused with a code the app explains."""
        user = user or self.env.user
        cfg = self._config()
        if not cfg.ai_enabled:
            raise AiRefused('ai_disabled', 'The AI assistant is turned off for this company.')
        cfg._ai_legacy_line()
        if not cfg.sudo().ai_model_ids.filtered(lambda l: l.active and l.for_chat and l._key()):
            raise AiRefused('ai_not_configured',
                            'The AI assistant is not set up yet. Ask your administrator '
                            'to add an API key in kormiDotHRM settings.')
        role = self._role(user)
        if not role or (cfg.ai_audience == 'hr' and role == 'manager'):
            raise AiRefused('ai_not_allowed', 'The AI assistant is for HR and managers.')
        return role

    @api.model
    def status(self):
        try:
            role = self.check()
            lines = self._config().sudo().ai_model_ids.filtered(lambda l: l.active and l._key())
            return {'available': True, 'role': role,
                    # Voice: server listening/speaking lines, else the phone's own.
                    'voice_in': bool(lines.filtered('for_listen')),
                    'voice_out': bool(lines.filtered('for_speak'))}
        except AiRefused as exc:
            return {'available': False, 'code': exc.code, 'message': str(exc.args[0])}

    # ── Asking ──────────────────────────────────────────────────────────────

    def _system(self, user, role, voice=False):
        Knowledge = self.env['kormi.ai.knowledge']

        def block(title, items):
            if not items:
                return ''
            return '\n\n%s:\n%s' % (title, '\n'.join(
                '- %s: %s' % (k.name, ' '.join((k._text() or '').split())[:1500]) for k in items))

        memories = self.env['kormi.ai.memory']._for(user)
        docs = Knowledge._visible(role, ['policy', 'reference'])
        documents = ('\n\nCompany documents you can search with search_company_documents: %s.'
                     % ', '.join('"%s"' % d.name for d in docs)) if docs else ''
        return SYSTEM.format(
            today=fields.Date.today().strftime('%d %b %Y'), name=user.name, role=role,
            company=self.env.company.name, voice=VOICE_STYLE if voice else '',
            rules=block('Company rules — always follow them, they override the rest',
                        Knowledge._visible(role, ['rule'])),
            skills=block('Skills — how to handle these requests',
                         Knowledge._visible(role, ['skill'])),
            documents=documents,
            memories=('\n\nThe person asked you to remember: %s.' % '; '.join(memories))
            if memories else '',
            context=self._company_context(user))

    def _company_context(self, user):
        """A few lines about the company the person may see, computed once a
        day per person, so the assistant need not look them up every time."""
        Cache = self.env['kormi.ai.cache']
        key = Cache._key('company_context', fields.Date.today())
        cached = Cache._get(user, key)
        if cached is not None:
            return cached
        env = self.env
        parts = []
        try:
            Public = env['hr.employee.public'] if 'hr.employee.public' in env else env['hr.employee']
            if user._is_internal():
                people = Public.search([('company_id', 'in', env.companies.ids)])
                by_dept = {}
                for e in people:
                    by_dept[e.department_id.name or 'No department'] = \
                        by_dept.get(e.department_id.name or 'No department', 0) + 1
                parts.append('%d employees you may see; departments: %s' % (
                    len(people), ', '.join('%s %d' % kv for kv in sorted(by_dept.items()))))
            calendar = env.company.sudo().resource_calendar_id
            if calendar:
                parts.append('working hours: %s' % calendar.name)
            if 'resource.calendar.leaves' in env:
                today = fields.Date.today()
                holidays = env['resource.calendar.leaves'].sudo().search([
                    ('resource_id', '=', False), ('company_id', 'in', [False, env.company.id]),
                    ('date_from', '>=', today), ('date_from', '<=', today + timedelta(days=45))],
                    order='date_from', limit=6)
                if holidays:
                    parts.append('coming holidays: %s' % ', '.join(
                        '%s %s' % (h.name, h.date_from.strftime('%d %b')) for h in holidays))
        except Exception:  # context is a convenience; never block a question
            _logger.info('kormi ai: no company context', exc_info=True)
        text = ('\nCompany at a glance (%s): %s.' % (env.company.name, '; '.join(parts))) \
            if parts else ''
        return Cache._put(user, key, text, 6 * 3600)

    # ── Budgets ─────────────────────────────────────────────────────────────

    def _budget(self, user):
        """AiRefused('ai_budget') when this person's daily or the company's
        monthly token budget is used up (0 = no limit)."""
        cfg = self._config()
        Log = self.env['kormi.ai.log'].sudo()
        if cfg.ai_user_daily_tokens:
            if Log._tokens_since(fields.Datetime.now() - timedelta(days=1), user) >= cfg.ai_user_daily_tokens:
                raise AiRefused('ai_budget', 'You have used your AI allowance for today.')
        if cfg.ai_monthly_tokens:
            start = fields.Datetime.now().replace(day=1, hour=0, minute=0, second=0)
            if Log._tokens_since(start) >= cfg.ai_monthly_tokens:
                raise AiRefused('ai_budget', "The company's AI allowance for this month is used up.")

    # ── Asking ──────────────────────────────────────────────────────────────

    @api.model
    def ask(self, question, history=None, voice=False, conversation_id=None, files=None):
        """{'answer', 'tools_used', 'references', 'model', 'conversation_id'}
        or AiRefused. With a conversation the server keeps the history; the
        client's `history` is only used without one (older apps)."""
        user = self.env.user
        role = self.check(user)
        question = (question or '').strip()[:2000]
        if not question and not files:
            raise AiRefused('empty', 'Ask a question.')
        cfg = self._config()
        Log = self.env['kormi.ai.log'].sudo()
        if cfg.ai_hourly_limit and Log._asked_last_hour(user) >= cfg.ai_hourly_limit:
            raise AiRefused('rate_limited',
                            'You have asked %d questions in the last hour. Try again later.'
                            % cfg.ai_hourly_limit)
        self._budget(user)
        Conversation = self.env['kormi.ai.conversation'].sudo()
        conversation = Conversation.browse(int(conversation_id or 0)).exists()
        if conversation and conversation.user_id != user:
            conversation = Conversation.browse()
        if conversation:
            turns = conversation._history()
        else:
            turns = []
            for h in (history or [])[-10:]:
                if isinstance(h, dict) and h.get('role') in ('user', 'assistant') and h.get('text'):
                    turns.append({'role': h['role'], 'text': gist(str(h['text']), 600)})
        standalone = not turns

        # The same one-off question from the same person, minutes apart:
        # answer once (documents change rarely, so a day for policy answers).
        Cache = self.env['kormi.ai.cache']
        cache_key = Cache._key('ask', question.lower(), voice, fields.Date.today())
        cached = Cache._get(user, cache_key) if standalone else None
        if not conversation:
            conversation = Conversation.create({'user_id': user.id})
        if files:
            # Files come as text the model can read (and are kept, so the
            # record created from them can have them attached).
            question = (question or 'Here are the files.') + self._read_files(files, conversation)
            cached = None
        if cached:
            conversation._add('user', question)
            conversation._add('assistant', cached['answer'], cached.get('references'))
            return dict(cached, conversation_id=conversation.id, cached=True)

        system = self._system(user, role, voice)
        turns.append({'role': 'user', 'text': question})
        # Only the tools this question needs (fewer tokens every round).
        wanted = tools_for(' '.join(t['text'] for t in turns[-3:] if t['role'] == 'user'))
        if files and wanted is not None:
            wanted = sorted(set(wanted) | {'propose_employee', 'propose_expense'})

        started = systime.monotonic()
        log_vals = {'user_id': user.id, 'question': question,
                    'channel': 'voice' if voice else 'text'}
        tried, statuses = [], []
        tools = self.env['kormi.ai.tools'].with_context(
            kormi_ai_role=role, kormi_ai_tools=wanted, kormi_ai_conversation=conversation.id)
        for line in self.env['kormi.ai.model']._ready(cfg, 'chat'):
            used, refs, usage = [], [], {'in': 0, 'out': 0}
            call = self._anthropic if line._style() == 'anthropic' else self._openai
            try:
                answer = call(line, system, turns, used, usage, refs, tools)
            except AiRefused:
                raise
            except Exception as exc:
                if not isinstance(exc, ProviderError):
                    # Unexpected: keep the traceback, but let the next line try.
                    _logger.warning('kormi ai: %s %s failed', line.provider, line.model,
                                    exc_info=True)
                    exc = ProviderError(None, str(exc)[:200], rest=30)
                _logger.info('kormi ai: %s %s is out (%s), trying the next line',
                             line.provider, line.model, exc.status)
                line._rest(exc)
                tried.append('%s %s: %s %s' % (line.provider, line.model,
                                               exc.status or 'no answer', exc.detail or ''))
                statuses.append(exc.status)
                continue
            line._ok()
            Log.create(dict(log_vals, answer=answer, tools_used=', '.join(used),
                            provider=line.provider, model=line.model,
                            references=', '.join(r['title'] for r in refs),
                            input_tokens=usage['in'], output_tokens=usage['out'],
                            duration_ms=int((systime.monotonic() - started) * 1000)))
            conversation._add('user', question)
            conversation._add('assistant', answer, refs)
            action_ids = [r['id'] for r in refs if r.get('kind') == 'action']
            refs = [r for r in refs if r.get('kind') != 'action']
            actions = self.env['kormi.ai.action'].sudo().browse(sorted(set(action_ids))).exists()
            result = {'answer': answer, 'tools_used': used, 'references': refs,
                      'model': line.model, 'actions': [a._card() for a in actions]}
            acted = any(u.startswith('propose_') for u in used)
            if standalone and 'remember' not in used and not action_ids and not acted:
                docs_only = refs and all(r['kind'] == 'document' for r in refs)
                Cache._put(user, cache_key, result, 86400 if docs_only else 600)
            return dict(result, conversation_id=conversation.id)
        Log.create(dict(log_vals, state='failed', error=('; '.join(tried) or 'no line ready')[:250],
                        duration_ms=int((systime.monotonic() - started) * 1000)))
        self._refuse_all_out(statuses)

    def _read_files(self, files, conversation):
        """Attached files → text in the message, each with its file_id."""
        import zipfile
        from .ai_knowledge import _pdf_text
        out = []
        for item in (files or [])[:4]:
            try:
                raw = base64.b64decode(item.get('data') or '')
            except Exception:
                continue
            if not raw or len(raw) > 10 * 1024 * 1024:
                continue
            name = (item.get('name') or 'file')[:120]
            mime = item.get('mimetype') or ''
            attachment = self.env['ir.attachment'].sudo().create({
                'name': name, 'raw': raw, 'mimetype': mime or None,
                'res_model': 'kormi.ai.conversation', 'res_id': conversation.id})
            text = ''
            try:
                if raw[:4] == b'%PDF' or mime.endswith('pdf'):
                    text = _pdf_text(raw)
                elif mime.startswith('image/'):
                    text = self.complete(
                        'You read documents in images for an HR system.',
                        'Write out every piece of information in this image (ID card, CV, '
                        'certificate, receipt, form…) as lines "Field: value", in its own '
                        'language. Nothing else.', 'file',
                        image=(base64.b64encode(raw).decode(), mime))
                elif name.lower().endswith('.docx'):
                    with zipfile.ZipFile(io.BytesIO(raw)) as z:
                        xml = z.read('word/document.xml').decode('utf-8', errors='ignore')
                    text = re.sub(r'<[^>]+>', ' ', xml.replace('</w:p>', '\n'))
                elif mime.startswith('text') or name.lower().endswith(('.txt', '.csv')):
                    text = raw.decode('utf-8', errors='ignore')
            except AiRefused:
                text = '(could not be read now)'
            except Exception:
                _logger.info('kormi ai: could not read %s', name, exc_info=True)
                text = '(could not be read)'
            text = re.sub(r'[ \t]+', ' ', text or '').strip()[:6000]
            out.append('\n\n[Attached file_id=%d: %s]\n%s' % (attachment.id, name, text or '(empty)'))
        return ''.join(out)

    def _refuse_all_out(self, statuses):
        if statuses and all(st in (401, 403) for st in statuses):
            # Waiting will not help: only an administrator can fix a key.
            raise AiRefused('ai_key_invalid',
                            'The AI provider refused the API key. Ask your administrator '
                            'to check it in kormiDotHRM settings.')
        raise AiRefused('ai_all_busy',
                        'Every AI model is at its limit right now, so the assistant has '
                        'stopped. Please try again later, or ask your administrator to add '
                        'another model.')

    # ── One call, no tools: the AI features (insights, digests, receipts…) ──

    @api.model
    def complete(self, system, prompt, feature, image=None, want_json=False, max_tokens=2048):
        """One answer for a feature. Quick lines first (they are cheaper),
        then the chat lines; image questions go to the Image lines. Raises
        AiRefused when nothing can answer — the app then hides the feature."""
        user = self.env.user
        cfg = self._config()
        if not cfg.ai_enabled:
            raise AiRefused('ai_disabled', 'AI is off.')
        self._budget(user)
        Line = self.env['kormi.ai.model']
        if image:
            lines = Line._ready(cfg, 'image')
        else:
            lines = Line._ready(cfg, 'quick') | Line._ready(cfg, 'chat')
        started = systime.monotonic()
        Log = self.env['kormi.ai.log'].sudo()
        statuses = []
        for line in lines:
            try:
                text, usage = self._one_shot(line, system, prompt, image, want_json, max_tokens)
            except Exception as exc:
                if not isinstance(exc, ProviderError):
                    _logger.warning('kormi ai: %s %s failed', line.provider, line.model,
                                    exc_info=True)
                    exc = ProviderError(None, str(exc)[:200], rest=30)
                line._rest(exc)
                statuses.append(exc.status)
                continue
            line._ok()
            Log.create({'user_id': user.id, 'question': '[%s] %s' % (feature, gist(prompt, 180)),
                        'answer': text, 'channel': 'feature', 'feature': feature,
                        'provider': line.provider, 'model': line.model,
                        'input_tokens': usage[0], 'output_tokens': usage[1],
                        'duration_ms': int((systime.monotonic() - started) * 1000)})
            if not want_json:
                return text.strip()
            try:
                return _json(text)
            except ValueError:
                statuses.append(None)
                continue                       # a model that ignored the format: next line
        self._refuse_all_out(statuses)

    def _one_shot(self, line, system, prompt, image, want_json, max_tokens):
        if line._style() == 'anthropic':
            content = [{'type': 'text', 'text': prompt}]
            if image:
                content.insert(0, {'type': 'image', 'source': {
                    'type': 'base64', 'media_type': image[1], 'data': image[0]}})
            response = self._post(line._url('/v1/messages'), {
                'x-api-key': line._key(), 'anthropic-version': '2023-06-01',
                'content-type': 'application/json'}, {
                'model': line.model, 'max_tokens': max_tokens, 'system': system,
                'messages': [{'role': 'user', 'content': content}]})
            text = '\n'.join(b.get('text', '') for b in response.get('content') or []
                             if b.get('type') == 'text')
            u = response.get('usage') or {}
            return text, (u.get('input_tokens', 0), u.get('output_tokens', 0))
        content = prompt
        if image:
            content = [{'type': 'text', 'text': prompt}, {'type': 'image_url', 'image_url': {
                'url': 'data:%s;base64,%s' % (image[1], image[0])}}]
        # Thinking models (Gemini 3.x) spend part of max_tokens on thinking;
        # a tight cap cut a receipt's JSON off mid-number. Never below 2048.
        body = {'model': line.model, 'max_tokens': max(max_tokens, 2048), 'messages': [
            {'role': 'system', 'content': system}, {'role': 'user', 'content': content}]}
        if want_json and line.provider in ('openai', 'groq', 'gemini'):
            body['response_format'] = {'type': 'json_object'}
        response = self._post(line._url('/chat/completions'),
                              {'Authorization': 'Bearer %s' % line._key(),
                               'Content-Type': 'application/json'}, body)
        message = ((response.get('choices') or [{}])[0]).get('message') or {}
        u = response.get('usage') or {}
        return message.get('content') or '', (u.get('prompt_tokens', 0), u.get('completion_tokens', 0))

    def _tool(self, tools, name, args, used, refs):
        used.append(name)
        result = tools.run(name, args)
        if (name or '').startswith('propose_') and isinstance(result, dict) and result.get('action_id'):
            refs.append({'kind': 'action', 'id': result['action_id'], 'title': name})
        elif name == 'search_company_documents':
            for doc in (result or {}).get('documents') or []:
                ref = {'kind': 'document', 'id': doc['document_id'], 'title': doc['title']}
                if ref not in refs:
                    refs.append(ref)
        elif isinstance(result, dict) and 'error' not in result:
            period = ' '.join(str(args[k]) for k in ('date_from', 'date_to', 'date', 'month')
                              if args.get(k))
            ref = {'kind': 'data', 'tool': name,
                   'title': (LABELS.get(name, name) + (' · ' + period if period else ''))}
            if ref not in refs:
                refs.append(ref)
        return _compact_json(result)

    # ── Anthropic ───────────────────────────────────────────────────────────

    def _anthropic(self, line, system, turns, used, usage, refs, tools):
        specs = [{'name': t['name'], 'description': t['description'], 'input_schema': t['schema']}
                 for t in tools.specs(tools.env.context.get('kormi_ai_tools'))]
        messages = [{'role': t['role'], 'content': t['text']} for t in turns]
        headers = {'x-api-key': line._key(), 'anthropic-version': '2023-06-01',
                   'content-type': 'application/json'}
        url = line._url('/v1/messages')
        for _round in range(MAX_ROUNDS):
            response = self._post(url, headers, {
                'model': line.model, 'max_tokens': 2048, 'system': system,
                'tools': specs, 'messages': messages})
            usage['in'] += (response.get('usage') or {}).get('input_tokens', 0)
            usage['out'] += (response.get('usage') or {}).get('output_tokens', 0)
            blocks = response.get('content') or []
            calls = [b for b in blocks if b.get('type') == 'tool_use']
            if response.get('stop_reason') != 'tool_use' or not calls:
                return '\n'.join(b.get('text', '') for b in blocks if b.get('type') == 'text').strip()
            messages.append({'role': 'assistant', 'content': blocks})
            messages.append({'role': 'user', 'content': [
                {'type': 'tool_result', 'tool_use_id': c['id'],
                 'content': self._tool(tools, c['name'], c.get('input') or {}, used, refs)}
                for c in calls]})
        return 'That needed too many steps. Please ask a narrower question.'

    # ── OpenAI-compatible (OpenAI, Gemini, Groq, GLM…) ──────────────────────

    def _openai(self, line, system, turns, used, usage, refs, tools):
        specs = [{'type': 'function', 'function': {
            'name': t['name'], 'description': t['description'], 'parameters': t['schema']}}
            for t in tools.specs(tools.env.context.get('kormi_ai_tools'))]
        messages = [{'role': 'system', 'content': system}] + [
            {'role': t['role'], 'content': t['text']} for t in turns]
        headers = {'Authorization': 'Bearer %s' % line._key(), 'Content-Type': 'application/json'}
        url = line._url('/chat/completions')
        for _round in range(MAX_ROUNDS):
            response = self._post(url, headers, {
                'model': line.model, 'messages': messages, 'tools': specs,
                'tool_choice': 'auto'})
            usage['in'] += (response.get('usage') or {}).get('prompt_tokens', 0)
            usage['out'] += (response.get('usage') or {}).get('completion_tokens', 0)
            message = ((response.get('choices') or [{}])[0]).get('message') or {}
            calls = message.get('tool_calls') or []
            if not calls:
                return (message.get('content') or '').strip()
            messages.append({'role': 'assistant', 'content': message.get('content') or '',
                             'tool_calls': calls})
            for c in calls:
                fn = c.get('function') or {}
                try:
                    args = json.loads(fn.get('arguments') or '{}')
                except ValueError:
                    args = {}
                messages.append({'role': 'tool', 'tool_call_id': c.get('id'),
                                 'content': self._tool(tools, fn.get('name'), args, used, refs)})
        return 'That needed too many steps. Please ask a narrower question.'

    def _post(self, url, headers, body):
        return post(url, headers, body).json()

    # ── Voice ───────────────────────────────────────────────────────────────

    def _each(self, capability, fn, busy_message):
        """Run fn(line) on each ready line for a job until one answers."""
        cfg = self._config()
        for line in self.env['kormi.ai.model']._ready(cfg, capability):
            try:
                result = fn(line)
            except ProviderError as exc:
                line._rest(exc)
                continue
            line._ok()
            return result
        raise AiRefused('ai_all_busy', busy_message)

    @api.model
    def transcribe(self, audio, fmt='wav', language=None):
        """Speech to text with the "Listen" lines (text only)."""
        return self.listen(audio, fmt, language)['text']

    @api.model
    def listen(self, audio, fmt='wav', language=None):
        """{'text', 'language'}: any language, detected by itself unless the
        person picked one ('auto' or empty = detect). The detected language
        is what the answer is spoken in."""
        self.check()
        raw = base64.b64decode(audio or '')
        if not raw:
            raise AiRefused('no_speech', 'No sound was recorded.')
        if len(raw) > 20 * 1024 * 1024:
            raise AiRefused('too_long', 'That recording is too long.')
        fmt = (fmt or 'wav').lower().strip('.')
        lang = (language or '').split('_')[0].split('-')[0].lower()
        lang = None if lang in ('', 'auto') else lang

        def run(line):
            if line.provider in ('gemini', 'anthropic'):
                if line.provider == 'anthropic' or fmt not in ('wav', 'mp3'):
                    raise ProviderError(400, 'this line cannot read %s audio' % fmt, rest=0)
                body = {'model': line.model, 'messages': [{'role': 'user', 'content': [
                    {'type': 'text', 'text': 'Transcribe this audio exactly, in its own language '
                                             'and script. Reply JSON only: {"text": the transcript, '
                                             '"language": its ISO 639-1 code}.'},
                    {'type': 'input_audio', 'input_audio': {
                        'data': base64.b64encode(raw).decode(), 'format': fmt}}]}]}
                response = self._post(line._url('/chat/completions'),
                                      {'Authorization': 'Bearer %s' % line._key()}, body)
                content = ((response.get('choices') or [{}])[0].get('message') or {}).get('content') or ''
                try:
                    data = _json(content)
                    return {'text': data.get('text') or '',
                            'language': (data.get('language') or lang or '')[:5].lower() or None}
                except ValueError:
                    return {'text': content, 'language': lang}
            data = {'model': line.model, 'response_format': 'verbose_json'}
            if lang:
                data['language'] = lang
            response = post(line._url('/audio/transcriptions'),
                            {'Authorization': 'Bearer %s' % line._key()},
                            files={'file': ('speech.%s' % fmt, raw)}, data=data)
            body = response.json()
            detected = str(body.get('language') or '').lower()
            return {'text': body.get('text') or '',
                    'language': lang or WHISPER_LANGUAGES.get(detected, detected[:2] or None)}

        cfg = self._config()
        lines = self.env['kormi.ai.model']._ready(cfg, 'listen')
        if not lang:
            # Detecting the language: the turbo Whisper confuses scripts
            # (Bangla came back as Gujarati), so it is only a last resort.
            lines = lines.sorted(lambda l: ('turbo' in (l.model or ''), l.sequence, l.id))
        for line in lines:
            try:
                result = run(line)
            except ProviderError as exc:
                line._rest(exc)
                continue
            line._ok()
            return {'text': (result['text'] or '').strip(), 'language': result['language']}
        raise AiRefused('ai_all_busy', 'Voice is at its limit right now. Please type your '
                                       'question, or try again later.')

    @api.model
    def speak(self, text, language=None):
        """Text to speech with the "Speak" lines: {'audio' (base64), 'mime'}."""
        self.check()
        text = _spoken(text)[:1200]
        if not text:
            return None

        def run(line):
            if line.provider == 'gemini':
                url = 'https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent' % line.model
                response = self._post(url, {'x-goog-api-key': line._key()}, {
                    'contents': [{'parts': [{'text': text}]}],
                    'generationConfig': {'responseModalities': ['AUDIO'], 'speechConfig': {
                        'voiceConfig': {'prebuiltVoiceConfig': {'voiceName': 'Kore'}}}}})
                part = response['candidates'][0]['content']['parts'][0]['inlineData']
                audio = base64.b64decode(part['data'])
                mime = part.get('mimeType') or ''
                if 'wav' not in mime:              # raw 16-bit PCM → a WAV file
                    rate = int((re.search(r'rate=(\d+)', mime) or [0, 24000])[1])
                    audio = _wav(audio, rate)
                return {'audio': base64.b64encode(audio).decode(), 'mime': 'audio/wav'}
            if line.provider == 'anthropic':
                raise ProviderError(400, 'Anthropic has no speech', rest=0)
            response = post(line._url('/audio/speech'),
                            {'Authorization': 'Bearer %s' % line._key()},
                            {'model': line.model, 'input': text, 'voice': 'alloy',
                             'response_format': 'mp3'})
            return {'audio': base64.b64encode(response.content).decode(), 'mime': 'audio/mpeg'}

        cfg = self._config()
        if not self.env['kormi.ai.model']._ready(cfg, 'speak'):
            return None                            # the phone speaks with its own voice
        try:
            return self._each('speak', run, 'busy')
        except AiRefused:
            return None

    @api.model
    def voice_ask(self, audio, fmt='wav', language=None, history=None, speak=True,
                  conversation_id=None):
        """One spoken turn: listen, answer (short, for the ear), speak."""
        heard = self.listen(audio, fmt, language)
        question = heard['text']
        if not question:
            raise AiRefused('no_speech', "I didn't catch that. Please say it again.")
        result = self.ask(question, history, voice=True, conversation_id=conversation_id)
        result['question'] = question
        # The language they spoke is the language they hear back.
        result['language'] = heard['language'] or 'en'
        result['speech'] = self.speak(result['answer'], result['language']) if speak else None
        return result


def _spoken(text):
    """Markdown answer → something pleasant to hear."""
    text = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', text or '')
    text = re.sub(r'^\s*\|?\s*:?-{2,}.*$', '', text, flags=re.M)     # table rules
    text = text.replace('|', ', ')
    text = re.sub(r'[*_`#>]+', '', text)
    text = re.sub(r'^\s*[-•]\s*', '', text, flags=re.M)
    return re.sub(r'\s+', ' ', text).strip()


def _wav(pcm, rate=24000):
    out = io.BytesIO()
    with wave.open(out, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return out.getvalue()


def _json(text):
    """The JSON object in a model's reply (some wrap it in ```json fences)."""
    text = (text or '').strip()
    match = re.search(r'\{.*\}', text, re.S)
    if not match:
        raise ValueError('no JSON')
    return json.loads(match.group(0))


MAX_TOOL_CHARS = 12000
MAX_LIST = 25


def _compact_json(result):
    """Tool results, smaller: no empty fields, long lists cut with a note,
    no spaces. Totals come first in every tool, so cutting rows keeps them."""
    def shrink(value):
        if isinstance(value, dict):
            return {k: shrink(v) for k, v in value.items()
                    if v not in (None, '', [], {}, False) or k in ('error', 'count', 'total', 'ready')}
        if isinstance(value, list):
            rows = [shrink(v) for v in value[:MAX_LIST]]
            if len(value) > MAX_LIST:
                rows.append({'note': '%d more rows not shown' % (len(value) - MAX_LIST)})
            return rows
        if isinstance(value, float):
            return round(value, 2)
        return value
    return json.dumps(shrink(result), default=str, ensure_ascii=False,
                      separators=(',', ':'))[:MAX_TOOL_CHARS]
