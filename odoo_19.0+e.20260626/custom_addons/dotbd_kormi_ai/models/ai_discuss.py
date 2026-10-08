# -*- coding: utf-8 -*-
"""The HR assistant in Odoo Discuss.

A "Kormi AI" contact everyone allowed to use the assistant can chat with in
Discuss: the same assistant as in the app — same rules, skills, policies,
memory, languages and tools, run with the person's own rights. Files and
photos posted in the chat are read like the app's paperclip. A proposed
action is shown as a preview; the person replies "confirm" or "cancel"
(Discuss messages have no buttons).

Answers take seconds, so they are not written inside the person's own
request (Odoo would freeze until the model answers): the message queues a
job, a cron triggered at once answers it, and the bot shows "typing…"
meanwhile.
"""
import base64
import contextlib
from datetime import timedelta
import logging
import threading

from markupsafe import Markup, escape

from odoo import SUPERUSER_ID, api, fields, http, models
from odoo.exceptions import UserError
from odoo.tools import html2plaintext

from odoo.addons.dotbd_kormi_hr.models._access_setup import ensure_access_rules

from .ai_agent import AiRefused
from .ai_features import _md_to_html

_logger = logging.getLogger(__name__)

BOT_XMLID = 'dotbd_kormi_ai.partner_kormi_ai'
CRON_XMLID = 'dotbd_kormi_ai.ir_cron_kormi_ai_discuss'
CONFIRM = {'confirm', 'yes', 'ok', 'okay', 'do it', 'go ahead', 'y', 'হ্যাঁ', 'হা', 'জি',
           'ঠিক আছে', 'করো', 'কর', 'কনফার্ম', 'ok do it', 'sure'}
CANCEL = {'cancel', 'no', 'stop', 'don\'t', 'dont', 'না', 'বাতিল', 'থাক', 'ক্যানসেল'}
MAX_FILES = 4
MAX_FILE_BYTES = 10 * 1024 * 1024
DISCUSS_ACCESS = [
    ('kormi.ai.discuss.job', 'kormi.ai.discuss.job admin', 'dotbd_kormi_hr.group_kormi_admin',
     'rd', None),
]


def _testing(env):
    """Inside a test run (18 marks the thread; 19/20 the registry / module)."""
    from odoo.modules import module
    return bool(getattr(threading.current_thread(), 'testing', False)
                or getattr(module, 'current_test', None)
                or (hasattr(env.registry, 'in_test_mode') and env.registry.in_test_mode()))


class _BackgroundRequest:
    """Just enough of a web request for the app's helpers the tools reuse
    (they read `request.env`): the person's own environment."""

    def __init__(self, env):
        self.env = env
        self.db = env.cr.dbname
        self.session = {}
        self.httprequest = None


@contextlib.contextmanager
def _as_request(env):
    """Run the tools as in the app's /ai/ask request, from a background job."""
    try:
        bound = bool(http.request) and http.request.env is not None
    except RuntimeError:
        bound = False
    if bound:
        yield
        return
    fake = _BackgroundRequest(env)
    if hasattr(http, 'request_var'):                 # Odoo 20: a context variable
        token = http.request_var.set(fake)
        try:
            yield
        finally:
            http.request_var.reset(token)
    else:                                             # 18 / 19: a stack
        http._request_stack.push(fake)
        try:
            yield
        finally:
            http._request_stack.pop()


def _words(text):
    return (text or '').strip().lower().strip('.!।? ')


class KormiAiConversation(models.Model):
    _inherit = 'kormi.ai.conversation'

    discuss_channel_id = fields.Many2one('discuss.channel', index=True, ondelete='set null',
                                         help='The Discuss chat this conversation lives in.')


class KormiAiDiscussJob(models.Model):
    _name = 'kormi.ai.discuss.job'
    _description = 'kormiDotHRM AI Discuss reply'
    _order = 'id'

    channel_id = fields.Many2one('discuss.channel', required=True, ondelete='cascade')
    message_id = fields.Many2one('mail.message', required=True, ondelete='cascade')
    user_id = fields.Many2one('res.users', required=True, ondelete='cascade')
    state = fields.Selection([('queued', 'Queued'), ('done', 'Done'), ('failed', 'Failed')],
                             default='queued', required=True, index=True)

    def _register_hook(self):
        super()._register_hook()
        ensure_access_rules(self.env, DISCUSS_ACCESS)

    def _claim(self):
        """True for the one worker that gets to answer this job: the
        background thread and the fallback cron never both answer it."""
        self.env.cr.execute(
            "SELECT id FROM kormi_ai_discuss_job WHERE id = %s AND state = 'queued' "
            "FOR UPDATE SKIP LOCKED", (self.id,))
        return bool(self.env.cr.fetchone())

    @api.model
    def _cron_answer(self, limit=10):
        for job in self.sudo().search([('state', '=', 'queued')], limit=limit):
            if not job._claim():
                continue
            job._answer()
            if not _testing(self.env):
                self.env.cr.commit()    # one answer each, even if a later one fails

    def _answer(self):
        self.ensure_one()
        Bridge = self.env['kormi.ai.discuss']
        bot = Bridge._bot()
        channel = self.channel_id.sudo()
        bot_member = channel.channel_member_ids.filtered(lambda m: m.partner_id == bot)
        Bridge._typing(bot_member, True)
        state = 'done'
        try:
            person = Bridge.with_user(self.user_id)
            with _as_request(person.env):
                body = person._reply(self.channel_id, self.message_id)
        except AiRefused as exc:
            body = escape(exc.args[0] if exc.args else 'The assistant cannot answer now.')
        except Exception:
            _logger.warning('kormi ai discuss: answer failed', exc_info=True)
            if not _testing(self.env):
                self.env.cr.rollback()
            body = escape('Sorry — something went wrong. Please try again.')
            state = 'failed'
        Bridge._post(channel, bot, body)
        Bridge._typing(bot_member, False)
        self.state = state


def _answer_in_background(registry, job_id):
    """Answer right after the person's message is saved, in its own thread
    and transaction: the server's single cron worker is often busy (device
    downloads…), which left questions waiting for minutes."""
    def run():
        try:
            with registry.cursor() as cr:
                env = api.Environment(cr, SUPERUSER_ID, {})
                job = env['kormi.ai.discuss.job'].browse(job_id).exists()
                if job and job._claim():
                    job._answer()
        except Exception:
            _logger.warning('kormi ai discuss: background answer failed', exc_info=True)
    threading.Thread(target=run, name='kormi-ai-discuss-%d' % job_id, daemon=True).start()


class KormiAiDiscuss(models.AbstractModel):
    _name = 'kormi.ai.discuss'
    _description = 'kormiDotHRM AI in Discuss'

    @api.model
    def _bot(self):
        return self.env.ref(BOT_XMLID, raise_if_not_found=False) or self.env['res.partner']

    # ── the person's side (runs with their own rights) ──────────────────────
    @api.model
    def _conversation(self, channel):
        Conversation = self.env['kormi.ai.conversation']
        conversation = Conversation.search([('discuss_channel_id', '=', channel.id),
                                            ('user_id', '=', self.env.uid)],
                                           order='id desc', limit=1)
        return conversation or Conversation.create({
            'user_id': self.env.uid, 'discuss_channel_id': channel.id, 'name': 'Discuss'})

    @api.model
    def _reply(self, channel, message):
        text = html2plaintext(message.sudo().body or '').strip()
        conversation = self._conversation(channel)
        Action = self.env['kormi.ai.action'].sudo()
        pending = Action.search([('conversation_id', '=', conversation.id),
                                 ('user_id', '=', self.env.uid),
                                 ('state', 'in', ('draft', 'ready'))], order='id desc', limit=1)
        words = _words(text)
        if pending and words in CONFIRM:
            if pending.state != 'ready':
                return escape('Some details are still missing — answer the questions first.')
            result = self.env['kormi.ai.actions'].confirm(pending.id)
            note = ''
            if (result.get('open') or {}).get('kind') == 'call':
                note = ' Start the call from the Kormi HR app or here in Discuss.'
            mark = '✓ ' if result.get('ok') else '✗ '
            return escape(mark + (result.get('message') or '') + note)
        if pending and words in CANCEL:
            self.env['kormi.ai.actions'].cancel(pending.id)
            return escape('Cancelled — nothing was changed.')
        files = self._files(message)
        if not text and not files:
            return escape('Send a question, or a file with a note about what to do with it.')
        result = self.env['kormi.ai.agent'].ask(text or 'Here are the files.',
                                                 conversation_id=conversation.id, files=files)
        body = Markup(_md_to_html(result.get('answer') or ''))
        for card in result.get('actions') or []:
            body += self._card(card)
        return body

    @api.model
    def _files(self, message):
        files = []
        for att in message.sudo().attachment_ids[:MAX_FILES]:
            raw = att.raw
            if hasattr(raw, 'content'):             # Odoo 20 BinaryValue
                raw = raw.content
            if not raw or len(raw) > MAX_FILE_BYTES:
                continue
            files.append({'name': att.name, 'mimetype': att.mimetype or '',
                          'data': base64.b64encode(raw).decode()})
        return files

    @api.model
    def _card(self, card):
        rows = ''.join(Markup('<tr><td style="padding-right:12px;color:#6b7280">%s</td><td>%s</td></tr>')
                       % (k, v) for k, v in card.get('preview') or [])
        parts = [Markup('<b>%s</b>') % (card.get('title') or 'Action')]
        if rows:
            parts.append(Markup('<table>%s</table>') % Markup(rows))
        for m in card.get('missing') or []:
            parts.append(Markup('❓ %s') % m)
        for c in card.get('choices') or []:
            parts.append(Markup('👉 %s: %s') % (c.get('field'), ' / '.join(c.get('options') or [])))
        for w in card.get('warnings') or []:
            parts.append(Markup('⚠️ %s') % w)
        if card.get('state') == 'ready':
            parts.append(Markup('Reply <b>confirm</b> to do it, or <b>cancel</b>. '
                                'Nothing changes before that.'))
        else:
            parts.append(Markup('Answer the questions above to continue, or reply <b>cancel</b>.'))
        return Markup('<br/><div style="border-left:3px solid #7c3aed;padding-left:8px">%s</div>') \
            % Markup('<br/>').join(parts)

    # ── the bot's side ──────────────────────────────────────────────────────
    @api.model
    def _post(self, channel, bot, body):
        channel.sudo().with_context(mail_create_nosubscribe=True).message_post(
            author_id=bot.id, body=body, message_type='comment',
            subtype_xmlid='mail.mt_comment')

    @api.model
    def _typing(self, member, typing):
        if member and hasattr(member, '_notify_typing'):
            try:
                member._notify_typing(typing)
            except Exception:           # a nicety; never block an answer
                _logger.debug('kormi ai discuss: typing notice failed', exc_info=True)

    @api.model
    def _chat_for(self, user):
        """The person's direct chat with the bot, made (and pinned) if needed."""
        bot = self._bot()
        Channel = self.env['discuss.channel'].with_user(user)
        if hasattr(Channel, '_get_or_create_chat'):
            try:
                return Channel._get_or_create_chat([bot.id], pin=True)        # 19
            except TypeError:
                return Channel._get_or_create_chat([bot.id])                  # 20
        info = Channel.channel_get([bot.id], pin=True)                         # 18
        return self.env['discuss.channel'].browse(info['id'] if isinstance(info, dict) else info.id)

    # ── the daily brief ─────────────────────────────────────────────────────
    @api.model
    def _cron_daily_brief(self):
        """Each working morning, in everyone's Kormi AI chat: managers, HR and
        administrators get the dashboard's brief for their team; employees get
        their own day."""
        bot = self._bot()
        cfg = self.env['kormi.ai.agent'].sudo()._config()
        if not bot or not cfg.ai_enabled:
            return
        users = self.env['res.users'].sudo().search([('share', '=', False), ('active', '=', True),
                                                      ('employee_ids', '!=', False)])
        for user in users:
            try:
                employee = user.employee_ids[:1]
                if not self._works_today(employee):
                    continue
                person = self.with_user(user)
                with _as_request(person.env):
                    body = person._brief()
                if body:
                    self._post(self._chat_for(user), bot, body)
                if not _testing(self.env):
                    self.env.cr.commit()
            except Exception:
                _logger.warning('kormi ai: daily brief for %s failed', user.login, exc_info=True)
                if not _testing(self.env):
                    self.env.cr.rollback()

    @api.model
    def _works_today(self, employee):
        calendar = employee.resource_calendar_id
        if not calendar:
            return True
        today = fields.Date.context_today(employee)
        if self.env['resource.calendar.leaves'].sudo().search_count([
                ('resource_id', '=', False), ('date_from', '<=', fields.Datetime.now()),
                ('date_to', '>=', fields.Datetime.now())]):
            return False                            # a public holiday
        return str(today.weekday()) in calendar.attendance_ids.mapped('dayofweek')

    @api.model
    def _brief(self):
        """The brief for the current user, as Discuss HTML (or None)."""
        data = self.brief_lines()
        if not data['lines']:
            return None
        return Markup('<b>%s</b><br/>%s') % (data['title'], Markup('<br/>').join(
            escape(line) for line in data['lines']))

    @api.model
    def brief_lines(self):
        """{'title', 'lines'}: the same brief as plain lines (the app shows them)."""
        user = self.env.user
        agent = self.env['kormi.ai.agent']
        role = agent._role(user)
        lang = (user.lang or 'en')[:2]
        tools = self.env['kormi.ai.tools']
        yesterday = str(fields.Date.context_today(user) - timedelta(days=1))
        lines = []
        if role:                                      # manager, HR officer, administrator
            features = self.env['kormi.ai.features']
            for name in ('insights', 'anomalies'):
                try:
                    items = (getattr(features, name)(language=lang) or {}).get('items') or []
                except Exception:
                    items = []
                for item in items[:3]:
                    who = ('%s: ' % item['employee']) if item.get('employee') else ''
                    icon = '⚠️' if item.get('tone') == 'warn' else ('✅' if item.get('tone') == 'good' else '•')
                    lines.append('%s %s%s' % (icon, who, item.get('text')))
            try:
                team = tools._tool_arrivals(date_from=yesterday)
                counts = team.get('counts') or {}
                if counts:
                    lines.append('Yesterday: %s on time, %s within the grace, %s late, '
                                 '%s absent, %s on leave.' % (
                        counts.get('on_time', 0), counts.get('in_grace', 0), counts.get('late', 0),
                        counts.get('absent', 0), counts.get('on_leave', 0)))
            except Exception:
                pass
            title = 'Good morning — your team today'
        else:
            employee = user.employee_ids[:1]
            try:
                mine = tools._tool_arrivals(date_from=yesterday, employee_ids=employee.ids)
                row = (mine.get('rows') or [None])[0]
            except Exception:
                row = None
            if row:
                verdict = {'on_time': 'on time', 'in_grace': 'within the grace period',
                           'late': 'late', 'absent': 'absent', 'on_leave': 'on leave'}.get(
                               row['verdict'], row['verdict'])
                text = 'Yesterday you were %s' % verdict
                if row.get('first_check_in'):
                    text += ' (in at %s' % row['first_check_in']
                    if row.get('past_grace_by'):
                        text += ', %s past the grace' % row['past_grace_by']
                    text += ')'
                lines.append(text + '.')
            try:
                from odoo.addons.dotbd_kormi_hr.controllers import leave_stats
                cards = leave_stats.balance_cards(self.env, employee.sudo())
                left = ', '.join('%s %g' % (c['name'], c['available']) for c in cards
                                 if c['available'])
                if left:
                    lines.append('Time off left: %s.' % left)
            except Exception:
                pass
            if 'hr.leave' in self.env:
                waiting = self.env['hr.leave'].sudo().search_count([
                    ('employee_id', 'in', employee.ids), ('state', 'in', ('confirm', 'validate1'))])
                if waiting:
                    lines.append('%d time-off request(s) waiting for approval.' % waiting)
            title = 'Good morning — your day'
        holiday = self.env['resource.calendar.leaves'].sudo().search([
            ('resource_id', '=', False), ('date_from', '>', fields.Datetime.now())],
            order='date_from', limit=1)
        if holiday:
            lines.append('Next holiday: %s on %s.' % (
                holiday.name, holiday.date_from.strftime('%d %b')))
        return {'title': title, 'lines': lines}

    @api.model
    def action_open_chat(self):
        """Discuss, on the person's chat with Kormi AI."""
        self.env['kormi.ai.agent'].check()          # refused with a clear reason if not allowed
        channel = self._chat_for(self.env.user)
        return {'type': 'ir.actions.act_url', 'target': 'self',
                'url': '/odoo/discuss?active_id=discuss.channel_%d' % channel.id}


class DiscussChannelMember(models.Model):
    _inherit = 'discuss.channel.member'

    def _rtc_join_call(self, *args, **kwargs):
        bot = self.env['kormi.ai.discuss']._bot()
        if bot and any(m.channel_id.channel_type == 'chat'
                       and bot in m.channel_id.sudo().channel_member_ids.partner_id
                       for m in self):
            raise UserError('Kormi AI cannot take calls — just type your question.')
        return super()._rtc_join_call(*args, **kwargs)


class DiscussChannel(models.Model):
    _inherit = 'discuss.channel'

    def _message_post_after_hook(self, message, *args, **kwargs):
        result = super()._message_post_after_hook(message, *args, **kwargs)
        try:
            self._kormi_ai_queue(message)
        except Exception:               # never break posting a message
            _logger.warning('kormi ai discuss: could not queue', exc_info=True)
        return result

    def _kormi_ai_queue(self, message):
        if len(self) != 1 or self.channel_type != 'chat' or message.message_type != 'comment':
            return
        bot = self.env['kormi.ai.discuss']._bot()
        if not bot or message.author_id == bot:
            return
        if bot not in self.sudo().channel_member_ids.partner_id:
            return
        user = self.env.user
        if user.partner_id != message.author_id or user.share:
            return
        job = self.env['kormi.ai.discuss.job'].sudo().create({
            'channel_id': self.id, 'message_id': message.id, 'user_id': user.id})
        # "Kormi AI is typing…" at once, so nobody wonders if it heard them.
        bot_member = self.sudo().channel_member_ids.filtered(lambda m: m.partner_id == bot)
        self.env['kormi.ai.discuss']._typing(bot_member, True)
        if _testing(self.env):
            return                  # tests answer through the cron path
        registry, job_id = self.env.registry, job.id
        self.env.cr.postcommit.add(lambda: _answer_in_background(registry, job_id))
        cron = self.env.ref(CRON_XMLID, raise_if_not_found=False)
        if cron:
            # The safety net: if the thread dies (worker recycled), the cron answers.
            cron.sudo()._trigger(fields.Datetime.now() + timedelta(seconds=90))
