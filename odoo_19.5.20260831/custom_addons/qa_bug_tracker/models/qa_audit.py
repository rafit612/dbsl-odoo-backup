# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

AUDIT_STATE = [
    ('draft', 'Draft'),
    ('in_review', 'Under Review'),
    ('approved', 'Approved'),
    ('cancelled', 'Cancelled'),
]

CONCERN_LEVEL = [
    ('none', 'None'),
    ('minor', 'Minor Concern'),
    ('major', 'Major Concern'),
]

MEETS_STANDARD = [
    ('yes', 'Yes'),
    ('no', 'No'),
    ('partial', 'Partially'),
    ('na', 'N/A'),
]


class QaAudit(models.Model):
    _name = 'qa.audit'
    _description = 'QA Audit'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date_audit desc, id desc'
    _rec_name = 'display_name'

    # ── Identity ─────────────────────────────────────────────────────
    audit_id = fields.Char(
        string='Audit ID', readonly=True, copy=False,
        default='New', index=True,
    )
    name = fields.Char(
        string='Audit Title', required=True, tracking=True,
    )
    display_name = fields.Char(compute='_compute_display_name', store=True)
    active = fields.Boolean(default=True)

    # ── Context ───────────────────────────────────────────────────────
    project_id = fields.Many2one(
        'project.project', string='Project / Department',
        tracking=True, index=True,
    )
    test_run_id = fields.Many2one(
        'qa.test.run', string='Related Test Run',
        tracking=True,
        domain="[('project_id', '=', project_id)]",
    )
    audit_scope = fields.Text(
        string='Scope',
        help="What processes, systems, or deliverables are covered by this audit.",
    )
    audit_purpose = fields.Text(
        string='Purpose',
        help="Why this audit is being conducted.",
    )
    date_audit = fields.Date(
        string='Audit Date', default=fields.Date.today,
        required=True, tracking=True,
    )

    # ── People ────────────────────────────────────────────────────────
    auditor_id = fields.Many2one(
        'res.users', string='Prepared By (Auditor)',
        default=lambda self: self.env.user,
        required=True, tracking=True,
        domain="[('share', '=', False)]",
    )
    approved_by_id = fields.Many2one(
        'res.users', string='Approved By',
        readonly=True, tracking=True,
        domain="[('share', '=', False)]",
    )
    date_approved = fields.Datetime(string='Approval Date', readonly=True, copy=False)

    # ── State ─────────────────────────────────────────────────────────
    state = fields.Selection(
        AUDIT_STATE, string='Status', default='draft',
        required=True, tracking=True,
    )

    # ── Checklist Items ───────────────────────────────────────────────
    item_ids = fields.One2many(
        'qa.audit.item', 'audit_id', string='Audit Checklist',
    )

    # ── Computed Scores ───────────────────────────────────────────────
    total_score = fields.Integer(
        string='Total Score', compute='_compute_scores', store=True,
    )
    max_score = fields.Integer(
        string='Max Possible Score', compute='_compute_scores', store=True,
    )
    average_score = fields.Float(
        string='Average Score', compute='_compute_scores', store=True,
        digits=(5, 2),
    )
    score_percentage = fields.Float(
        string='Score (%)', compute='_compute_scores', store=True,
        digits=(5, 1),
    )
    items_count = fields.Integer(
        string='Total Items', compute='_compute_scores', store=True,
    )
    major_concerns_count = fields.Integer(
        string='Major Concerns', compute='_compute_scores', store=True,
    )
    minor_concerns_count = fields.Integer(
        string='Minor Concerns', compute='_compute_scores', store=True,
    )
    meets_standards_count = fields.Integer(
        string='Meets Standards', compute='_compute_scores', store=True,
    )

    # ── Results & Recommendations ─────────────────────────────────────
    conclusions = fields.Html(
        string='Conclusions',
        help="Overall findings from this audit.",
    )
    recommendations = fields.Html(
        string='Recommended Actions',
        help="Specific corrective or improvement actions recommended.",
    )
    concerns = fields.Html(
        string='Concerns',
        help="Issues or risks that require attention.",
    )

    # ── Version History ───────────────────────────────────────────────
    version = fields.Char(string='Version', default='1.0')

    # ══════════════════════════════════════════════════════════════════
    #  COMPUTES
    # ══════════════════════════════════════════════════════════════════

    @api.depends('audit_id', 'name')
    def _compute_display_name(self):
        for audit in self:
            if audit.audit_id and audit.audit_id != 'New':
                audit.display_name = f"[{audit.audit_id}] {audit.name or ''}"
            else:
                audit.display_name = audit.name or ''

    @api.depends('item_ids', 'item_ids.score', 'item_ids.concern_level', 'item_ids.meets_standard')
    def _compute_scores(self):
        for audit in self:
            items = audit.item_ids.filtered(lambda i: i.meets_standard != 'na')
            all_items = audit.item_ids
            count = len(items)
            total = sum(items.mapped('score'))
            max_possible = count * 5
            audit.items_count = len(all_items)
            audit.total_score = total
            audit.max_score = max_possible
            audit.average_score = (total / count) if count else 0.0
            audit.score_percentage = (total / max_possible * 100.0) if max_possible else 0.0
            audit.major_concerns_count = len(all_items.filtered(lambda i: i.concern_level == 'major'))
            audit.minor_concerns_count = len(all_items.filtered(lambda i: i.concern_level == 'minor'))
            audit.meets_standards_count = len(all_items.filtered(lambda i: i.meets_standard == 'yes'))

    # ══════════════════════════════════════════════════════════════════
    #  CRUD
    # ══════════════════════════════════════════════════════════════════

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('audit_id', 'New') == 'New':
                vals['audit_id'] = self.env['ir.sequence'].next_by_code('qa.audit') or 'New'
        return super().create(vals_list)

    # ══════════════════════════════════════════════════════════════════
    #  ACTIONS
    # ══════════════════════════════════════════════════════════════════

    def action_submit_for_review(self):
        self.write({'state': 'in_review'})

    def action_approve(self):
        self.write({
            'state': 'approved',
            'approved_by_id': self.env.user.id,
            'date_approved': fields.Datetime.now(),
        })

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset_to_draft(self):
        self.write({'state': 'draft', 'approved_by_id': False, 'date_approved': False})

    def action_print_audit_report(self):
        return self.env.ref('qa_bug_tracker_v18.action_report_qa_audit').report_action(self)


class QaAuditItem(models.Model):
    _name = 'qa.audit.item'
    _description = 'QA Audit Checklist Item'
    _order = 'sequence, id'

    audit_id = fields.Many2one(
        'qa.audit', string='Audit', required=True, ondelete='cascade',
    )
    sequence = fields.Integer(string='#', default=10)

    # ── Question ──────────────────────────────────────────────────────
    ref_no = fields.Char(string='Ref No.', placeholder="e.g. QA-001")
    question = fields.Text(
        string='Audit Question / Criteria', required=True,
        help="The checklist question or quality criterion being evaluated.",
    )
    category = fields.Char(
        string='Category',
        help="Grouping label e.g. Test Planning, Execution, Documentation, Automation",
    )

    # ── Scoring (1-5 as per audit template) ───────────────────────────
    score = fields.Integer(
        string='Score (1–5)', default=3,
        help="1 = Very Poor  |  2 = Poor  |  3 = Acceptable  |  4 = Good  |  5 = Excellent",
    )
    meets_standard = fields.Selection(
        MEETS_STANDARD, string='Meets Standards', default='yes',
    )
    concern_level = fields.Selection(
        CONCERN_LEVEL, string='Concern Level', default='none',
    )

    # ── Findings ──────────────────────────────────────────────────────
    improvement_opportunity = fields.Text(
        string='Opportunities for Improvement',
        help="What could be improved even if the standard is met.",
    )
    notes = fields.Text(
        string='Notes / Evidence',
        help="Observations, evidence reviewed, or context for the score.",
    )
    recommendation = fields.Text(
        string='Recommendation',
        help="Specific action recommended based on this finding.",
    )

    @api.constrains('score')
    def _check_score_range(self):
        for item in self:
            if not (1 <= item.score <= 5):
                raise ValidationError(_("Score must be between 1 and 5."))
