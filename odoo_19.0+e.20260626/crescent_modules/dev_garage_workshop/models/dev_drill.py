# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################
from odoo import models, fields, api
from dateutil.relativedelta import relativedelta
from datetime import datetime
from odoo.exceptions import ValidationError


class DevDrill(models.Model):
    _name = 'dev.drill'
    _description = 'Drill'
    _order = 'plan_date desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'drill_number'

    drill_number = fields.Char(string='Drill #', required=True, copy=False, readonly=True, default='New', tracking=True)
    category_id = fields.Many2one(
        'dev.drill.category',
        string='Category',
        required=True,
        tracking=True
    )
    drill_type_id = fields.Many2one(
        'dev.drill.type',
        string='Drill Type',
        required=True,
        tracking=True,
        domain="[('category_id','=', category_id)]"
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        tracking=True
    )

    plan_date = fields.Date(string='Plan Date', required=True, default=fields.Date.today, tracking=True)
    plan_time = fields.Float(string='Plan Time', required=True, tracking=True)
    actual_date = fields.Date(string='Actual Date', tracking=True)
    start_time = fields.Float(string='Start Time', tracking=True)
    expiry_date = fields.Date(string='Expiry Date', tracking=True)
    completion_time = fields.Float(string='Completion Time', tracking=True)
    assembly_point = fields.Char(string='Assembly Point', required=True, tracking=True)
    drill_observed_by = fields.Many2one('res.users', string='Drill Observed By', required=True, tracking=True)
    location = fields.Many2one('dev.location',string='Location', tracking=True)
    status = fields.Selection([
        ('draft', 'Draft'),
        ('planned', 'Planned'),
        ('in_progress', 'In Progress'),
        ('done', 'Done'),
        ('cancelled', 'Cancelled')
    ], string='Status', default='draft', tracking=True)

    drill_action_item_ids = fields.One2many(
        'dev.drill.action.item',
        'drill_id',
        string="Action Items"
    )
    participant_ids = fields.One2many('dev.drill.participant', 'drill_id', string='Participants')
    checklist_ids = fields.One2many('dev.drill.checklist', 'drill_id', string='Checklist')

    # @api.model_create_multi
    # def create(self, vals_list):
    #     for vals in vals_list:
    #         if vals.get('drill_number', 'New') == 'New':
    #             vals['drill_number'] = self.env['ir.sequence'].next_by_code('dev.drill') or 'New'
    #     return super(DevDrill, self).create(vals_list)
    
    def draft_state(self):
        self.status = 'draft'
    
    def planned_state(self):
        self.status = 'planned'
    
    def in_progress_state(self):
        self.status = 'in_progress'
    
    def done_state(self):
        self.status = 'done'
    
    def cancelled_state(self):
        self.status = 'cancelled'
    
    
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('drill_number', 'New') == 'New':
                vals['drill_number'] = self.env['ir.sequence'].next_by_code('dev.drill') or 'New'
        return super().create(vals_list)

    @api.constrains('start_time', 'completion_time')
    def _check_time_order(self):
        for rec in self:
            if rec.start_time and rec.completion_time and rec.completion_time < rec.start_time:
                raise ValidationError("Completion Time cannot be earlier than Start Time.")

    @api.constrains('plan_date', 'expiry_date')
    def _check_expiry_date(self):
        for rec in self:
            if rec.plan_date and rec.expiry_date and rec.expiry_date < rec.plan_date:
                raise ValidationError("Expiry Date must be after Plan Date.")

    @api.constrains('plan_date', 'actual_date')
    def _check_actual_date(self):
        for rec in self:
            if rec.plan_date and rec.actual_date and rec.actual_date < rec.plan_date:
                raise ValidationError("Actual Date cannot be earlier than Plan Date.")

    @api.onchange('drill_type_id')
    def _onchange_drill_type_id(self):
        if self.drill_type_id:
            self.checklist_ids = [(5, 0, 0)]
            for checklist in self.drill_type_id.checklist_ids:
                self.checklist_ids = [(0, 0, {
                    'checklist': checklist.checklist,
                    'grading': checklist.grading,
                    'drill_type_id': self.drill_type_id.id
                })]

    def _cron_drill_reminder(self):
        """Send drill reminders based on reminder.days configuration"""
        # Get the email template
        template = self.env.ref('dev_garage_workshop.drill_reminder_mail', raise_if_not_found=False)
        if not template:
            return

        # All active drills (not done or cancelled)
        drills = self.search([('status', 'in', ['planned', 'in_progress'])])

        # Get reminder day configs
        reminder_days = self.env['reminder.days'].search([])

        today = datetime.today().date()

        for drill in drills:
            if drill.expiry_date:
                due_date = drill.expiry_date

                for reminder in reminder_days:
                    reminder_date = due_date - relativedelta(days=reminder.days_before_due)
                    if reminder_date == today:
                        # Send reminder email
                        template.send_mail(drill.id, force_send=True)


class DevDrillChecklist(models.Model):
    _name = 'dev.drill.checklist'
    _description = 'Drill Checklist'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    drill_id = fields.Many2one('dev.drill', string='Drill', ondelete='cascade')
    drill_type_id = fields.Many2one("dev.drill.type", string='Drill type')
    checklist = fields.Char(string='Checklist Item', required=True, tracking=True)
    grading = fields.Selection([
        ('selection', 'Selection'),
        ('excellent', 'Excellent'),
        ('good', 'Good'),
        ('average', 'Average'),
        ('poor', 'Poor'),
    ], string='Grading', default='selection', tracking=True)


class DevDrillActionItem(models.Model):
    _name = 'dev.drill.action.item'
    _description = 'Dev Drill Action Item'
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
    drill_action_item = fields.Text(string="Drill Action Item")
    target_date = fields.Datetime(string="Target Date")
    followup_id = fields.Many2one('res.users', string="Follow Up")
    status = fields.Selection([
        ('pending', 'Pending'),
        ('in_progress', 'In Progress'),
        ('complete', 'Complete'),
    ], string="Status", default='pending')
    close_date = fields.Datetime(string="Close Date")
    action_analysis_date = fields.Date(string="Action Analysis Date",tracking=True)
    drill_id = fields.Many2one(
        'dev.drill',
        string="Drill",
        ondelete="cascade"
    )

    @api.model
    def create(self, vals_list):
        if isinstance(vals_list, dict):
            vals_list = [vals_list]
        for vals in vals_list:
            if vals.get('action_number', 'New') == 'New':
                vals['action_number'] = self.env['ir.sequence'].next_by_code('dev.drill.action.item') or 'New'

        return super(DevDrillActionItem, self).create(vals_list)



class DevDrillType(models.Model):
    _name = 'dev.drill.type'
    _description = 'Drill Type'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Drill Type', required=True)
    category_id = fields.Many2one('dev.drill.category', string="Category", required=True)
    checklist_ids = fields.One2many('dev.drill.checklist', 'drill_type_id', string='Checklist Templates')


class DevDrillParticipant(models.Model):
    _name = 'dev.drill.participant'
    _description = 'Drill Participant'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    drill_id = fields.Many2one('dev.drill', string='Drill', required=True, ondelete='cascade', tracking=True)
    employee_id = fields.Many2one('hr.employee', string='Employee', required=True)
    observation = fields.Text(string='Observation')
    action = fields.Text(string='Action')
    remark = fields.Text(string='Remark')


class DevDrillCategory(models.Model):
    _name = 'dev.drill.category'
    _description = 'Drill Category'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string="Category Name", required=True)
    description = fields.Text(string="Description")
    type_ids = fields.One2many('dev.drill.type', 'category_id', string="Drill Types")
