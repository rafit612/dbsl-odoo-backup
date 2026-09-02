# -*- coding: utf-8 -*-

from odoo import _, api, fields, models


class PromotionLog(models.Model):
    _name = 'promotion.log'
    _description = 'Promotion Audit Log'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'

    name = fields.Char(compute='_compute_name', store=True)

    employee_id = fields.Many2one('hr.employee', required=True, index=True, tracking=True)

    # Multi-company (v19.0.2.1.94): the log follows the employee promoted.
    company_id = fields.Many2one(
        'res.company', string='Company', related='employee_id.company_id',
        store=True, index=True, readonly=True)
    from_designation_id = fields.Many2one('hr.job', string='From')
    to_designation_id = fields.Many2one('hr.job', string='To')
    triggered_by_rule_id = fields.Many2one('promotion.rule', string='Triggered by Rule')

    promoted_on = fields.Datetime(default=fields.Datetime.now, tracking=True)
    plots_at_promotion = fields.Integer(string='Plots Sold at Promotion')

    state = fields.Selection([
        ('pending_approval', 'Pending Approval'),
        ('applied', 'Applied'),
        ('rejected', 'Rejected'),
    ], default='pending_approval', tracking=True)

    approved_by = fields.Many2one('res.users')
    note = fields.Html()

    @api.depends('employee_id', 'from_designation_id', 'to_designation_id')
    def _compute_name(self):
        for log in self:
            log.name = '%s: %s → %s' % (
                log.employee_id.name or '?',
                log.from_designation_id.name or '?',
                log.to_designation_id.name or '?',
            )

    def action_approve(self):
        for log in self:
            if log.state != 'pending_approval':
                continue
            log.employee_id.job_id = log.to_designation_id.id
            log.write({'state': 'applied', 'approved_by': self.env.uid})
            log.message_post(body=_('Promotion approved and applied.'))

    def action_reject(self):
        self.write({'state': 'rejected', 'approved_by': self.env.uid})
