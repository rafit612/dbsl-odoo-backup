from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

class DevInspectionCategory(models.Model):
    _name = 'dev.inspection.category'
    _description = 'Inspection Category'
    # _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Name', required=True)

class DevInspectionType(models.Model):
    _name = 'dev.inspection.type'
    _description = 'Inspection Type'
    # _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Name', required=True)

class DevEquipmentType(models.Model):
    _name = 'dev.equipment.type'
    _description = 'Equipment Type'
    # _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Name', required=True)

class DevEquipment(models.Model):
    _name = 'dev.equipment'
    _description = 'Equipment'
    # _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Name', required=True)

class inspection_maintenance(models.Model):
    _name = 'inspection.maintenance'
    _description = 'Inspection Maintenance'
    _rec_name = 'name'
    _order = 'name desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Inspection', required=True, copy=False, readonly=True, default=lambda self: _('New'))
    plan_date = fields.Date(string='Plan Date', required=True, tracking=True)
    actual_date = fields.Date(string='Actual Date', required=True, tracking=True)
    location_id = fields.Many2one('dev.location',string='Location')
    inspection_proposed_by = fields.Many2one('res.partner',string='Inspection Proposed By')
    inspections_proposed_by = fields.Many2one('hr.employee',string='Inspections Proposed By')
    inspector_id = fields.Many2one('res.partner',string='Inspector Name')
    certificate_ref = fields.Char(string='Certificate Ref')
    inspection_summary = fields.Text(string='Inspection Summary')
    category_id = fields.Many2one('dev.inspection.category',string='Category')
    inspection_category_id = fields.Many2one('dev.inspection.category',string='Inspection Category')
    inspection_type_id = fields.Many2one('dev.inspection.type',string='Inspection Type')
    expiry_date = fields.Date(string='Expiry Date')
    inspection_company_id = fields.Many2one('res.partner',string='Inspection Company')
    inspection_cost = fields.Float(string='Inspection Cost')
    equipment_registration_no = fields.Char(string='Equipment Registration No', related='equipment_id.license_plate', readonly=True, store=True)
    equipment_type_id = fields.Many2one('fleet.vehicle.model', string='Equipment Type', related='equipment_id.model_id', readonly=True, store=True)
    equipment_owner_id = fields.Many2one('res.partner', string='Equipments Owner', related='equipment_id.driver_id', readonly=True, store=True)
    equipment_owner = fields.Selection(string="Equipment Owner", related='equipment_id.equipment_owner', readonly=True, store=True)
    equipment_id = fields.Many2one('fleet.vehicle',string='Vehicle / Equipment')
    checklist_ids = fields.One2many('ins.main.checklist', 'inspection_id', string='Checklist')
    
    status = fields.Selection([
        ('draft', 'Draft'),
        ('in_progress', 'In Progress'),
        ('done', 'Done')], string='Status', default='draft', required=True, tracking=True)
    
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('inspection.maintenance') or 'New'
        return super().create(vals_list)
    
    def draft_state(self):
        self.status = 'draft'
    
    def in_progress_state(self):
        self.status = 'in_progress'
    
    def done_state(self):
        self.status = 'done'
    
    @api.constrains('plan_date', 'actual_date', 'expiry_date')
    def _check_expiry_date(self):
        for rec in self:
            if rec.expiry_date:
                if rec.plan_date and rec.expiry_date < rec.plan_date:
                    raise ValidationError("Expiry Date cannot be less than Planned Date.")

                if rec.actual_date and rec.expiry_date < rec.actual_date:
                    raise ValidationError("Expiry Date cannot be less than Actual Date.")
    
    
    
    