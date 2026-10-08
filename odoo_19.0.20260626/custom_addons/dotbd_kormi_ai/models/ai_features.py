# -*- coding: utf-8 -*-
"""AI beyond the chat: small helpers placed where the work happens.

Every feature gathers its facts itself — with the person's own Odoo rights,
the same scope helpers the app's screens use — and asks the AI only to
phrase, summarise or read them. The AI never decides anything.

When a feature cannot run (AI off, not allowed, every model out, budget
used up, a model that returned nonsense) it raises AiRefused; the app then
simply does not show it. `availability()` tells the app up front which
features to draw at all.
"""
import base64
import html as html_lib
import io
import json
import re
from collections import Counter
from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models
from odoo.exceptions import AccessError, MissingError
from odoo.tools import html2plaintext

from .ai_agent import AiRefused
from .ai_memory import gist

LANGS = {'bn': 'Bangla (বাংলা)', 'en': 'English', 'hi': 'Hindi', 'ur': 'Urdu',
         'ar': 'Arabic', 'zh': 'Chinese', 'es': 'Spanish', 'fr': 'French'}

FACTS_ONLY = ("Use only the facts given. Never invent numbers, names or dates. "
              "If the facts are not enough, say so briefly.")


def _lang(language):
    """Any language: a name for common ones, else its ISO code (models know
    them). English when none is given."""
    code = (language or 'en').split('_')[0].split('-')[0].lower()
    if code in ('', 'auto'):
        code = 'en'
    return LANGS.get(code) or 'the language with ISO 639-1 code "%s"' % code


class KormiAiFeatures(models.AbstractModel):
    _name = 'kormi.ai.features'
    _description = 'kormiDotHRM AI Features'

    # ── What may run ────────────────────────────────────────────────────────

    def _agent(self):
        return self.env['kormi.ai.agent']

    @api.model
    def availability(self):
        """{feature: bool} for this person, right now."""
        env = self.env
        user = env.user
        agent = self._agent()
        cfg = agent._config()
        off = dict.fromkeys(('chat', 'receipt', 'approval_check', 'insights', 'search',
                             'anomalies', 'digest', 'payslip', 'recruitment', 'report'), False)
        if not cfg.ai_enabled:
            return off
        cfg._ai_legacy_line()
        Line = env['kormi.ai.model']
        text_ready = bool(Line._ready(cfg, 'quick') or Line._ready(cfg, 'chat'))
        try:
            agent._budget(user)
        except AiRefused:
            return off
        if not text_ready:
            return off
        role = agent._role(user)
        allowed = role and not (cfg.ai_audience == 'hr' and role == 'manager')
        internal = user._is_internal()
        self_service = internal and cfg.ai_features_for_employees or allowed
        payroll_ok = False
        try:
            from odoo.addons.dotbd_kormi_hr.controllers import payroll
            payroll_ok = bool(payroll.backend()[0])
        except Exception:
            payroll_ok = False
        recruiter = 'hr.applicant' in env and internal and (
            user.has_group('hr_recruitment.group_hr_recruitment_user')
            if env.ref('hr_recruitment.group_hr_recruitment_user', raise_if_not_found=False)
            else False)
        return {
            'chat': bool(allowed),
            'receipt': bool(self_service and 'hr.expense' in env and user.employee_id
                            and Line._ready(cfg, 'image')),
            'approval_check': bool(allowed and internal),
            'insights': bool(allowed),
            'search': bool(internal and ('hr.expense' in env or 'approval.request' in env)),
            'anomalies': bool(allowed),
            'digest': bool(self_service),
            'payslip': bool(self_service and payroll_ok),
            'recruitment': bool(recruiter),
            'report': bool(allowed),
        }

    def _need(self, feature):
        if not self.availability().get(feature):
            raise AiRefused('ai_unavailable', 'Not available.')

    def _cached(self, feature, parts, seconds, build):
        Cache = self.env['kormi.ai.cache']
        key = Cache._key(feature, *parts)
        found = Cache._get(self.env.user, key)
        if found is not None:
            return found
        return Cache._put(self.env.user, key, build(), seconds)

    # ── 1. Receipt reading ─────────────────────────────────────────────────

    @api.model
    def read_receipt(self, image, mimetype='image/jpeg'):
        """Amount, date, vendor and category from a receipt photo, to fill in
        the expense form. The person checks and saves."""
        self._need('receipt')
        raw = base64.b64decode(image or '')
        if not raw or len(raw) > 8 * 1024 * 1024:
            raise AiRefused('bad_image', 'No usable image.')
        env = self.env
        categories = env['product.product'].search(
            [('can_be_expensed', '=', True), ('company_id', 'in', [env.company.id, False])],
            limit=80)
        names = {c.id: c.display_name for c in categories}
        result = self._agent().complete(
            'You read shop receipts and bills for an expense form. Reply with JSON only.',
            'Read this receipt. Reply JSON: {"amount": total paid as a number, '
            '"currency": ISO code or null, "date": "YYYY-MM-DD" or null, '
            '"vendor": shop name or null, "description": what was bought, max 8 words, '
            '"category_id": the best matching id from this list or null}. '
            'Categories: %s' % json.dumps(names, ensure_ascii=False),
            'receipt', image=(base64.b64encode(raw).decode(), mimetype or 'image/jpeg'),
            want_json=True, max_tokens=300)
        amount = result.get('amount')
        try:
            amount = float(str(amount).replace(',', '')) if amount not in (None, '') else None
        except ValueError:
            amount = None
        category = result.get('category_id')
        try:
            category = int(category) if category else None
        except (TypeError, ValueError):
            category = None
        currency = env['res.currency'].search(
            [('name', '=', str(result.get('currency') or '').upper()[:3])], limit=1)
        date = str(result.get('date') or '')[:10]
        return {
            'amount': amount,
            'date': date if re.match(r'^\d{4}-\d{2}-\d{2}$', date) else None,
            'vendor': (result.get('vendor') or '')[:80] or None,
            'description': (result.get('description') or '')[:120] or None,
            'category_id': category if category in names else None,
            'currency_id': currency.id or None,
        }

    # ── 2. Approval helper ─────────────────────────────────────────────────

    @api.model
    def check_record(self, model, res_id, language='en'):
        """A short summary and warnings for a leave or expense waiting for this
        manager: overlaps, balance, duplicates, limits. The manager decides."""
        self._need('approval_check')
        if model not in ('hr.leave', 'hr.expense') or model not in self.env:
            raise AiRefused('bad_request', 'Unsupported.')
        record = self.env[model].browse(int(res_id or 0)).exists()
        if not record:
            raise AiRefused('not_found', 'Not found.')
        try:
            record.check_access('read')
        except AccessError:
            raise AiRefused('access_denied', 'No access.')
        facts = self._leave_facts(record) if model == 'hr.leave' else self._expense_facts(record)
        stamp = str(record.write_date)

        def build():
            answer = self._agent().complete(
                'You help a manager review a request. ' + FACTS_ONLY + ' Reply with JSON only.',
                'Facts: %s\nReply JSON: {"summary": one sentence, "warnings": [up to 4 short '
                'strings, only real concerns from the facts], "suggestion": "approve" | '
                '"check" | "refuse", "reason": one short sentence}. Write in %s.'
                % (json.dumps(facts, default=str, ensure_ascii=False), _lang(language)),
                'approval_check', want_json=True, max_tokens=350)
            suggestion = answer.get('suggestion')
            return {
                'summary': str(answer.get('summary') or '')[:300],
                'warnings': [str(w)[:160] for w in (answer.get('warnings') or [])][:4],
                'suggestion': suggestion if suggestion in ('approve', 'check', 'refuse') else 'check',
                'reason': str(answer.get('reason') or '')[:200],
            }
        return self._cached('check', (model, record.id, stamp, language), 86400, build)

    def _leave_facts(self, leave):
        env = self.env
        emp = leave.sudo().employee_id
        start = leave.sudo().date_from
        end = leave.sudo().date_to
        facts = {
            'employee': emp.name, 'department': emp.department_id.name,
            'type': leave.sudo().holiday_status_id.name,
            'from': str(start), 'to': str(end),
            'days': leave.sudo().number_of_days, 'reason': gist(leave.sudo().name or '', 160),
        }
        # Who else from the same team/department is off then (the manager's
        # own rights decide what is counted).
        Leave = env['hr.leave']
        domain = [('id', '!=', leave.id), ('state', 'in', ['confirm', 'validate1', 'validate']),
                  ('date_from', '<=', end), ('date_to', '>=', start)]
        if emp.department_id:
            domain.append(('employee_id.department_id', '=', emp.department_id.id))
        others = Leave.search(domain, limit=20)
        facts['others_off_same_department'] = [
            '%s (%s)' % (o.sudo().employee_id.name, o.state) for o in others]
        try:
            from odoo.addons.dotbd_kormi_hr.controllers import leave_stats
            cards = leave_stats.balance_cards(env, emp)
            facts['balances'] = [
                {k: c.get(k) for k in ('name', 'available', 'taken', 'allocated') if k in c}
                for c in cards][:6]
        except Exception:
            pass
        if 'hr.leave.mandatory.day' in env:
            mandatory = env['hr.leave.mandatory.day'].sudo().search(
                [('start_date', '<=', end.date()), ('end_date', '>=', start.date())])
            facts['mandatory_days_in_range'] = mandatory.mapped('name')
        holidays = env['resource.calendar.leaves'].sudo().search(
            [('resource_id', '=', False), ('date_from', '<=', end), ('date_to', '>=', start)])
        facts['public_holidays_in_range'] = holidays.mapped('name')
        return facts

    def _expense_facts(self, expense):
        env = self.env
        e = expense
        facts = {
            'employee': e.employee_id.name, 'name': e.name,
            'category': e.product_id.display_name, 'date': str(e.date),
            'amount': e.total_amount, 'currency': e.company_currency_id.name,
            'paid_by': e.payment_mode, 'receipts_attached': getattr(e, 'nb_attachment', 0),
            'possible_duplicates': [
                '%s %s %s' % (d.name, d.date, d.total_amount) for d in e.duplicate_expense_ids[:5]],
        }
        if 'is_expense_exceeding_job_position_limit' in e._fields:
            facts['above_job_position_limit'] = bool(e.is_expense_exceeding_job_position_limit)
        since = (e.date or fields.Date.today()) - timedelta(days=90)
        past = env['hr.expense'].search([
            ('employee_id', '=', e.employee_id.id), ('product_id', '=', e.product_id.id),
            ('id', '!=', e.id), ('date', '>=', since)])
        if past:
            amounts = past.mapped('total_amount')
            facts['same_category_last_90_days'] = {
                'count': len(amounts), 'average': round(sum(amounts) / len(amounts), 2),
                'max': max(amounts)}
        docs = env['kormi.ai.knowledge'].search_documents(
            'HR officer' if env.user.has_group('hr.group_hr_user') else 'manager',
            '%s expense %s' % (e.product_id.name or '', 'limit'), limit=1)
        if docs:
            facts['policy'] = {'title': docs[0]['title'], 'text': docs[0]['text'][:800]}
        return facts

    # ── 3. Daily insights ──────────────────────────────────────────────────

    @api.model
    def insights(self, language='en'):
        """Up to three things worth a manager's attention today."""
        self._need('insights')
        tools = self.env['kormi.ai.tools']
        today = fields.Date.today()

        def build():
            facts = {'today': self._safe(tools._tool_today_overview)}
            week = self._safe(tools._tool_attendance_report, date_from=str(today - timedelta(days=6)),
                              date_to=str(today))
            before = self._safe(tools._tool_attendance_report,
                                date_from=str(today - timedelta(days=13)),
                                date_to=str(today - timedelta(days=7)))
            facts['late_days_this_week'] = (week or {}).get('totals', {}).get('late_days')
            facts['late_days_week_before'] = (before or {}).get('totals', {}).get('late_days')
            facts['missing_check_outs_this_week'] = sum(
                r.get('missing_check_out', 0) for r in (week or {}).get('rows', []))
            facts['pending_time_off_to_approve'] = self._pending_leaves()
            facts['expenses_to_approve'] = self._pending_expenses()
            answer = self._agent().complete(
                'You write a manager\'s morning brief for an HR app. ' + FACTS_ONLY
                + ' Reply with JSON only.',
                'Facts: %s\nReply JSON: {"items": [up to 3 of {"text": one short sentence with '
                'the number, "tone": "good" | "warn" | "info", "link": "late" | "approvals" | '
                '"expenses" | "attendance" | null}]}. Most important first; skip anything that '
                'is zero or normal. Write in %s.'
                % (json.dumps(facts, default=str, ensure_ascii=False), _lang(language)),
                'insights', want_json=True, max_tokens=350)
            return {'items': [{
                'text': str(i.get('text') or '')[:180],
                'tone': i.get('tone') if i.get('tone') in ('good', 'warn', 'info') else 'info',
                'link': i.get('link') if i.get('link') in ('late', 'approvals', 'expenses',
                                                           'attendance') else None,
            } for i in (answer.get('items') or []) if i.get('text')][:3]}
        return self._cached('insights', (today, language), 3 * 3600, build)

    def _safe(self, fn, **kw):
        try:
            return fn(**kw)
        except Exception:
            return None

    def _pending_leaves(self):
        if 'hr.leave' not in self.env:
            return None
        try:
            return self.env['hr.leave'].search_count([('state', 'in', ['confirm', 'validate1'])])
        except AccessError:
            return None

    def _pending_expenses(self):
        if 'hr.expense' not in self.env:
            return None
        try:
            return self.env['hr.expense'].search_count([
                ('state', '=', 'submitted'),
                ('employee_id', 'not in', self.env.user.employee_ids.ids)])
        except AccessError:
            return None

    # ── 4. Plain-words search ──────────────────────────────────────────────

    @api.model
    def parse_search(self, text, target, scope='mine'):
        """"late expenses of Rafit last month" → the list's own Odoo search
        choices (keys only — the server checks every key)."""
        self._need('search')
        env = self.env
        if target == 'expenses' and 'hr.expense' in env:
            from odoo.addons.dotbd_kormi_hr.controllers.expenses import expense_search_spec
            spec = expense_search_spec(env)
        elif target == 'approvals' and 'approval.request' in env:
            from odoo.addons.dotbd_kormi_hr.controllers.approvals import approval_search_spec
            spec = approval_search_spec(env)
        else:
            raise AiRefused('bad_request', 'Unsupported.')
        options = spec.describe()
        filters = [f for f in options['filters']
                   if not f['scopes'] or scope in f['scopes']]
        text = (text or '').strip()[:300]
        if not text:
            raise AiRefused('empty', 'Empty.')

        def build():
            answer = self._agent().complete(
                'You turn a search sentence into search choices for a list. Use only the '
                'given keys. "search" is only for a specific name or word to look for '
                '(a person, a shop, an item) — never words the filters, the group by or the '
                'list itself already cover (expense, submitted, approved, grouped, by '
                'employee…); leave it "" otherwise. Reply with JSON only.',
                'Sentence: %s\nSearch fields: %s\nFilters: %s\nGroup by: %s\nReply JSON: '
                '{"search": words to search or "", "search_in": a search field key or null, '
                '"filters": [filter keys], "group_by": a group by key or null}.'
                % (json.dumps(text, ensure_ascii=False),
                   json.dumps([[f['key'], f['label']] for f in options['search_fields']]),
                   json.dumps([[f['key'], f['label']] for f in filters]),
                   json.dumps([[g['key'], g['label']] for g in options['group_bys']])),
                'search', want_json=True, max_tokens=200)
            keys = {f['key'] for f in filters}
            fields_ = {f['key'] for f in options['search_fields']}
            groups = {g['key'] for g in options['group_bys']}
            words = str(answer.get('search') or '').strip()
            generic = {'expense', 'expenses', 'submitted', 'approved', 'refused', 'paid',
                       'request', 'requests', 'approval', 'approvals', 'grouped', 'group',
                       'by', 'employee', 'employees', 'all', 'my', 'the', 'and', 'of', 'in'}
            if words and all(w.lower().strip('.,') in generic for w in words.split()):
                words = ''                             # nothing specific to look for
            return {
                'search': words[:80],
                'search_in': answer.get('search_in') if answer.get('search_in') in fields_ else None,
                'filters': [k for k in (answer.get('filters') or []) if k in keys],
                'group_by': answer.get('group_by') if answer.get('group_by') in groups else None,
            }
        return self._cached('search', (target, scope, text.lower()), 86400, build)

    # ── 6. Attendance anomalies ────────────────────────────────────────────

    @api.model
    def anomalies(self, language='en', days=14):
        """Unusual attendance in the last two weeks, found by rules and
        explained in plain words: missing check-outs, very long shifts,
        check-ins at odd hours, lateness rising."""
        self._need('anomalies')
        from odoo.addons.dotbd_kormi_hr.controllers.workforce import employee_scope
        employees, portal = employee_scope(True)
        Att = self.env['hr.attendance'].sudo() if portal else self.env['hr.attendance']
        now = fields.Datetime.now()
        since = now - timedelta(days=days)
        rows = Att.search([('employee_id', 'in', employees.ids), ('check_in', '>=', since)],
                          limit=3000)
        today_start = datetime.combine(fields.Date.today(), time.min)
        found = []
        per = Counter()
        for a in rows:
            emp = a.sudo().employee_id
            # An employee left on UTC (no own time zone) would show a 10 am
            # Dhaka check-in as 4 am: fall back to the company's zone.
            tz_name = emp.tz if emp.tz and emp.tz != 'UTC' else (
                self.env.company.partner_id.tz or self.env.user.tz or 'UTC')
            tz = pytz.timezone(tz_name)
            local_in = pytz.utc.localize(a.check_in).astimezone(tz)
            if not a.check_out and a.check_in < today_start:
                found.append({'employee': emp.name, 'kind': 'missing_check_out',
                              'date': str(local_in.date())})
            elif a.check_out and (a.check_out - a.check_in) > timedelta(hours=13):
                found.append({'employee': emp.name, 'kind': 'very_long_shift',
                              'date': str(local_in.date()),
                              'hours': round((a.check_out - a.check_in).total_seconds() / 3600, 1)})
            if local_in.hour < 5 or local_in.hour >= 22:
                found.append({'employee': emp.name, 'kind': 'odd_hour_check_in',
                              'date': str(local_in.date()), 'time': local_in.strftime('%H:%M')})
        tools = self.env['kormi.ai.tools']
        recent = self._safe(tools._tool_attendance_report,
                            date_from=str((now - timedelta(days=6)).date()), date_to=str(now.date()))
        earlier = self._safe(tools._tool_attendance_report,
                             date_from=str((now - timedelta(days=13)).date()),
                             date_to=str((now - timedelta(days=7)).date()))
        before = {r['employee']: r.get('late_days', 0) for r in (earlier or {}).get('rows', [])}
        for r in (recent or {}).get('rows', []):
            if r.get('late_days', 0) >= 3 and r['late_days'] > before.get(r['employee'], 0) + 1:
                found.append({'employee': r['employee'], 'kind': 'lateness_rising',
                              'this_week': r['late_days'], 'week_before': before.get(r['employee'], 0)})
        for f in found:
            per[(f['employee'], f['kind'])] += 1
        # One line per person and kind, the most frequent first.
        grouped = []
        for (employee, kind), count in per.most_common(12):
            sample = next(f for f in found if f['employee'] == employee and f['kind'] == kind)
            grouped.append(dict(sample, times=count))
        if not grouped:
            return {'items': []}

        def build():
            answer = self._agent().complete(
                'You explain unusual attendance to a manager, kindly and briefly. '
                + FACTS_ONLY + ' Reply with JSON only.',
                'Findings: %s\nReply JSON: {"items": [up to 5 of {"employee": name, "text": one '
                'short sentence saying what happened and what to check, "tone": "warn" | '
                '"info"}]}. Write in %s.'
                % (json.dumps(grouped, default=str, ensure_ascii=False), _lang(language)),
                'anomalies', want_json=True, max_tokens=500)
            return {'items': [{
                'employee': str(i.get('employee') or '')[:80],
                'text': str(i.get('text') or '')[:200],
                'tone': 'warn' if i.get('tone') == 'warn' else 'info',
            } for i in (answer.get('items') or []) if i.get('text')][:5]}
        return self._cached('anomalies', (fields.Date.today(), language,
                                          json.dumps(grouped, default=str)), 6 * 3600, build)

    # ── 7. Notification digest ─────────────────────────────────────────────

    @api.model
    def digest(self, language='en'):
        """"You have 840 unread" → the few that matter, in five lines."""
        self._need('digest')
        from odoo.addons.dotbd_kormi_hr.controllers.notifications import (
            KormiNotificationController, _category)
        controller = KormiNotificationController()
        user = self.env.user
        own = self.env['kormi.notification'].sudo().search(
            [('user_id', '=', user.id), ('read_at', '=', False)], limit=40)
        items = [{'title': n.title, 'text': gist(n.body or '', 100),
                  'tab': _category(kind=n.kind)} for n in own]
        items += [{'title': n['title'], 'text': gist(n['body'], 100), 'tab': n['category']}
                  for n in controller._inbox('general', 60) if not n['read']]
        if not items:
            return {'items': [], 'unread': 0}
        stamp = (len(items), own[:1].id, items[-1]['title'])

        def build():
            answer = self._agent().complete(
                'You summarise a person\'s unread HR notifications. ' + FACTS_ONLY
                + ' Reply with JSON only.',
                'Unread: %s\nReply JSON: {"items": [up to 5 of {"text": one short line, '
                'grouping similar ones with a count, "tab": one of leave, overtime, late, '
                'payslip, approvals, recruitment, general}]}. Most urgent first. Write in %s.'
                % (json.dumps(items[:80], ensure_ascii=False), _lang(language)),
                'digest', want_json=True, max_tokens=400)
            return {'items': [{
                'text': str(i.get('text') or '')[:180],
                'tab': i.get('tab') if i.get('tab') in ('leave', 'overtime', 'late', 'payslip',
                                                         'approvals', 'recruitment') else 'general',
            } for i in (answer.get('items') or []) if i.get('text')][:5], 'unread': len(items)}
        return self._cached('digest', (stamp, language), 3600, build)

    # ── 9. Payslip explainer ───────────────────────────────────────────────

    @api.model
    def explain_payslip(self, payslip_id, language='en'):
        """Why this payslip is what it is, compared with the one before."""
        self._need('payslip')
        from odoo.addons.dotbd_kormi_hr.controllers import payroll
        try:
            model, extra = payroll._scope()
        except AccessError:
            raise AiRefused('access_denied', 'No access.')
        which, spec = payroll.backend()
        slip = model.search(extra + [('id', '=', int(payslip_id or 0))], limit=1)
        if not slip:
            raise AiRefused('not_found', 'Not found.')
        own = slip.employee_id.user_id == self.env.user
        role = self._agent()._role(self.env.user)
        if not own and not role:
            raise AiRefused('access_denied', 'No access.')
        previous = model.search(extra + [('employee_id', '=', slip.employee_id.id),
                                         ('date_from', '<', slip.date_from)],
                                order='date_from desc', limit=1)

        def facts(s):
            return {**payroll._row(s, which, spec), 'lines': payroll._lines(s)}

        def build():
            data = {'this_payslip': facts(slip),
                    'previous_payslip': facts(previous) if previous else None}
            text = self._agent().complete(
                'You explain a payslip to the employee in simple words. ' + FACTS_ONLY,
                'Payslips: %s\nExplain in 4-6 short sentences: what the net pay is made of, and '
                'what changed from the previous payslip and why (use the line notes). Plain '
                'text, no tables. Write in %s.'
                % (json.dumps(data, default=str, ensure_ascii=False), _lang(language)),
                'payslip', max_tokens=500)
            return {'text': text}
        return self._cached('payslip', (slip.id, str(slip.write_date), language), 86400, build)

    # ── 10. Recruitment brief ──────────────────────────────────────────────

    @api.model
    def applicant_brief(self, applicant_id, language='en'):
        """CV summary, fit for the job and interview questions."""
        self._need('recruitment')
        env = self.env
        applicant = env['hr.applicant'].browse(int(applicant_id or 0)).exists()
        if not applicant:
            raise AiRefused('not_found', 'Not found.')
        try:
            applicant.check_access('read')
        except AccessError:
            raise AiRefused('access_denied', 'No access.')
        holders = [('hr.applicant', applicant.id)]
        if 'candidate_id' in applicant._fields and applicant.candidate_id:
            holders.append(('hr.candidate', applicant.candidate_id.id))
        domain = ['|'] * (len(holders) - 1)
        for model, res_id in holders:
            domain += ['&', ('res_model', '=', model), ('res_id', '=', res_id)]
        attachments = env['ir.attachment'].search(domain, limit=5)
        cv = []
        for att in attachments:
            raw = att.raw
            content = getattr(raw, 'content', raw) or b''
            if isinstance(content, str):
                content = content.encode()
            if (att.mimetype or '').endswith('pdf') or content[:4] == b'%PDF':
                from .ai_knowledge import _pdf_text
                cv.append(_pdf_text(content))
            elif (att.mimetype or '').startswith('text'):
                cv.append(content.decode('utf-8', errors='ignore'))
        job = applicant.job_id
        facts = {
            'applicant': applicant.partner_name or applicant.display_name,
            'job': job.name,
            'job_description': gist(html2plaintext(job.description or ''), 1500) if job else None,
            'degree': applicant.type_id.name if 'type_id' in applicant._fields else None,
            'cv_text': '\n'.join(cv)[:10000] or None,
        }
        if not facts['cv_text']:
            raise AiRefused('no_cv', 'No readable CV.')

        def build():
            answer = self._agent().complete(
                'You help a recruiter read a CV quickly. ' + FACTS_ONLY + ' Reply with JSON only.',
                'Facts: %s\nReply JSON: {"summary": 2-3 sentences, "match": 0-100 fit for the '
                'job (null if no job description), "strengths": [up to 4], "gaps": [up to 4], '
                '"questions": [5 interview questions for this person]}. Write in %s.'
                % (json.dumps(facts, ensure_ascii=False), _lang(language)),
                'recruitment', want_json=True, max_tokens=700)
            match = answer.get('match')
            try:
                match = max(0, min(100, int(match))) if match is not None else None
            except (TypeError, ValueError):
                match = None
            return {'summary': str(answer.get('summary') or '')[:600], 'match': match,
                    'strengths': [str(x)[:160] for x in answer.get('strengths') or []][:4],
                    'gaps': [str(x)[:160] for x in answer.get('gaps') or []][:4],
                    'questions': [str(x)[:220] for x in answer.get('questions') or []][:5]}
        return self._cached('applicant', (applicant.id, attachments.ids, language), 7 * 86400, build)

    # ── 11. Monthly report ─────────────────────────────────────────────────

    @api.model
    def monthly_report(self, month=None, language='en', pdf=False):
        """A written monthly HR report from the app's own numbers."""
        self._need('report')
        try:
            first = datetime.strptime((month or '')[:7], '%Y-%m').date()
        except ValueError:
            first = (fields.Date.today().replace(day=1) - timedelta(days=1)).replace(day=1)
        last = (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        tools = self.env['kormi.ai.tools']

        def build():
            att = self._safe(tools._tool_attendance_report, date_from=str(first), date_to=str(last))
            facts = {
                'month': first.strftime('%B %Y'),
                'headcount': self._safe(tools._tool_headcount),
                'attendance_totals': (att or {}).get('totals'),
                'most_late': sorted((att or {}).get('rows', []),
                                    key=lambda r: -r.get('late_days', 0))[:5],
                'time_off': self._safe(tools._tool_time_off, date_from=str(first),
                                       date_to=str(last), state='approved'),
                'expenses': self._safe(tools._tool_expenses, scope='all', date_from=str(first),
                                       date_to=str(last)) if 'hr.expense' in self.env else None,
            }
            if isinstance(facts['time_off'], dict):
                rows = facts['time_off'].get('requests') or facts['time_off'].get('rows') or []
                facts['time_off'] = {'count': len(rows), 'sample': rows[:10]}
            if isinstance(facts['expenses'], dict):
                facts['expenses'] = {'by_state': facts['expenses'].get('by_state'),
                                     'currency': facts['expenses'].get('currency')}
            text = self._agent().complete(
                'You write a monthly HR report for company management. ' + FACTS_ONLY,
                'Facts: %s\nWrite a Markdown report: a title, a 3-line summary, then short '
                'sections for People, Attendance (with a small table of the most late), Time '
                'off, and Expenses — skip a section with no facts. End with 2-3 suggestions '
                'drawn only from the facts. Write in %s.'
                % (json.dumps(facts, default=str, ensure_ascii=False), _lang(language)),
                'report', max_tokens=1500)
            return {'month': first.strftime('%Y-%m'), 'markdown': text}
        report = self._cached('report', (first, language), 6 * 3600, build)
        if pdf:
            report = dict(report, pdf=self._pdf(report['markdown']))
        return report

    def _pdf(self, markdown):
        """The report as a PDF (Odoo's own wkhtmltopdf); None when it fails.
        Bangla needs a Bengali font installed on the server."""
        try:
            body = ('<html><head><meta charset="utf-8"/><style>body{font-family:'
                    '"Noto Sans Bengali","Noto Sans",sans-serif;font-size:12pt;margin:24px}'
                    'table{border-collapse:collapse}td,th{border:1px solid #bbb;padding:4px 8px}'
                    '</style></head><body>%s</body></html>' % _md_to_html(markdown))
            data = self.env['ir.actions.report']._run_wkhtmltopdf([body])
            return base64.b64encode(data).decode() if data else None
        except Exception:
            return None


def _md_to_html(md):
    """Enough Markdown for a report: headings, bold, lists, tables, paragraphs."""
    out, table, items = [], [], []

    def inline(text):
        text = html_lib.escape(text)
        return re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', text)

    def flush():
        if items:
            out.append('<ul>%s</ul>' % ''.join('<li>%s</li>' % i for i in items))
            items.clear()
        if table:
            rows = [r for r in table if not re.match(r'^\s*\|?\s*:?-{2,}', r)]
            cells = [[c.strip() for c in r.strip().strip('|').split('|')] for r in rows]
            if cells:
                head = ''.join('<th>%s</th>' % inline(c) for c in cells[0])
                body = ''.join('<tr>%s</tr>' % ''.join('<td>%s</td>' % inline(c) for c in r)
                               for r in cells[1:])
                out.append('<table><tr>%s</tr>%s</table>' % (head, body))
            table.clear()

    for line in (md or '').splitlines():
        if line.strip().startswith('|'):
            if items:
                flush()
            table.append(line)
            continue
        if table:
            flush()
        m = re.match(r'^(#{1,4})\s+(.*)', line)
        if m:
            flush()
            level = len(m.group(1))
            out.append('<h%d>%s</h%d>' % (level, inline(m.group(2)), level))
        elif re.match(r'^\s*([-*•]|\d+\.)\s+', line):
            items.append(inline(re.sub(r'^\s*([-*•]|\d+\.)\s+', '', line)))
        elif line.strip():
            flush()
            out.append('<p>%s</p>' % inline(line))
    flush()
    return '\n'.join(out)
