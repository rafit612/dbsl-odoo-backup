# -*- coding: utf-8 -*-
from odoo import fields, models

class PharmaProposalStage(models.Model):
    _name = 'pharma.proposal.stage'
    _description = 'Pharmaceutical Proposal Stage'
    _order = 'workflow_id, sequence, id'

    name = fields.Char(string='Stage Name', required=True)
    sequence = fields.Integer(string='Sequence', default=10)
    workflow_id = fields.Many2one('pharma.proposal.workflow', string='Workflow', required=True, ondelete='cascade')

    is_starting = fields.Boolean(string='Is Starting Gate', default=False)
    is_approved = fields.Boolean(string='Is Final Target Gate', default=False)
    is_cancelled = fields.Boolean(string='Is Cancelled/Rejected Stage', default=False)
    fold = fields.Boolean('Folded in Kanban', default=False)
    color = fields.Integer(string='Color Index', default=0)

    # Point 7 - eCTD module awareness per stage
    ectd_module = fields.Selection([
        ('module1', 'Module 1: Regional Admin Info'),
        ('module2', 'Module 2: Summaries (QSE)'),
        ('module3', 'Module 3: Quality (CMC)'),
        ('module4', 'Module 4: Non-clinical Study Reports'),
        ('module5', 'Module 5: Clinical Study Reports'),
        ('none', 'Not eCTD Related / General')
    ], string='Related eCTD Module', default='none',
       help='Which eCTD module is targeted at this stage.')

    estimated_days = fields.Integer(string='Estimated Days', default=0,
                                    help='Typical number of calendar days spent at this stage.')
    description = fields.Text(string='Stage Description',
                              help='Describe what happens at this stage.')
    required_documents = fields.Text(string='Required Documents',
                                     help='List of documents required at this stage.')
    approver_id = fields.Many2one(
        'res.users', string='Primary Approver',
        help='Primary user responsible for approving this stage. Used for notifications and access validation.'
    )
    approver_user_ids = fields.Many2many(
        'res.users', string='Authorized Approvers',
        help='All users who can approve proposals at this stage. Leave empty to allow any module user.'
    )
    mail_template_id = fields.Many2one(
        'mail.template', string='Email Notification Template',
        domain=[('model', '=', 'pharma.product.proposal')],
        help='Email template sent when a proposal enters this stage.'
    )
