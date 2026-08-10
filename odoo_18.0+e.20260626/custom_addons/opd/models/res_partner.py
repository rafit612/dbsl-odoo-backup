from odoo import models, fields, api
from datetime import datetime
from lxml import etree
from odoo.exceptions import ValidationError
from psycopg2 import IntegrityError


# class CrmLead(models.Model):
#     _inherit = 'crm.lead'

#     grafts = fields.Integer("Grafts")
#     service_type = fields.Selection(
#         [
#             ('hairtransplant', 'Hair Transplant'),
#             ('skincare', 'Skin Care'),
#         ],
#         string='Service Type',
#         required=True,
#         default='hairtransplant',
#     )
    
#     booking_type = fields.Selection([
#         ('htbook', 'HT Book'),
#         ('htsurgery', 'HT Surgery'),
#         ('other', 'Other'),
#     ], required=True, default='htbook')
#     notes = fields.Text("Note")
    
#     contactstatus = fields.Selection([
#         ('callback', 'Callback'),
#         ('callbackfollowup', 'Callback Followup'),
#         ('consultantionlineup', 'Consultantion line up'),
#         ('consultationdone', 'Consultation Done'),
#         ('clinicvisit', 'Clinic Visit'),
#         ('bookedfollowup', 'Booked Follow Up'),
#         ('treatmentdone', 'Treatment Done'),
#     ], required=True,  string='Contact Status')
    
#     procedure_date = fields.Date("Procedure Date")
    
#     lostreason_id = fields.Many2one('crm.lost.reason', string="Contact Stage")
    
#     for_branch = fields.Selection([
#         ('dhaka', 'Dhaka'),
#         ('chittagong', 'Chittagong'),
#         ('sylhet', 'Sylhet'),
#         ('comilla', 'Comilla'),
#         ('khulna', 'Khulna'),
#         ('rajshahi', 'Rajshahi'),
#         ('bogura', 'Bogura'),
#     ], required=True, default='chittagong', string='Branch')
    
#     _sql_constraints = [
#         ('unique_lead_name_phone', 'unique(name, phone)', 'The combination of Lead Name and Phone must be unique!')
#     ]

#     @api.constrains('name', 'phone')
#     def _check_unique_name_phone(self):
#         print('strated')
#         for lead in self:
#             if lead.name and lead.phone:
#                 existing_lead = self.search([
#                     ('name', '=', lead.name),
#                     ('phone', '=', lead.phone),
#                     ('id', '!=', lead.id)  # Exclude current record in case of update
#                 ], limit=1)
#                 if existing_lead:
#                     raise ValidationError("A lead with this Name and Phone number already exists!")
    
#     @api.model
#     def create(self, vals):
#         try:
#             return super(CrmLead, self).create(vals)
#         except IntegrityError as e:
#             if 'unique_lead_name_phone' in str(e):
#                 raise ValidationError("An opportunity with the same Name and Phone already exists!")
#             raise  # Re-raise the error if it's not the unique constraint

#     def write(self, vals):
#         try:
#             return super(CrmLead, self).write(vals)
#         except IntegrityError as e:
#             if 'unique_lead_name_phone' in str(e):
#                 raise ValidationError("An opportunity with the same Name and Phone already exists!")
#             raise

#     # def _lead_create_contact(self, name, is_company, parent_id=False):
#     #     """
#     #     Override the contact creation method to update the partner with the custom field.
#     #     """
#     #     partner = super(CrmLead, self)._lead_create_contact(name, is_company, parent_id)
#     #     if self.grafts:
#     #         partner.write({'grafts': self.grafts})
#     #     if self.service_type:
#     #         partner.write({'service_type': self.service_type})
#     #     if self.booking_type:
#     #         partner.write({'booking_type': self.booking_type})
#     #     return partner
    

#     @api.onchange('partner_id')
#     def _onchange_partner_id(self):
#         """
#         Synchronize the custom_field from res.partner when a partner is selected.
#         """
        
#         if self.partner_id:
#             self.grafts = self.partner_id.grafts
#             self.service_type = self.partner_id.service_type
#             self.booking_type = self.partner_id.booking_type
                
#     @api.onchange('grafts','service_type','booking_type')
#     def _onchange_custom_field(self):
#         """
#         Update the custom_field in res.partner when the custom_field in crm.lead is modified.
#         """
#         # if self.partner_id:
#         #     if self.grafts:
#         #         self.partner_id.grafts = self.grafts
#         #     if self.service_type:
#         #         self.partner_id.service_type = self.service_type
#         #     if self.booking_type:
#         #         self.partner_id.booking_type = self.booking_type

#         if self.partner_id and not self.env.context.get('skip_onchange_sync'):
#             self.partner_id.with_context(skip_onchange_sync=True).write({
#                 'grafts': self.grafts,
#                 'service_type': self.service_type,
#                 'booking_type': self.booking_type,
#             })

#     # @api.onchange('service_type')
#     # def _onchange_custom_field(self):
#     #     """
#     #     Update the custom_field in res.partner when the custom_field in crm.lead is modified.
#     #     """
#     #     if self.partner_id and self.service_type:
#     #         self.partner_id.service_type = self.service_type

#     # @api.onchange('booking_type')
#     # def _onchange_custom_field(self):
#     #     """
#     #     Update the custom_field in res.partner when the custom_field in crm.lead is modified.
#     #     """
#     #     if self.partner_id and self.booking_type:
#     #         self.partner_id.booking_type = self.booking_type

class ResPartner(models.Model):
    _inherit = 'res.partner'

    contact_reg_id = fields.Char(string='Contact Reg. ID', readonly=True, default=lambda self: self._get_next_contact_id())

    contact_age = fields.Integer("Age")
    nationality = fields.Char("Nationality")
    passport_id = fields.Char("Passport")
    nid = fields.Char("NID/ID/Driving License")
    consultant_id = fields.Many2one("hr.employee",string="Assign Consultant")
    city_id = fields.Many2one("opd.area",string="Location")
    leadsource_id = fields.Many2one("opd.leadsource",string="Lead Source")
    refferel = fields.Char("Refferel")
    refferel_code = fields.Char("Refferel Code")
    affiliate_code= fields.Char("Affiliate Code")
    affiliate_url = fields.Char("Affiliate Url")
    grafts = fields.Integer("Grafts")
    dealamount = fields.Float("Deal Amount")
    service_type = fields.Selection(
        [
            ('hairtransplant', 'Hair Transplant'),
            ('skincare', 'Skin Care'),
        ],
        string='Service Type',
        required=True,
        default='hairtransplant',
    )
    
    booking_type = fields.Selection([
        ('htbook', 'HT Book'),
        ('htsurgery', 'HT Surgery'),
        ('other', 'Other'),
    ], required=True, default='htbook')
    notes = fields.Text("Note")

    appointment_ids = fields.One2many("opd.appointment","client_id", string="OPD Appointments")
    appointment_count = fields.Integer(string="Appointments", compute="_compute_appointment_count")


    is_vendor_form = fields.Boolean(string="Is Vendor Form")

    _sql_constraints = [
        ('unique_name_mobile', 'unique(name, mobile)',
         'The combination of Name and Mobile must be unique.')
    ]

    @api.constrains('name', 'mobile')
    def _check_name_mobile_unique(self):
       for record in self:
           if self.search_count([('name', '=', record.name), 
                                 ('mobile', '=', record.mobile), 
                                 ('id', '!=', record.id)]) > 0:
               raise ValidationError('The combination of Name and Mobile must be unique.')
    

    # @api.onchange('grafts','service_type','booking_type')
    # def _onchange_partner_fields(self):
    #     """
    #     On change of fields in res.partner, update related crm.lead records.
    #     """
    #     if not self.id or isinstance(self.id, models.NewId):
    #         return  # Do nothing if the record is not saved
    #     leads = self.env['crm.lead'].search([('partner_id', '=', self.id)])
        
    #     print(self.id)
    #     if(leads):
    #         for lead in leads:
    #             print(lead.partner_id.id)
        # for lead in leads:
        #     if self.grafts:
        #         lead.grafts = self.grafts
        #     if self.service_type:
        #         lead.service_type = self.service_type
        #     if self.booking_type:
        #         lead.booking_type = self.booking_type
        # if leads and not self.env.context.get('skip_onchange_sync'):
        #     for lead in leads:
        #         lead.with_context(skip_onchange_sync=True).write({
        #             'grafts': self.grafts,
        #             'service_type': self.service_type,
        #             'booking_type': self.booking_type,
        #         })
    
    def _compute_is_vendor_form(self):
        for partner in self:
            partner.is_vendor_form = self._context.get('default_supplier_rank', False)


    def create_checkin(self):       
        checkin = self.env['opd.checkin'].create({
            'consultant_id':self.consultant_id.id,
            'client_id':self.id,
            'checkin_date':datetime.today(),
            
        })
        return {
            'name': 'View Checkin',
            'view_mode': 'form',
            'res_model': 'opd.checkin',
            'res_id': checkin.id,
            'type': 'ir.actions.act_window',
            'target': 'current',  # Use 'new' for popup, 'current' for main window
        }

    @api.model
    def _get_next_contact_id(self):
        sequence = self.env['ir.sequence'].next_by_code('opd.contact.sequence')
        return sequence
    
    @api.model
    def default_get(self, fields_list):
        # Automatically set supplier rank or vendor-specific fields
        res = super(ResPartner, self).default_get(fields_list)
        res['is_vendor_form'] = self._context.get('default_supplier_rank', False)
        return res
    

    

    @api.depends('appointment_ids')
    def _compute_appointment_count(self):
        for record in self:
            record.appointment_count = len(record.appointment_ids)

    def appointment_action(self):
        return {
            'name': 'View Appintments',
            'view_mode': 'list,form',
            'res_model': 'opd.appointment',
            'type': 'ir.actions.act_window',
            'target': 'current',  # Use 'new' for popup, 'current' for main window
            'domain': [('client_id', '=', self.id)],  # Filter for related invoices
            'context': {'default_client_id': self.id},
        }