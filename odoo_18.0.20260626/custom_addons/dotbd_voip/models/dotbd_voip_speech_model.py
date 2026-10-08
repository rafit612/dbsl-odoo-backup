# -*- coding: utf-8 -*-
"""What each AI provider line is used for, and which of its models.

* Jobs ("Used For"): the admin picks, per line, which jobs it does, among
  the ones its provider can do. Odoo only asks a line for its ticked jobs,
  in line order, so a later line is the fallback of an earlier one.
* Models: one row per model, each with an on/off switch. Model detection
  keeps every usable model it finds and switches on the best few; the
  admin can switch others on, reorder them, or add a model by name. A
  switched-off model stays off when the models are detected again.
"""
from odoo import api, fields, models

from .dotbd_voip_speech_profile import MODEL_JOBS, MODELS_PER_TASK, TASKS

MODEL_TASKS = [
    ('text', 'Text'), ('transcribe', 'Transcription'), ('speech', 'Voice'), ('live', 'Live Call'),
]


class DotbdVoipAiJob(models.Model):
    _name = 'dotbd.voip.ai.job'
    _description = 'AI Job'
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True, readonly=True)
    sequence = fields.Integer(default=10)
    description = fields.Char(translate=True)

    _sql_constraints = [
        ('code_unique', 'UNIQUE(code)', 'Each AI job exists once.'),
    ]


class DotbdVoipSpeechModel(models.Model):
    _name = 'dotbd.voip.speech.model'
    _description = 'AI Model'
    _order = 'profile_id, task, sequence, id'

    profile_id = fields.Many2one('dotbd.voip.speech.profile', string='AI Provider', required=True,
                                 ondelete='cascade', index=True)
    company_id = fields.Many2one(related='profile_id.company_id', store=True, index=True)
    provider = fields.Selection(related='profile_id.provider')
    task = fields.Selection(MODEL_TASKS, string='Job', required=True, default='text')
    name = fields.Char(string='Model', required=True)
    sequence = fields.Integer(default=100, help='Odoo tries the switched-on models in this order.')
    enabled = fields.Boolean(string='In Use', default=True)
    retry_after = fields.Datetime(string='Resting Until', readonly=True, copy=False,
                                  help='This model reached its quota or rate limit; the other models '
                                       'of the provider are used until then.')
    failure_kind = fields.Selection([('quota', 'Quota exceeded'), ('rate_limit', 'Rate limited')],
                                    string='Last Limit', readonly=True, copy=False)
    auto = fields.Boolean(string='Detected', readonly=True,
                          help='Found by model detection. Models you add yourself are kept '
                               'when the models are detected again.')

    _sql_constraints = [
        ('model_unique', 'UNIQUE(profile_id, task, name)', 'Each model is listed once per job.'),
    ]


class DotbdVoipSpeechProfile(models.Model):
    _inherit = 'dotbd.voip.speech.profile'

    job_ids = fields.Many2many(
        'dotbd.voip.ai.job', 'dotbd_voip_speech_profile_job_rel', 'profile_id', 'job_id',
        string='Used For', domain="[('id', 'in', allowed_job_ids)]",
        help='Jobs this line does. Odoo asks the lines in order, so a later line with the '
             'same job is the fallback when an earlier one fails or reaches its limit.')
    allowed_job_ids = fields.Many2many('dotbd.voip.ai.job', compute='_compute_allowed_job_ids')
    model_ids = fields.One2many('dotbd.voip.speech.model', 'profile_id', string='Models')

    @api.depends('provider')
    def _compute_allowed_job_ids(self):
        jobs = self.env['dotbd.voip.ai.job'].sudo().search([])
        for line in self:
            line.allowed_job_ids = jobs.filtered(lambda job: job.code in TASKS.get(line.provider, ()))

    @api.depends('job_ids')
    def _compute_capabilities(self):
        for line in self:
            line.capabilities = ', '.join(line.job_ids.mapped('name'))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines.filtered(lambda line: not line.job_ids)._set_default_jobs()
        lines._sync_model_lines()
        return lines

    def write(self, vals):
        result = super().write(vals)
        if 'provider' in vals:
            self._set_default_jobs()
        if 'job_ids' in vals:
            # Keep only jobs the provider can do.
            for line in self:
                wrong = line.job_ids - line.allowed_job_ids
                if wrong:
                    super(DotbdVoipSpeechProfile, line).write({'job_ids': [(3, job.id) for job in wrong]})
        if any(f'{task}_models' in vals for task in MODEL_JOBS):
            self._sync_model_lines()
        return result

    def _set_default_jobs(self):
        """Every job the provider can do, except that voice providers do not
        place automated calls unless the admin ticks it (Vapi does that)."""
        for line in self:
            jobs = line.allowed_job_ids
            if line.provider != 'vapi':
                jobs = jobs.filtered(lambda job: job.code != 'phone_agent')
            super(DotbdVoipSpeechProfile, line).write({'job_ids': [(6, 0, jobs.ids)]})

    def _fill_default_models(self, force=False):
        super()._fill_default_models(force=force)
        self._sync_model_lines()

    def _detect_models(self):
        super()._detect_models()
        self._sync_model_lines()

    def _sync_model_lines(self):
        """Mirror the detected lists into rows. New detected rows are switched
        on for the best few only; existing rows keep their switch and order;
        rows the admin added stay."""
        Model = self.env['dotbd.voip.speech.model'].sudo()
        for line in self.sudo():
            existing = {(row.task, row.name): row for row in line.model_ids}
            wanted = set()
            for task in MODEL_JOBS:
                names = [n.strip() for n in (line[f'{task}_models'] or '').split(',') if n.strip()]
                for position, name in enumerate(dict.fromkeys(names)):
                    wanted.add((task, name))
                    row = existing.get((task, name))
                    if row:
                        if not row.auto:
                            row.auto = True
                    else:
                        Model.create({'profile_id': line.id, 'task': task, 'name': name, 'auto': True,
                                      'sequence': position, 'enabled': position < MODELS_PER_TASK})
            stale = [row.id for key, row in existing.items() if row.auto and key not in wanted]
            if stale:
                Model.browse(stale).unlink()

    def _models(self, task, include_resting=False):
        self.ensure_one()
        if task == 'phone_agent':
            if self.provider == 'vapi':
                return super()._models(task, include_resting)
            # Voice providers place the call through the managed Asterisk line.
            return [''] if self.env['dotbd.voip.provider'].sudo().search_count([
                ('company_id', 'in', (self.company_id.id, False)), ('pbx_managed', '=', True),
                ('trunk_host', '!=', False)]) else []
        rows = self.sudo().model_ids.filtered(lambda r: r.task == task)
        if not rows:
            return super()._models(task, include_resting)
        rows = rows.filtered('enabled')
        if not include_resting:
            now = fields.Datetime.now()
            rows = rows.filtered(lambda r: not r.retry_after or r.retry_after <= now)
        return rows.sorted(lambda r: (r.sequence, r.id)).mapped('name')
