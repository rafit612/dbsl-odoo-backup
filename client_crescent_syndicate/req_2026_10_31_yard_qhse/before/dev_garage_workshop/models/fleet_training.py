from odoo import models, fields, api
from dateutil.relativedelta import relativedelta
from datetime import datetime
from odoo.exceptions import ValidationError


class FleetTraining(models.Model):
    _name = 'fleet.training'
    _description = 'Fleet Training'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'plan_date desc'

    name = fields.Char(string='Training', required=True, copy=False, readonly=True, default='New')
    category = fields.Selection([
        ('management_training', 'Management Training'),
        ('non_management_training', 'Non Management Training')], string='Training Category', required=True, default='management_training')
    course_title = fields.Char(string='Course Title', required=True)
    type_id = fields.Many2one('dev.training.type', string='Training Type', required=True)
    department = fields.Many2one('dev.department',string='Department', required=True)
    plan_date = fields.Date(string='Planned Date', required=True, default=fields.Date.today)
    actual_date = fields.Date(string='Actual Date')
    expiry_date = fields.Date(string='Expiry Date')
    plan_time = fields.Float(string='Planned Time (HH:MM)', help='24h format (8.5 = 08:30)')
    actual_time = fields.Float(string='Actual Time (HH:MM)', help='24h format (8.5 = 08:30)')
    duration = fields.Float(string='Duration (Hours)')
    source = fields.Selection([
        ('external', 'External'),
        ('internal', 'Internal'),
        ('online', 'Online'),
        ('vendor', 'Vendor'),
    ], string='Source of Training', default='external')
    venue = fields.Char(string='Venue')
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    business = fields.Text(string='Purpose of Training')
    location_id = fields.Many2one('dev.location',string='Location')

    status = fields.Selection([
        ('draft', 'Draft'),
        ('planned', 'Planned'),
        ('in_progress', 'In Progress'),
        ('done', 'Completed'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', required=True)
    training_compliance = fields.Selection([
        ('compliant', 'Compliant'),
        ('non_compliant', 'Non-Compliant'),
        ('not_applicable', 'Not Applicable')
    ], string="Training Compliance", tracking=True)
    trainer_id = fields.Many2one('hr.employee', string='Trainer', required=True,help="Select the trainer for this training")

    identified_by_id = fields.Many2one('hr.employee', string='Identified By',help="Employee who identified the training need")

    re_evaluated_by_id = fields.Many2one('hr.employee', string='Evaluation Marks',help="Employee who re-evaluated the training")
    participant_ids = fields.One2many('training.participant', 'training_id', string='Internal Participants')
    external_participant_ids = fields.One2many('training.external.participant', 'training_id', string='External Participants')
    training_action_item_ids = fields.One2many(
        'fleet.training.action.item',
        'training_id',
        string="Action Items"
    )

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
    
    @api.constrains('plan_date', 'actual_date', 'expiry_date')
    def _check_expiry_date(self):
        for rec in self:
            if rec.expiry_date:
                if rec.plan_date and rec.expiry_date < rec.plan_date:
                    raise ValidationError("Expiry Date cannot be less than Planned Date.")

                if rec.actual_date and rec.expiry_date < rec.actual_date:
                    raise ValidationError("Expiry Date cannot be less than Actual Date.")
                
    @api.model
    def create(self, vals_list):
        records = self.env['fleet.training']
        
      
        if isinstance(vals_list, dict):
            vals_list = [vals_list]

        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('fleet.training.sequence') or 'New'

            record = super(FleetTraining, self).create(vals)
            records |= record

        return records


    def training_reminder(self):
        # Get the email template
        template = self.env.ref('dev_garage_workshop.training_reminder_mail', raise_if_not_found=False)
        if not template:
            return

        # All planned or ongoing trainings
        training_ids = self.search([('status', 'in', ['planned', 'in_progress'])])

        for training in training_ids:
            if training.expiry_date:
                # Get configured reminder days
                reminder_days = self.env['reminder.days'].search([])
                due_date = training.expiry_date

                for reminder in reminder_days:
                    reminder_date = due_date - relativedelta(days=reminder.days_before_due)

                    if reminder_date == datetime.today().date():
                        template.send_mail(training.id, force_send=True)

class TrainingParticipant(models.Model):
    _name = 'training.participant'
    _description = 'Training Participants'

    training_id = fields.Many2one('fleet.training', string='Training', required=True, ondelete='cascade')
    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        help="If this training is specific to a single employee"
    )
    training_reason = fields.Selection([
        ('new_employee', 'New Employee'),
        ('promotion', 'Promotion'),
        ('refresher', 'Refresher Training'),
        ('transfer', 'Transfer'),
    ], string='Reason for Training')
    action = fields.Text(string='Action Required')
    segment_id = fields.Many2one('dev.segment', string="Segment")
    training_result = fields.Selection(
        [
            ('pass', 'Pass'),
            ('fail', 'Fail'),
        ],
        string='Training Result',
        default='pass',
    )
    vehicle_id = fields.Many2one('fleet.vehicle', string='Vehicle Number')


class ExternalParticipant(models.Model):
    _name = 'training.external.participant'
    _description = 'External Training Participants'

    training_id = fields.Many2one('fleet.training', string='Training', required=True, ondelete='cascade')

    company_name = fields.Char(string='Company Name', required=True)
    training_reason = fields.Text(string='Training Reason')
    action = fields.Text(string='Action')
    remark_trainer = fields.Text(string='Remark Trainer')
    remark_re_evaluation = fields.Text(string='Remark-Re-Evaluation')
    training_need = fields.Text(string='Training Need')


class FleetTrainingActionItem(models.Model):
    _name = 'fleet.training.action.item'
    _description = 'Fleet Training Action Item'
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
    training_action_item = fields.Text(string="Training Action Item")
    target_date = fields.Datetime(string="Target Date")
    followup_id = fields.Many2one('res.users', string="Follow Up")
    status = fields.Selection([
        ('pending', 'Pending'),
        ('in_progress', 'In Progress'),
        ('complete', 'Complete'),
    ], string="Status", default='pending')
    close_date = fields.Datetime(string="Close Date")
    action_analysis_date = fields.Date(string="Action Analysis Date",tracking=True)
    training_id = fields.Many2one(
        'fleet.training',
        string="Training",
        ondelete="cascade"
    )

    @api.model
    def create(self, vals_list):
        if isinstance(vals_list, dict):
            vals_list = [vals_list]
        for vals in vals_list:
            if vals.get('action_number', 'New') == 'New':
                vals['action_number'] = self.env['ir.sequence'].next_by_code('fleet.training.action.item') or 'New'

        return super(FleetTrainingActionItem, self).create(vals_list)



class DevTrainingType(models.Model):
    _name = 'dev.training.type'
    _description = 'Training Type'

    name = fields.Char(string='Training Type', required=True)

