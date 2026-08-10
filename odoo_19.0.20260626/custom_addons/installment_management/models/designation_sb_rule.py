# -*- coding: utf-8 -*-

from odoo import _, api, fields, models


class DesignationSbRule(models.Model):
    """Special Bonus rate per (designation × project), mirroring
    ``designation.commission.rule``'s (designation, project) key and
    ``find_rule`` resolution — but as a single flat rate, not a rule+line
    pair, since SB has no payment-type or product/category scope variation.

    This is the designation's TOTAL Special Bonus percent — to be divided
    equally among however many SB-eligible employees of this designation
    exist on a given sale's referral chain (see
    ``mlm.commission.engine.generate_sb_lines``). It does not replace the
    per-sale "Total SB Bonus %" ceiling (``sb_percent``/``sb_renewal_percent``
    on investment.record/installment.plan, still configured on
    project/product) — the sum of every designation's rate here is only
    checked against that ceiling as a non-blocking, informational warning
    (see project.project/product.template's ``sb_designation_status``).
    """

    _name = 'designation.sb.rule'
    _description = 'Special Bonus Rule (per Designation × Project)'
    _order = 'sequence, designation_level_id'
    _inherit = ['mail.thread']

    name = fields.Char(string='Rule Name', compute='_compute_name', store=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    designation_level_id = fields.Many2one(
        'hr.job', string='Designation', required=True, index=True, tracking=True,
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        domain="[('is_real_estate', '=', True)]",
        help='Leave blank to apply globally; set to scope to a specific project.',
        index=True,
    )

    sb_rate = fields.Float(
        string='Special Bonus % (Year 1)', digits='Commission Rate',
        help='This designation\'s TOTAL Special Bonus percent for Year 1 — '
             'split equally among however many SB-eligible employees of this '
             'designation exist on a given sale\'s chain, not a per-person rate.',
    )
    sb_renewal_rate = fields.Float(
        string='Special Bonus % (Year 2 Onward)', digits='Commission Rate',
        help='This designation\'s TOTAL Special Bonus percent from Year 2 '
             'onward (investment renewals). Installment plans have no '
             'renewal concept and always use the Year 1 rate above.',
    )

    company_id = fields.Many2one(
        'res.company', default=lambda self: self.env.company, required=True,
    )
    currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id',
    )

    note = fields.Html()

    _designation_project_uniq = models.Constraint(
        'UNIQUE(designation_level_id, project_id, company_id)',
        'A designation can only have one Special Bonus rule per project (or one global rule).',
    )

    @api.depends('designation_level_id', 'project_id')
    def _compute_name(self):
        for rule in self:
            base = rule.designation_level_id.name or _('Unnamed')
            if rule.project_id:
                rule.name = f"{base} — {rule.project_id.name}"
            else:
                rule.name = f"{base} — Global"

    @api.model
    def find_rule(self, designation_level, project):
        """Find the most-specific applicable SB rule. Project-specific beats global."""
        if not designation_level:
            return self.browse()
        rule = self.search([
            ('designation_level_id', '=', designation_level.id),
            ('project_id', '=', project.id if project else False),
            ('active', '=', True),
        ], limit=1)
        if rule:
            return rule
        return self.search([
            ('designation_level_id', '=', designation_level.id),
            ('project_id', '=', False),
            ('active', '=', True),
        ], limit=1)

    @api.model
    def _sb_percent_total_for_project(self, project, renewal=False):
        """Sum of every designation's effective SB rate for ``project`` (a
        project-specific rule wins over the global fallback for that
        designation, same resolution as ``find_rule``). Used ONLY for the
        non-blocking balance status shown on project/product — never a hard
        constraint."""
        if not project:
            return 0.0
        Rule = self.sudo()
        global_rules = Rule.search([('project_id', '=', False), ('active', '=', True)])
        project_rules = Rule.search([('project_id', '=', project.id), ('active', '=', True)])
        by_designation = {rule.designation_level_id.id: rule for rule in global_rules}
        by_designation.update({rule.designation_level_id.id: rule for rule in project_rules})
        field = 'sb_renewal_rate' if renewal else 'sb_rate'
        return sum(rule[field] or 0.0 for rule in by_designation.values())
