# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################
from email.policy import default

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class AuditManagement(models.Model):
    _name = 'dev.audit'
    _description = 'Dev Audit'
    _rec_name = 'audit_no'
    _order = 'plan_date desc, audit_no desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    audit_no = fields.Char(string='Audit #',
                           required=True,
                           copy=False,
                           readonly=True,
                           default=lambda self: _('New')
                           )

    category_id = fields.Many2one(
        'dev.audit.category',
        string='Category',
        required=True,
        tracking=True
    )

    audit_type_id = fields.Many2one(
        'dev.audit.type',
        string='Type',
        tracking=True,
        domain="[('category_id', '=', category_id)]"
    )
    # audit_type_id = fields.Many2many(
    #     'dev.audit.type',
    #     string='Type',
    #     tracking=True,
    #     domain="[('category_id', '=', category_id)]"
    # )

    # Dates
    plan_date = fields.Date('Plan Date', required=True, tracking=True)
    actual_date = fields.Date('Actual Date', tracking=True)
    expiry_date = fields.Date('Expiry Date', tracking=True)

    # Audit Details
    auditor_id = fields.Many2one(
        'res.users', string='Auditors'
    )

    auditors_ids = fields.Many2one('res.partner', string='Auditor')

    clause_ref_no = fields.Char(string='Clause Ref #')
    location_id = fields.Many2one('dev.location',string='Location')

    scope = fields.Text(string='Scope')
    auditee_ids = fields.Many2many('res.users', string='Auditee')
    auditees_ids = fields.Many2many('hr.department', string='Auditees')

    status = fields.Selection([
        ('draft', 'Draft'),
        ('planned', 'Planned'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
        ('closed', 'Closed'),
    ], string='Status', default='draft', required=True, tracking=True)

    notes = fields.Html(string='Notes')
    comment = fields.Text(string='Comment/Observation')
    # One2many Relations
    audit_schedule_ids = fields.One2many('dev.audit.schedule', 'audit_id', string='Audit Schedule')
    audit_checklist_ids = fields.One2many('dev.audit.checklist.line', 'audit_id', string='Audit Checklist')

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        index=True
    )
    action_item_ids = fields.One2many(
        'audit.action.item',
        'audit_id',
        string="Action Items"
    )

    def draft_state(self):
        self.status = 'draft'
    
    def planned_state(self):
        self.status = 'planned'
    
    def in_progress_state(self):
        self.status = 'in_progress'
    
    def done_state(self):
        self.status = 'completed'
    
    def cancelled_state(self):
        self.status = 'cancelled'
    
    def closed_state(self):
        self.status = 'closed'
    
    @api.constrains('plan_date', 'actual_date', 'expiry_date')
    def _check_expiry_date(self):
        for rec in self:
            if rec.expiry_date:
                if rec.plan_date and rec.expiry_date < rec.plan_date:
                    raise ValidationError("Expiry Date cannot be less than Planned Date.")

                if rec.actual_date and rec.expiry_date < rec.actual_date:
                    raise ValidationError("Expiry Date cannot be less than Actual Date.")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('audit_no', 'New') == 'New':
                vals['audit_no'] = self.env['ir.sequence'].next_by_code('dev.audit') or 'New'
        return super().create(vals_list)

    @api.onchange('audit_type_id')
    def _onchange_audit_type_id(self):
        if self.audit_type_id:
            self.audit_checklist_ids = [(5, 0, 0)]
            checklist_vals = []
            for template in self.audit_type_id.checklist_template_ids:
                checklist_vals.append((0, 0, {
                    'checklist_no': template.checklist_no,
                    'element': template.element,
                    'audit_type_id': self.audit_type_id.id,
                    'compliance': template.compliance,
                    'score': template.score,
                    'comment_observation': template.comment_observation,
                }))
            self.audit_checklist_ids = checklist_vals

class QHSEAuditChecklistTemplate(models.Model):
    _name = 'dev.audit.checklist'
    _description = 'Dev Audit Checklist Template'
    _order = 'checklist_no desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    audit_type_id = fields.Many2one('dev.audit.type', string='Audit Type', ondelete='cascade')
    checklist_no = fields.Char(string='Audit Code')
    element = fields.Text('Element', required=True, help='Audit element or requirement to be checked')
    compliance = fields.Selection([
        ('compliant', 'Compliant'),
        ('non_compliant', 'Non-Compliant'),
        ('partial', 'Partially Compliant'),
        ('na', 'Not Applicable'),
        ('pending', 'Pending Review'),
    ], string='Compliance', default='pending', tracking=True)

    score = fields.Selection([
        ('1', '1 - Poor'),
        ('2', '2 - Below Average'),
        ('3', '3 - Average'),
        ('4', '4 - Good'),
        ('5', '5 - Excellent'),
    ], string='Score (1-5)', tracking=True)

    comment_observation = fields.Text('Comment/Observation', help='Comments and observations from the audit')

class QHSEAuditChecklistLine(models.Model):
    _name = 'dev.audit.checklist.line'
    _description = 'Dev Audit Checklist Line'
    _order = 'checklist_no desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    audit_id = fields.Many2one('dev.audit', string='Audit', ondelete='cascade')
    audit_type_id = fields.Many2one('dev.audit.type', string='Audit Type', ondelete='cascade')
    checklist_no = fields.Char(string='Audit Code')
    element = fields.Text('Element', required=True, help='Audit element or requirement to be checked')

    compliance = fields.Selection([
        ('compliant', 'Compliant'),
        ('non_compliant', 'Non-Compliant'),
        ('partial', 'Partially Compliant'),
        ('na', 'Not Applicable'),
        ('pending', 'Pending Review'),
    ], string='Compliance', default='pending', tracking=True)

    score = fields.Selection([
        ('1', '1 - Poor'),
        ('2', '2 - Below Average'),
        ('3', '3 - Average'),
        ('4', '4 - Good'),
        ('5', '5 - Excellent'),
    ], string='Score (1-5)', tracking=True)

    comment_observation = fields.Text('Comment/Observation', help='Comments and observations from the audit')

class DevAuditSchedule(models.Model):
    _name = 'dev.audit.schedule'
    _description = 'Dev Audit Schedule'
    _order = 'schedule_no desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    audit_id = fields.Many2one('dev.audit', string='Audit', required=True, ondelete='cascade')
    schedule_no = fields.Char(
        string='Schedule #',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('New')
    )
    date = fields.Date('Date', required=True)
    time = fields.Float('Time', required=True, help='Time in hours (e.g. 14.5 = 2:30 PM)')
    area = fields.Char('Area', required=True, help='Area or department to be audited')
    ref_clauses = fields.Text('Ref Clauses', help='Reference clauses or standards')
    remarks = fields.Text('Remarks')

    working_status = fields.Selection([
        ('pending', 'Pending'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ], string='Working Status', default='pending', required=True, tracking=True)

    @api.model
    def create(self, vals_list):
        # Case 1: Single create → vals_list will be dict
        if isinstance(vals_list, dict):
            vals_list = [vals_list]

        for vals in vals_list:
            if vals.get('schedule_no', _('New')) == _('New'):
                vals['schedule_no'] = self.env['ir.sequence'].next_by_code('dev.audit.schedule') or _('New')

        records = super(DevAuditSchedule, self).create(vals_list)
        return records



class AuditActionItem(models.Model):
    _name = 'audit.action.item'
    _description = 'Audit Action Item'
    _order = 'id desc'
    _rec_name = 'action_number'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    action_number = fields.Char(string="Action Item #", required=True, copy=False, default="New", readonly=True)
    action_date = fields.Datetime(string="Date of Assigned", required=True, default=fields.Datetime.now)
    action_reason = fields.Char(string="Reason of Action Item")
    initiator_id = fields.Many2one('res.users', string="Initiator Name")
    department_id = fields.Many2one('hr.department', string="Department")
    action_taken = fields.Text(string="Action Taken")
    action_taken_by_id = fields.Many2one('res.users', string="Action Taken By")
    action_suggested_by = fields.Many2one('res.users', string="Suggested By")
    action_investigated = fields.Many2one('res.users', string="Investigated")
    analysis_date = fields.Datetime(string="Analysis Date")
    audit_action_item = fields.Text(string="Audit Action Item")
    target_date = fields.Datetime(string="Target Date")
    followup_id = fields.Many2one('res.users', string="Follow Up")
    status = fields.Selection([
        ('pending', 'Pending'),
        ('in_progress', 'In Progress'),
        ('complete', 'Complete'),
    ], string="Status", default='pending')
    close_date = fields.Datetime(string="Close Date")
    action_analysis_date = fields.Date(string="Action Analysis Date",tracking=True)
    audit_id = fields.Many2one(
        'dev.audit',
        string="Audit",
        ondelete="cascade"
    )

    @api.model
    def create(self, vals_list):
        if isinstance(vals_list, dict):
            vals_list = [vals_list]
        for vals in vals_list:
            if vals.get('action_number', 'New') == 'New':
                vals['action_number'] = self.env['ir.sequence'].next_by_code('audit.action.item') or 'New'

        return super(AuditActionItem, self).create(vals_list)



class DevAuditType(models.Model):
    _name = 'dev.audit.type'
    _description = 'Audit Type'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Audit Type', required=True)
    checklist_template_ids = fields.One2many('dev.audit.checklist', 'audit_type_id', string='Checklist Templates')
    category_id = fields.Many2one('dev.audit.category', string="Category", required=True)

class DevAuditCategory(models.Model):
    _name = 'dev.audit.category'
    _description = 'Audit Category'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string="Category", required=True)
    description = fields.Text(string="Description")
    type_ids = fields.One2many('dev.audit.type', 'category_id', string="Audit Types")

