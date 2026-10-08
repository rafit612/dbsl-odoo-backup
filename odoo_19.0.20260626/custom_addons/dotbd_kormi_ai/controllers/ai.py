# -*- coding: utf-8 -*-
"""The assistant's routes: may I ask, ask, and the voice ones."""
from odoo import http
from odoo.http import request

from odoo.addons.dotbd_kormi_hr.controllers._compat import JSON, ok, err

from ..models.ai_agent import AiRefused


class KormiAi(http.Controller):

    @http.route('/kormi/api/v1/ai/status', type=JSON, auth='user')
    def status(self, **kw):
        return ok(request.env['kormi.ai.agent'].status())

    @http.route('/kormi/api/v1/ai/ask', type=JSON, auth='user', methods=['POST'])
    def ask(self, question='', history=None, conversation_id=None, files=None, **kw):
        try:
            return ok(request.env['kormi.ai.agent'].ask(
                question, history, conversation_id=conversation_id, files=files))
        except AiRefused as exc:
            return err(exc.code, str(exc.args[0]))

    @http.route('/kormi/api/v1/ai/transcribe', type=JSON, auth='user', methods=['POST'])
    def transcribe(self, audio='', format='wav', language=None, **kw):
        """A voice message: speech in, text out (the app then asks it)."""
        try:
            return ok(request.env['kormi.ai.agent'].listen(audio, format, language))
        except AiRefused as exc:
            return err(exc.code, str(exc.args[0]))

    @http.route('/kormi/api/v1/ai/speak', type=JSON, auth='user', methods=['POST'])
    def speak(self, text='', language=None, **kw):
        """Text to speech; `speech` is null when the phone should speak itself."""
        try:
            return ok({'speech': request.env['kormi.ai.agent'].speak(text, language)})
        except AiRefused as exc:
            return err(exc.code, str(exc.args[0]))

    @http.route('/kormi/api/v1/ai/voice', type=JSON, auth='user', methods=['POST'])
    def voice(self, audio='', format='wav', language=None, history=None, speak=True,
              conversation_id=None, **kw):
        """One turn of a live conversation: listen, answer, speak."""
        try:
            return ok(request.env['kormi.ai.agent'].voice_ask(
                audio, format, language, history, bool(speak), conversation_id))
        except AiRefused as exc:
            return err(exc.code, str(exc.args[0]))

    # ── Memory: conversations and personal memories (own only) ─────────────

    @http.route('/kormi/api/v1/ai/conversations', type=JSON, auth='user')
    def conversations(self, limit=30, **kw):
        rows = request.env['kormi.ai.conversation'].sudo().search(
            [('user_id', '=', request.env.uid)], limit=min(int(limit or 30), 100))
        return ok({'conversations': [{'id': c.id, 'name': c.name or 'Conversation',
                                      'last_at': str(c.last_at or '')} for c in rows]})

    @http.route('/kormi/api/v1/ai/conversation', type=JSON, auth='user')
    def conversation(self, conversation_id=None, delete=False, **kw):
        c = request.env['kormi.ai.conversation'].sudo().browse(int(conversation_id or 0)).exists()
        if not c or c.user_id != request.env.user:
            return err('not_found', 'Conversation not found.')
        if delete:
            c.unlink()
            return ok({'deleted': True})
        import json
        return ok({'id': c.id, 'name': c.name, 'messages': [{
            'role': m.role, 'text': m.text, 'references': json.loads(m.references or '[]')}
            for m in c.message_ids.sorted('id')]})

    @http.route('/kormi/api/v1/ai/memories', type=JSON, auth='user')
    def memories(self, delete_id=None, clear=False, **kw):
        Memory = request.env['kormi.ai.memory'].sudo()
        mine = Memory.search([('user_id', '=', request.env.uid)])
        if clear:
            mine.unlink()
            mine = Memory.browse()
        elif delete_id:
            mine.filtered(lambda m: m.id == int(delete_id)).unlink()
            mine = mine.exists()
        return ok({'memories': [{'id': m.id, 'text': m.text} for m in mine]})

    # ── AI features: each hides in the app when it cannot run ───────────────

    @http.route('/kormi/api/v1/ai/features', type=JSON, auth='user')
    def features(self, **kw):
        return ok(request.env['kormi.ai.features'].availability())

    def _feature(self, method, *args, **kwargs):
        try:
            return ok(getattr(request.env['kormi.ai.features'], method)(*args, **kwargs))
        except AiRefused as exc:
            # No rollback: which model is resting (and the log of why) must
            # be kept, or the next request tries the same exhausted model.
            return err(exc.code, str(exc.args[0]))

    @http.route('/kormi/api/v1/ai/receipt', type=JSON, auth='user', methods=['POST'])
    def receipt(self, image='', mimetype='image/jpeg', **kw):
        return self._feature('read_receipt', image, mimetype)

    @http.route('/kormi/api/v1/ai/check', type=JSON, auth='user')
    def check(self, model='', res_id=0, language='en', **kw):
        return self._feature('check_record', model, res_id, language)

    @http.route('/kormi/api/v1/ai/brief', type=JSON, auth='user')
    def brief(self, **kw):
        """Today's brief — the one Kormi AI posts in Discuss each morning."""
        env = request.env
        if env.user.share or not env.user.employee_ids:
            return ok({'title': '', 'lines': []})
        try:
            return ok(env['kormi.ai.discuss'].brief_lines())
        except AiRefused as exc:
            return err(exc.code, str(exc.args[0]))

    @http.route('/kormi/api/v1/ai/insights', type=JSON, auth='user')
    def insights(self, language='en', **kw):
        return self._feature('insights', language)

    @http.route('/kormi/api/v1/ai/search', type=JSON, auth='user')
    def search(self, text='', target='expenses', scope='mine', **kw):
        return self._feature('parse_search', text, target, scope)

    @http.route('/kormi/api/v1/ai/anomalies', type=JSON, auth='user')
    def anomalies(self, language='en', **kw):
        return self._feature('anomalies', language)

    @http.route('/kormi/api/v1/ai/digest', type=JSON, auth='user')
    def digest(self, language='en', **kw):
        return self._feature('digest', language)

    @http.route('/kormi/api/v1/ai/payslip', type=JSON, auth='user')
    def payslip(self, payslip_id=0, language='en', **kw):
        return self._feature('explain_payslip', payslip_id, language)

    @http.route('/kormi/api/v1/ai/applicant', type=JSON, auth='user')
    def applicant(self, applicant_id=0, language='en', **kw):
        return self._feature('applicant_brief', applicant_id, language)

    @http.route('/kormi/api/v1/ai/report', type=JSON, auth='user')
    def report(self, month=None, language='en', pdf=False, **kw):
        return self._feature('monthly_report', month, language, bool(pdf))

    # ── Actions: the person confirms what the assistant proposed ────────────

    @http.route('/kormi/api/v1/ai/action/confirm', type=JSON, auth='user', methods=['POST'])
    def action_confirm(self, action_id=0, **kw):
        from odoo.exceptions import AccessError, UserError
        try:
            return ok(request.env['kormi.ai.actions'].confirm(action_id))
        except (AccessError, UserError) as exc:
            return err('not_allowed', str(exc.args[0] if exc.args else exc))

    @http.route('/kormi/api/v1/ai/action/cancel', type=JSON, auth='user', methods=['POST'])
    def action_cancel(self, action_id=0, **kw):
        return ok(request.env['kormi.ai.actions'].cancel(action_id))
