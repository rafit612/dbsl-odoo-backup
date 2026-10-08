# -*- coding: utf-8 -*-
"""What the assistant remembers, and what it need not ask the AI twice.

* Conversations — every chat is kept on the server, so it continues on
  another phone; only the newest turns go to the AI word for word, older
  ones as a short gist (fewer tokens).
* Personal memories — a few short facts per person ("answer in Bangla",
  "my team is Software Development"), saved only when the person asks the
  assistant to remember something. They see and delete them. Never data
  about other people or salaries — data is always read fresh, with the
  person's own rights.
* Cache — the same question from the same person within minutes, a daily
  insight, a digest: answered once, reused until it expires.

Every record here belongs to one user; nobody else can read it.
"""
import hashlib
import json
import re
from datetime import timedelta

from odoo import api, fields, models

from odoo.addons.dotbd_kormi_hr.models._access_setup import ensure_access_rules

MAX_MEMORIES = 20
VERBATIM_TURNS = 4
GIST_CHARS = 220
OWN = "[('user_id', '=', user.id)]"
MEMORY_ACCESS = [
    ('kormi.ai.conversation', 'kormi.ai.conversation own', 'base.group_user', 'crud', OWN),
    ('kormi.ai.conversation', 'kormi.ai.conversation portal own', 'base.group_portal', 'crud', OWN),
    ('kormi.ai.message', 'kormi.ai.message own', 'base.group_user', 'crud',
     "[('conversation_id.user_id', '=', user.id)]"),
    ('kormi.ai.message', 'kormi.ai.message portal own', 'base.group_portal', 'crud',
     "[('conversation_id.user_id', '=', user.id)]"),
    ('kormi.ai.memory', 'kormi.ai.memory own', 'base.group_user', 'crud', OWN),
    ('kormi.ai.memory', 'kormi.ai.memory portal own', 'base.group_portal', 'crud', OWN),
    ('kormi.ai.cache', 'kormi.ai.cache admin', 'dotbd_kormi_hr.group_kormi_admin', 'rd', None),
]


def gist(text, limit=GIST_CHARS):
    """One line instead of a whole answer: tables and lists folded away."""
    text = re.sub(r'^\s*\|.*$', '', text or '', flags=re.M)        # table rows
    text = re.sub(r'[*_`#>]+', '', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text if len(text) <= limit else text[:limit].rsplit(' ', 1)[0] + '…'


class KormiAiConversation(models.Model):
    _name = 'kormi.ai.conversation'
    _description = 'kormiDotHRM AI Conversation'
    _order = 'last_at desc, id desc'

    user_id = fields.Many2one('res.users', required=True, index=True, ondelete='cascade',
                              default=lambda self: self.env.user)
    name = fields.Char()
    last_at = fields.Datetime(default=fields.Datetime.now, index=True)
    message_ids = fields.One2many('kormi.ai.message', 'conversation_id')

    def _register_hook(self):
        super()._register_hook()
        ensure_access_rules(self.env, MEMORY_ACCESS)

    def _history(self):
        """Turns for the AI: the newest few word for word, older as gists."""
        self.ensure_one()
        messages = self.message_ids.sorted('id')[-20:]
        turns = []
        for index, m in enumerate(messages):
            recent = index >= len(messages) - VERBATIM_TURNS
            turns.append({'role': m.role,
                          'text': (m.text or '')[:4000] if recent else gist(m.text)})
        return turns

    def _add(self, role, text, references=None):
        self.ensure_one()
        self.env['kormi.ai.message'].sudo().create({
            'conversation_id': self.id, 'role': role, 'text': text,
            'references': json.dumps(references or [])})
        vals = {'last_at': fields.Datetime.now()}
        if not self.name and role == 'user':
            vals['name'] = gist(text, 60)
        self.sudo().write(vals)


class KormiAiMessage(models.Model):
    _name = 'kormi.ai.message'
    _description = 'kormiDotHRM AI Message'
    _order = 'id'

    conversation_id = fields.Many2one('kormi.ai.conversation', required=True, index=True,
                                      ondelete='cascade')
    role = fields.Selection([('user', 'Person'), ('assistant', 'Assistant')], required=True)
    text = fields.Text()
    references = fields.Text(default='[]')


class KormiAiMemory(models.Model):
    _name = 'kormi.ai.memory'
    _description = 'kormiDotHRM AI Personal Memory'
    _order = 'id desc'

    user_id = fields.Many2one('res.users', required=True, index=True, ondelete='cascade',
                              default=lambda self: self.env.user)
    text = fields.Char(required=True)

    @api.model
    def _remember(self, user, text):
        text = gist(text, 200)
        if not text:
            return None
        mine = self.sudo().search([('user_id', '=', user.id)])
        if any(m.text.lower() == text.lower() for m in mine):
            return mine.filtered(lambda m: m.text.lower() == text.lower())[:1]
        # Keep only the newest MAX_MEMORIES.
        (mine.sorted('id')[:max(0, len(mine) - MAX_MEMORIES + 1)]).unlink()
        return self.sudo().create({'user_id': user.id, 'text': text})

    @api.model
    def _for(self, user):
        return self.sudo().search([('user_id', '=', user.id)], limit=MAX_MEMORIES).mapped('text')


class KormiAiCache(models.Model):
    _name = 'kormi.ai.cache'
    _description = 'kormiDotHRM AI Cache'

    user_id = fields.Many2one('res.users', index=True, ondelete='cascade')
    key = fields.Char(required=True, index=True)
    value = fields.Text()
    expires = fields.Datetime(index=True)

    @api.model
    def _key(self, *parts):
        return hashlib.sha256(json.dumps(parts, default=str, sort_keys=True).encode()).hexdigest()

    @api.model
    def _get(self, user, key):
        row = self.sudo().search([('user_id', '=', user.id), ('key', '=', key),
                                  ('expires', '>', fields.Datetime.now())], limit=1)
        return json.loads(row.value) if row else None

    @api.model
    def _put(self, user, key, value, seconds):
        Cache = self.sudo()
        Cache.search([('user_id', '=', user.id), ('key', '=', key)]).unlink()
        Cache.create({'user_id': user.id, 'key': key, 'value': json.dumps(value, default=str),
                      'expires': fields.Datetime.now() + timedelta(seconds=seconds)})
        return value

    @api.autovacuum
    def _gc_expired(self):
        """Daily: drop expired cache rows, and conversations and log rows
        older than the "Keep AI History" setting."""
        self.sudo().search([('expires', '<', fields.Datetime.now())]).unlink()
        keep = self.env['kormi.config'].sudo().get_singleton().ai_keep_days
        if keep:
            limit = fields.Datetime.now() - timedelta(days=keep)
            self.env['kormi.ai.conversation'].sudo().search([('last_at', '<', limit)]).unlink()
            self.env['kormi.ai.log'].sudo().search([('create_date', '<', limit)]).unlink()
