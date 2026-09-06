# -*- coding: utf-8 -*-
from odoo import api, fields, models

class PharmaProposalWorkflow(models.Model):
    _name = 'pharma.proposal.workflow'
    _description = 'Pharmaceutical Proposal Workflow'
    _order = 'sequence, name'

    name = fields.Char(string='Workflow Name', required=True)
    code = fields.Char(string='Workflow Code', help='Short identifier, e.g. FDA, EMA, DGDS.')
    country_code = fields.Char(string='Country Code')
    description = fields.Text(string='Description')
    pathway_type = fields.Selection([
        ('direct', 'Direct Route'),
        ('reliance', 'Reliance Pathway'),
        ('custom', 'Custom / National Route'),
    ], string='Pathway Type', default='direct')
    standard_tier = fields.Selection([
        ('tier1', 'Tier 1 - Direct Route (Innovation Leaders)'),
        ('tier2', 'Tier 2 - ICH Members/Observers'),
        ('tier3', 'Tier 3 - Regional Harmonization Blocs'),
        ('tier4', 'Tier 4 - Reliance Markets'),
    ], string='Standard Tier', required=True, default='tier1')
    regulatory_body = fields.Char(string='Regulatory Body')
    
    stage_ids = fields.One2many(
        comodel_name='pharma.proposal.stage',
        inverse_name='workflow_id',
        string='Stages',
        copy=True
    )
    user_access_ids = fields.One2many(
        comodel_name='pharma.workflow.user.access',
        inverse_name='workflow_id',
        string='Assigned Users'
    )
    
    sequence = fields.Integer(string='Sequence', default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    
    # Timeline Configurations (Point 5)
    typical_timeline = fields.Char(string='Standard Review Timeline', help='e.g., 10 months, 210 days')
    priority_timeline = fields.Char(string='Priority Review Timeline', help='e.g., 6 months, 150 days')
    ectd_mandatory = fields.Boolean(string='eCTD Format Mandatory', default=True)
    
    # Expedited Pathway Flags (Point 6)
    is_fast_track = fields.Boolean(string='Fast Track eligible')
    is_breakthrough = fields.Boolean(string='Breakthrough Therapy eligible')
    is_accelerated = fields.Boolean(string='Accelerated Approval eligible')
    is_prime = fields.Boolean(string='PRIME (Priority Medicines) eligible')
    is_sakigake = fields.Boolean(string='Sakigake eligible')
    is_project_orbis = fields.Boolean(string='Project Orbis eligible')
    is_access_consortium = fields.Boolean(string='Access Consortium eligible')

    @api.model_create_multi
    def create(self, vals_list):
        workflows = super().create(vals_list)
        # Skip auto-stage creation during module install/update (data XML defines its own stages)
        if not self.env.context.get('install_mode') and not self.env.context.get('no_auto_stages'):
            for workflow in workflows:
                self._create_universal_5_gates(workflow)
        return workflows

    def _create_universal_5_gates(self, workflow):
        """Point 1: Every workflow MUST have these 5 universal gates."""
        universal_stages = [
            {'name': 'Preclinical Research', 'sequence': 10, 'is_starting': True},
            {'name': 'IND/CTA Filing', 'sequence': 20, 'ectd_module': 'module1'},
            {'name': 'Clinical Trials Phase I-III', 'sequence': 30, 'ectd_module': 'module5'},
            {'name': 'NDA/MAA Submission', 'sequence': 40, 'ectd_module': 'module2'},
            {'name': 'Post-Market Surveillance (Phase IV)', 'sequence': 50, 'is_approved': True},
        ]
        for stage in universal_stages:
            stage['workflow_id'] = workflow.id
            self.env['pharma.proposal.stage'].create(stage)

    def write(self, vals):
        # Admin can edit structure. Manager cannot. Handled by record rules/groups.
        return super().write(vals)
