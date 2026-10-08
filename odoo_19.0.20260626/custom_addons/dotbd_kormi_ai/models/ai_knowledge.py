# -*- coding: utf-8 -*-
"""What the administrator teaches the assistant.

* Rules — always followed ("Never show salaries to managers", "Answer in
  Bangla when asked in Bangla").
* Skills — how to handle a kind of request ("Monthly attendance report:
  use the attendance tool for the whole month, then list the late ones").
* Policies and references — company documents (typed in, or a PDF / text
  file). The assistant searches them and names the document it used.

Each item has an audience, so HR-only documents never reach a manager.
Only Kormi administrators create or edit them.
"""
import base64
import io
import logging
import re

from odoo import api, fields, models

from odoo.addons.dotbd_kormi_hr.models._access_setup import ensure_access_rules

_logger = logging.getLogger(__name__)

MAX_TEXT = 200000
SNIPPET = 1500
KNOWLEDGE_ACCESS = [
    ('kormi.ai.knowledge', 'kormi.ai.knowledge admin', 'dotbd_kormi_hr.group_kormi_admin',
     'crud', None),
    ('kormi.ai.knowledge', 'kormi.ai.knowledge officer', 'dotbd_kormi_hr.group_kormi_officer',
     'r', None),
]
AUDIENCES = [
    ('all', 'Everyone who may use the assistant'),
    ('managers', 'Managers, HR and administrators'),
    ('hr', 'HR and administrators only'),
]


def _raw(value):
    """File bytes from a Binary field: Odoo 20 hands a BinaryValue (raw bytes
    in .content), 18 and 19 base64."""
    content = getattr(value, 'content', None)
    if content is not None:
        return content
    return base64.b64decode(value)


def _pdf_text(raw):
    try:
        from odoo.tools.pdf import PdfReader
        reader = PdfReader(io.BytesIO(raw))
        return '\n'.join((page.extract_text() or '') for page in reader.pages)
    except Exception as exc:  # a scanned or broken PDF must not block saving
        _logger.info('kormi ai: no text from PDF (%s)', exc)
        return ''


class KormiAiKnowledge(models.Model):
    _name = 'kormi.ai.knowledge'
    _description = 'kormiDotHRM AI Knowledge'
    _order = 'kind, sequence, id'

    name = fields.Char(required=True)
    kind = fields.Selection([
        ('rule', 'Rule'),
        ('skill', 'Skill'),
        ('policy', 'Policy'),
        ('reference', 'Reference'),
    ], required=True, default='policy')
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    audience = fields.Selection(AUDIENCES, required=True, default='all')
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company,
                                 help='Empty: every company.')
    content = fields.Text(help='Rules and skills: the instruction. Policies and references: '
                               'the text, or leave empty and upload a file.')
    file = fields.Binary(attachment=True, help='PDF or plain text.')
    file_name = fields.Char()
    file_text = fields.Text('Text read from the file', compute='_compute_file_text', store=True)
    size = fields.Integer('Characters', compute='_compute_size')

    def _register_hook(self):
        super()._register_hook()
        ensure_access_rules(self.env, KNOWLEDGE_ACCESS)

    @api.depends('file', 'file_name')
    def _compute_file_text(self):
        for item in self:
            text = ''
            if item.file:
                raw = _raw(item.with_context(bin_size=False).file)
                if raw[:4] == b'%PDF' or (item.file_name or '').lower().endswith('.pdf'):
                    text = _pdf_text(raw)
                else:
                    text = raw.decode('utf-8', errors='ignore')
            item.file_text = text[:MAX_TEXT]

    @api.depends('content', 'file_text')
    def _compute_size(self):
        for item in self:
            item.size = len(item._text())

    def _text(self):
        return '\n\n'.join(p for p in ((self.content or '').strip(), (self.file_text or '').strip()) if p)

    # ── what the assistant may use ──────────────────────────────────────────
    @api.model
    def _audiences(self, role):
        if role in ('kormiDotHRM administrator', 'HR officer'):
            return ['all', 'managers', 'hr']
        return ['all', 'managers']

    @api.model
    def _visible(self, role, kinds):
        company = self.env.company
        return self.sudo().search([
            ('kind', 'in', kinds), ('audience', 'in', self._audiences(role)),
            ('company_id', 'in', [False, company.id])])

    @api.model
    def search_documents(self, role, query, limit=3):
        """The best-matching policies and references, with a snippet around
        the words asked about. Plain keyword scoring — documents are few."""
        words = [w for w in re.findall(r'\w+', (query or '').lower()) if len(w) > 2]
        results = []
        for doc in self._visible(role, ['policy', 'reference']):
            text = doc._text()
            lower = text.lower()
            score = sum(lower.count(w) for w in words) + 5 * sum(
                w in (doc.name or '').lower() for w in words)
            if not words:
                score = 1
            if score <= 0:
                continue
            first = min([lower.find(w) for w in words if lower.find(w) >= 0] or [0])
            start = max(0, first - SNIPPET // 3)
            results.append((score, {
                'document_id': doc.id, 'title': doc.name, 'kind': doc.kind,
                'text': text[start:start + SNIPPET]}))
        results.sort(key=lambda r: -r[0])
        return [r for _s, r in results[:limit]]
