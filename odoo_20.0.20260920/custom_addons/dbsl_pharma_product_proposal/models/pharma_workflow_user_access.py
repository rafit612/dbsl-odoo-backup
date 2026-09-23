# -*- coding: utf-8 -*-
from odoo import fields, models

class PharmaWorkflowUserAccess(models.Model):
    _name = 'pharma.workflow.user.access'
    _description = 'Per-Workflow User Access Control'

    workflow_id = fields.Many2one('pharma.proposal.workflow', string='Workflow', required=True, ondelete='cascade')
    user_id = fields.Many2one('res.users', string='Assigned User', required=True)
    
    access_level = fields.Selection([
        ('view_only', 'View Only'),
        ('editor', 'Editor'),
        ('approver', 'Approver')
    ], string='Access Level', required=True, default='view_only')
    
    assigned_by = fields.Many2one('res.users', string='Assigned By', default=lambda self: self.env.user.id, readonly=True)
    assigned_date = fields.Datetime(string='Assigned Date', default=fields.Datetime.now, readonly=True)

    _unique_user_workflow = models.Constraint(
        'unique(workflow_id, user_id)',
        "A user can only be assigned to a workflow once!",
    )
