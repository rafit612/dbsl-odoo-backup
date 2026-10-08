# -*- coding: utf-8 -*-
import logging
import re
import unicodedata

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .dotbd_voip_ai import _dotbd_voip_name_key

_logger = logging.getLogger(__name__)

MAX_OPEN_ENTRIES = 2000     # unresolved rows kept per company
GLOSSARY_LIMIT = 60         # resolved rows given to the assistant on a call


def _vocabulary_key(text):
    """Spelling-insensitive key: lower case, no punctuation, single spaces."""
    text = unicodedata.normalize('NFKC', str(text or '')).casefold()
    text = ''.join(char if char.isalnum() or char.isspace() or unicodedata.category(char).startswith('M')
                   else ' ' for char in text)
    return ' '.join(text.split())


def _vocabulary_sound_key(text):
    """Sound-alike key of the whole phrase, any script the module can romanise."""
    return ' '.join(filter(None, (_dotbd_voip_name_key(word) for word in _vocabulary_key(text).split())))


class DotbdVoipAIVocabulary(models.Model):
    _name = 'dotbd.voip.ai.vocabulary'
    _description = 'VoIP AI Spoken Vocabulary'
    _order = 'state, hit_count desc, id desc'
    _rec_name = 'heard'

    heard = fields.Char(string='What Was Heard', required=True,
                        help='The word or phrase as the caller said it, or as the assistant heard it.')
    heard_key = fields.Char(compute='_compute_keys', store=True, index=True)
    sound_key = fields.Char(compute='_compute_keys', store=True, index=True)
    meaning = fields.Char(string='What It Means',
                          help='The standard word, product name or code, contact name or department the '
                               'assistant should understand instead.')
    note = fields.Text(string='Guidance for the Assistant',
                       help='Optional: how to pronounce it, when it applies, or what to ask next.')
    kind = fields.Selection([
        ('word', 'Word or expression'), ('product', 'Product'), ('name', 'Person or company name'),
        ('department', 'Department'), ('other', 'Other'),
    ], default='word', required=True, string='Type')
    language = fields.Char(
        string='Language Code', default='auto', required=True,
        help='Use auto for any language, or a code such as en, bn, bn-BD, syl, ar, es.')
    state = fields.Selection([
        ('new', 'To Resolve'), ('resolved', 'Resolved'), ('ignored', 'Ignored'),
    ], default='new', required=True, index=True, string='Status')
    source = fields.Selection([
        ('assistant', 'Reported by the assistant'), ('lookup', 'Failed lookup'),
        ('staff', 'Added by staff'), ('import', 'Imported'),
    ], default='staff', required=True, readonly=True)
    guess = fields.Char(string='Assistant Guess', readonly=True)
    example = fields.Text(string='Where It Was Said', readonly=True,
                          help='The sentence from the call, to help you work out the meaning.')
    hit_count = fields.Integer(string='Times Heard', default=1, readonly=True, copy=False)
    last_heard = fields.Datetime(readonly=True, copy=False)
    call_id = fields.Many2one('dotbd.voip.call', string='Last Call', readonly=True, ondelete='set null')
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company,
                                 required=True, index=True)
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('heard_unique', 'UNIQUE(company_id, language, kind, heard_key)', 'This word is already in the vocabulary for this language and type.'),
    ]

    @api.depends('heard')
    def _compute_keys(self):
        for entry in self:
            entry.heard_key = _vocabulary_key(entry.heard)
            entry.sound_key = _vocabulary_sound_key(entry.heard)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals['language'] = (vals.get('language') or 'auto').strip() or 'auto'
            # An imported or typed row that already has its meaning is ready to use.
            if vals.get('meaning') and not vals.get('state'):
                vals['state'] = 'resolved'
        return super().create(vals_list)

    def action_resolve(self):
        for entry in self:
            if not (entry.meaning or '').strip():
                raise UserError(_('Fill in "What It Means" for "%s" first.', entry.heard))
        self.write({'state': 'resolved'})

    def action_ignore(self):
        self.write({'state': 'ignored'})

    def action_reopen(self):
        self.write({'state': 'new'})

    # ------------------------------------------------------------------
    # Used by the assistant
    # ------------------------------------------------------------------
    @api.model
    def _language_codes(self, language):
        code = (language or 'auto').strip().lower()
        return list(dict.fromkeys(['auto', code, code.split('-')[0]]))

    @api.model
    def _note(self, company, heard, kind='word', language='auto', call=None, example='',
              guess='', source='lookup'):
        """Remember something the assistant could not understand. Never raises."""
        heard = ' '.join(re.sub(r'[\x00-\x1f\x7f]', ' ', str(heard or '')).split())[:120]
        key = _vocabulary_key(heard)
        if len(key) < 2 or not company:
            return self.browse()
        language = (language or 'auto').strip().lower() or 'auto'
        try:
            with self.env.cr.savepoint():
                Vocabulary = self.sudo().with_context(active_test=False)
                entry = Vocabulary.search([
                    ('company_id', '=', company.id), ('kind', '=', kind), ('heard_key', '=', key),
                    ('language', 'in', self._language_codes(language))], limit=1)
                values = {'last_heard': fields.Datetime.now(), 'call_id': call.id if call else False}
                if entry:
                    values['hit_count'] = entry.hit_count + 1
                    if example and entry.state == 'new':
                        values['example'] = example[:500]
                    entry.write(values)
                    return entry
                if Vocabulary.search_count([('company_id', '=', company.id),
                                            ('state', '=', 'new')]) >= MAX_OPEN_ENTRIES:
                    return self.browse()
                return Vocabulary.create({
                    **values, 'heard': heard, 'kind': kind, 'language': language, 'state': 'new',
                    'source': source, 'guess': (guess or '')[:120], 'example': (example or '')[:500],
                    'company_id': company.id})
        except Exception:  # a vocabulary note must never break a live call
            _logger.warning('Could not save an unclear phrase', exc_info=True)
            return self.browse()

    @api.model
    def _meaning(self, company, heard, kinds=None, language='auto'):
        """The resolved meaning of a phrase, matched by spelling first, then by sound."""
        key = _vocabulary_key(heard)
        if len(key) < 2 or not company:
            return ''
        domain = [('company_id', '=', company.id), ('state', '=', 'resolved'), ('meaning', '!=', False),
                  ('language', 'in', self._language_codes(language))]
        if kinds:
            domain.append(('kind', 'in', list(kinds)))
        Vocabulary = self.sudo()
        entry = Vocabulary.search(domain + [('heard_key', '=', key)], limit=1)
        sound = _vocabulary_sound_key(heard)
        if not entry and len(sound) >= 3:
            entry = Vocabulary.search(domain + [('sound_key', '=', sound)], limit=1)
        if entry:
            try:
                with self.env.cr.savepoint():
                    entry.write({'hit_count': entry.hit_count + 1, 'last_heard': fields.Datetime.now()})
            except Exception:
                _logger.debug('Vocabulary hit not counted', exc_info=True)
        return (entry.meaning or '').strip()

    @api.model
    def _glossary(self, company, language='auto'):
        """Instruction text listing the resolved vocabulary for a call."""
        entries = self.sudo().search([
            ('company_id', '=', company.id), ('state', '=', 'resolved'), ('meaning', '!=', False),
            ('language', 'in', self._language_codes(language))],
            order='hit_count desc, id desc', limit=GLOSSARY_LIMIT)
        if not entries:
            return ''
        lines = []
        for entry in entries:
            line = f'"{entry.heard}" means "{entry.meaning}"'
            if entry.note:
                line += f' ({" ".join(entry.note.split())[:160]})'
            lines.append(line)
        return ('Company vocabulary approved by the administrator. When the caller says one of these '
                'words or something that sounds like it, understand it as the given meaning and use the '
                'meaning in every tool call: ' + '; '.join(lines) + '. ')
