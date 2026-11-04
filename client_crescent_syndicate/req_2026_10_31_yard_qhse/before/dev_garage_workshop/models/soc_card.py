from odoo import models, fields, api, _
from odoo.exceptions import ValidationError



class DevSocType(models.Model):
    _name = 'dev.soc.type'
    _description = 'Soc Type'
    # _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Name', required=True)

class DevSocCategory(models.Model):
    _name = 'dev.soc.category'
    _description = 'Soc Category'
    # _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Name', required=True)

class SocLocation(models.Model):
    _name = 'soc.location'
    _description = 'Soc Location'
    _rec_name = 'name'
    _order = 'name desc'
    # _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Name', required=True)
    



class SocChecklistTemplate(models.Model):
    _name = 'soc.checklist.template'
    _description = 'SOC Checklist Template'

    name = fields.Char(string='Name', required=True)
    checklist_ids = fields.One2many('soc.checklist', 'template_id', string='Checklist Lines')

class SocChecklist(models.Model):
    _name = 'soc.checklist'
    _description = 'SOC Checklist'

    name = fields.Char(string='Name', required=True)
    value = fields.Char(string='Value')
    template_id = fields.Many2one('soc.checklist.template', string='Template', ondelete='cascade')


class soc_card(models.Model):

    _name = 'soc.card'
    _description = 'Soc Card'
    _rec_name = 'name'
    _order = 'name desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Observation', required=True, copy=False, readonly=True, default=lambda self: _('New'))
    source = fields.Selection([
        ('internal', 'Internal'),
        ('external', 'External')], string='Source', default='internal', required=True, tracking=True)
    employee_code = fields.Char(string='Employee Code')
    employee_id = fields.Many2one('hr.employee',string='Employee')
    location_id = fields.Char(string='Locations')
    location_ids = fields.Many2one('soc.location',string='Location',required=True, tracking=True)
    risk_level = fields.Selection([
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High')], string='Risk Level', default='low', required=True, tracking=True)
    risk_level_remark = fields.Text(string='Risk Level Remark')   
    types = fields.Many2one('dev.soc.type',string='Types') 
    category_id = fields.Many2one('dev.soc.category',string='Category')
    observation_details = fields.Text(string='Observation Details')
    observation_date = fields.Datetime(string='Observation Date', required=True, tracking=True)
    involve_person = fields.Char(string='Involve Person')
    involve_vehicle = fields.Char(string='Involve Vehicle')
    checklist_ids = fields.One2many('doc.checklist', 'soc_card_id', string='Checklist')
    iteam_ids = fields.One2many('dev.doc.iteam', 'soc_card_id', string='Iteams')
    action_item_ids = fields.One2many('soc.action.item', 'soc_card_id', string='Action Items')
    checklist_template_id = fields.Many2one('soc.checklist.template', string='Checklist Template')

    @api.onchange('checklist_template_id')
    def onchange_checklist_template_id(self):
        """ Automatically load checklist lines when a template is selected. """
        self.action_load_checklist()

    def action_load_checklist(self):
        """ Directly load all available checklist items from the database. """
        for rec in self:
            # Search for ALL available items in the master checklist model (SocChecklist)
            available_items = self.env['soc.checklist'].sudo().search([])
            
            if available_items:
                lines = []
                existing_names = rec.checklist_ids.mapped('name')
                
                for item in available_items:
                    # Prevent duplicate lines if button is clicked multiple times
                    if item.name not in existing_names:
                        lines.append((0, 0, {
                            'name': item.name,
                            'value': item.value,
                        }))
                
                if lines:
                    rec.checklist_ids = lines

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('soc.card') or 'New'
        return super().create(vals_list)
    
    

class DevDocIteam(models.Model):
    _name = 'dev.doc.iteam'
    _description = 'Doc Iteam'
    _rec_name = 'point'
    _order = 'point desc'
    # _inherit = ['mail.thread', 'mail.activity.mixin']

    point = fields.Char(string='Point', required=True)
    corrective_action = fields.Text(string='Corrective Action')
    corrective_action_type = fields.Selection([
        ('immediate', 'Immediate'),
        ('planned', 'Planned'),
        ('other', 'Other')], string='Corrective Action Type', default='immediate', required=True)
    assigned_to = fields.Many2one('hr.employee', string='Assigned To')
    qhse_remark = fields.Text(string='QHSE Remark')
    followed_by = fields.Many2one('hr.employee', string='Followed By')
    target_date = fields.Date(string='Target Date')
    close_date = fields.Date(string='Close Date')
    status = fields.Selection([
        ('draft', 'Draft'),
        ('in_progress', 'In Progress'),
        ('done', 'Done')], string='Status', default='draft', required=True)
    soc_card_id = fields.Many2one('soc.card', string='SOC Card', ondelete='cascade')

    def in_progress_state(self):
        self.status = 'in_progress'
    
    def done_state(self):
        self.status = 'done'    
    
    
    
    
    

class SocActionItem(models.Model):
    _name = 'soc.action.item'
    _description = 'SOC Action Item'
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
    soc_action_item = fields.Text(string="Audit Action Item")
    target_date = fields.Datetime(string="Target Date")
    followup_id = fields.Many2one('res.users', string="Follow Up")
    status = fields.Selection([
        ('pending', 'Pending'),
        ('in_progress', 'In Progress'),
        ('complete', 'Complete'),
    ], string="Status", default='pending')
    close_date = fields.Datetime(string="Close Date")
    action_analysis_date = fields.Date(string="Action Analysis Date",tracking=True)
    soc_card_id = fields.Many2one(
        'soc.card',
        string="SOC Card",
        ondelete="cascade"
    )

    @api.model
    def create(self, vals_list):
        if isinstance(vals_list, dict):
            vals_list = [vals_list]
        for vals in vals_list:
            if vals.get('action_number', 'New') == 'New':
                vals['action_number'] = self.env['ir.sequence'].next_by_code('soc.action.item') or 'New'

        return super(SocActionItem, self).create(vals_list)



# class DevAuditType(models.Model):
#     _name = 'dev.audit.type'
#     _description = 'Audit Type'
#     _inherit = ['mail.thread', 'mail.activity.mixin']

#     name = fields.Char(string='Audit Type', required=True)
#     checklist_template_ids = fields.One2many('dev.audit.checklist', 'audit_type_id', string='Checklist Templates')
#     category_id = fields.Many2one('dev.audit.category', string="Category", required=True)

# class DevAuditCategory(models.Model):
#     _name = 'dev.audit.category'
#     _description = 'Audit Category'
#     _inherit = ['mail.thread', 'mail.activity.mixin']

#     name = fields.Char(string="Category", required=True)
#     description = fields.Text(string="Description")
#     type_ids = fields.One2many('dev.audit.type', 'category_id', string="Audit Types")
