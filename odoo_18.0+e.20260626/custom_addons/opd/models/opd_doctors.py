from odoo import api,fields,models, _
from datetime import datetime
from datetime import date
from odoo.exceptions import ValidationError

class OpdDoctors(models.Model):
    _name  = "opd.doctors"
    _description = "Consultant Management"
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char("Consultant Name",required=False)
    doctorid = fields.Char("Consultant ID", default=lambda self: _('New'), copy=False, readonly=True)
    image = fields.Binary(string="Consultant Image")
    docmobile = fields.Char("Mobile No.", index=True, required=False)    
    #client_ids = fields.One2many('opd.clients',"doct_id", string='Client list')
    customer_ids = fields.One2many('res.partner',"doct_id", string='Customer list')
    docref = fields.Char("Ref.")    
    dateofbirth = fields.Date(string="Date Of Birth")
    age = fields.Integer(string='Age',compute="_compute_age", store=True)
    consultant_type = fields.Selection([
        ('doctor', 'Doctor'),
        ('nurse', 'Nurse')
    ], required=True, default='doctor')
    gender = fields.Selection([
        ('male', 'Male'),
        ('female', 'Female')
    ], required=True, default='male')
    speciality = fields.Text("Specialization")
    docaddr = fields.Text("Address",required=False)
    nationality = fields.Char("Nationality")
    passportno = fields.Char("Passport No")
    email = fields.Char("Email",required=False)
    nid = fields.Char("NID", required=False)
    maritalstatus = fields.Selection([
        ('maried', 'Maried'),
        ('unmaried', 'Unmaried'),
        ('other', 'Other'),
    ], required=True, default='maried')
    spousename = fields.Char("Spouse Name")
    spousemobile = fields.Char("Spouse Mobile")
    appointment_ids = fields.One2many("opd.appointment","doctor_id", string="Appointments")
    appointment_count = fields.Integer(string="Appointments", compute="_compute_appointment_count")

    checkin_ids = fields.One2many("opd.checkin","doctor_id", string="Checkin")
    checkin_count = fields.Integer(string="Checkin", compute="_compute_checkin_count")

    _sql_constraints = [
        ('unique_doctorid', 'UNIQUE(doctorid)', 'The Doctor ID must be unique.')        
    ]



    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('doctorid', _('New')) == _('New'):
                vals['doctorid'] = (self.env['ir.sequence'].next_by_code('opd.doctors'))
        return super().create(vals_list)
    
    @api.depends('dateofbirth')
    def _compute_age(self):
        for record in self:
            if record.dateofbirth:
                today = date.today()
                birth_date = record.dateofbirth
                record.age = today.year - birth_date.year - (
                    (today.month, today.day) < (birth_date.month, birth_date.day)
                )
            else:
                record.age = 0  # Default if no DOB provided

    @api.constrains('name', 'description')
    def _check_required_fields(self):
        for record in self:
            if not record.name:
                raise ValidationError("The Consultant Name field is required. Please fill it in.")
            if not record.docmobile:
                raise ValidationError("The Consultant Mobile field cannot be empty. Please provide a description.")
            if not record.docaddr:
                raise ValidationError("The Consultant Address field is required. Please fill it in.")
            if not record.email:
                raise ValidationError("The Consultant Email field cannot be empty. Please provide a description.")
            if not record.nid:
                raise ValidationError("The NID field is required. Please fill it in.")
            if not record.consultant_type:
                raise ValidationError("The Consultant Type field cannot be empty. Please provide a description.")
            if not record.dateofbirth:
                raise ValidationError("The Date Of Birth field cannot be empty. Please provide a description.")
    # def create_con(self):       
    #     ctx = {'default_doct_id': self.env.context.get('active_id')}
    #     return {           
    #         'res_model': 'opd.clients',
    #         'type': 'ir.actions.act_window',
    #         'name': 'opd.opd_clients_view_form',
    #         'view_mode': 'form',
    #         'context':ctx
            
    #     }

    def appointment_action(self):
        return {
            'name': 'View Appintments',
            'view_mode': 'list,form',
            'res_model': 'opd.appointment',
            'type': 'ir.actions.act_window',
            'target': 'current',  # Use 'new' for popup, 'current' for main window
            'domain': [('doctor_id', '=', self.id)],  # Filter for related invoices
            'context': {'default_doctor_id': self.id},
        }
    
    def checkin_action(self):
        return {
            'name': 'View Checkin',
            'view_mode': 'list,form',
            'res_model': 'opd.checkin',
            'type': 'ir.actions.act_window',
            'target': 'current',  # Use 'new' for popup, 'current' for main window
            'domain': [('doctor_id', '=', self.id)],  # Filter for related invoices
            'context': {'default_doctor_id': self.id},
        }
    
    @api.depends('appointment_ids')
    def _compute_appointment_count(self):
        for record in self:
            record.appointment_count = len(record.appointment_ids)

    @api.depends('checkin_ids')
    def _compute_checkin_count(self):
        for record in self:
            record.checkin_count = len(record.checkin_ids)

    