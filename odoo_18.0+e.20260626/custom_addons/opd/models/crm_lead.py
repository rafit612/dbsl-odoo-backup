from odoo import models, fields, api

class CrmLead(models.Model):
    _inherit = 'crm.lead'

    grafts = fields.Integer("Grafts")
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
    
    contactstatus = fields.Selection([
        ('callback', 'Callback'),
        ('callbackfollowup', 'Callback Followup'),
        ('consultantionlineup', 'Consultantion line up'),
        ('consultationdone', 'Consultation Done'),
        ('clinicvisit', 'Clinic Visit'),
        ('bookedfollowup', 'Booked Follow Up'),
        ('treatmentdone', 'Treatment Done'),
    ], required=True,  string='Contact Status')
    
    procedure_date = fields.Date("Procedure Date")
    
    lostreason_id = fields.Many2one('crm.lost.reason', string="Contact Stage")
    
    for_branch = fields.Selection([
        ('dhaka', 'Dhaka'),
        ('chittagong', 'Chittagong'),
        ('sylhet', 'Sylhet'),
        ('comilla', 'Comilla'),
        ('khulna', 'Khulna'),
        ('rajshahi', 'Rajshahi'),
        ('bogura', 'Bogura'),
    ], required=True, default='chittagong', string='Branch')
    
    _sql_constraints = [
        ('unique_lead_name_phone', 'unique(name, phone)', 'The combination of Lead Name and Phone must be unique!')
    ]

    @api.constrains('name', 'phone')
    def _check_unique_name_phone(self):
        print('strated')
        for lead in self:
            if lead.name and lead.phone:
                existing_lead = self.search([
                    ('name', '=', lead.name),
                    ('phone', '=', lead.phone),
                    ('id', '!=', lead.id)  # Exclude current record in case of update
                ], limit=1)
                if existing_lead:
                    raise ValidationError("A lead with this Name and Phone number already exists!")
    
    @api.model
    def create(self, vals):
        try:
            return super(CrmLead, self).create(vals)
        except IntegrityError as e:
            if 'unique_lead_name_phone' in str(e):
                raise ValidationError("An opportunity with the same Name and Phone already exists!")
            raise  # Re-raise the error if it's not the unique constraint

    def write(self, vals):
        try:
            return super(CrmLead, self).write(vals)
        except IntegrityError as e:
            if 'unique_lead_name_phone' in str(e):
                raise ValidationError("An opportunity with the same Name and Phone already exists!")
            raise

    # def _lead_create_contact(self, name, is_company, parent_id=False):
    #     """
    #     Override the contact creation method to update the partner with the custom field.
    #     """
    #     partner = super(CrmLead, self)._lead_create_contact(name, is_company, parent_id)
    #     if self.grafts:
    #         partner.write({'grafts': self.grafts})
    #     if self.service_type:
    #         partner.write({'service_type': self.service_type})
    #     if self.booking_type:
    #         partner.write({'booking_type': self.booking_type})
    #     return partner
    

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        """
        Synchronize the custom_field from res.partner when a partner is selected.
        """
        
        if self.partner_id:
            self.grafts = self.partner_id.grafts
            self.service_type = self.partner_id.service_type
            self.booking_type = self.partner_id.booking_type
                
    @api.onchange('grafts','service_type','booking_type')
    def _onchange_custom_field(self):
        """
        Update the custom_field in res.partner when the custom_field in crm.lead is modified.
        """
        # if self.partner_id:
        #     if self.grafts:
        #         self.partner_id.grafts = self.grafts
        #     if self.service_type:
        #         self.partner_id.service_type = self.service_type
        #     if self.booking_type:
        #         self.partner_id.booking_type = self.booking_type

        if self.partner_id and not self.env.context.get('skip_onchange_sync'):
            self.partner_id.with_context(skip_onchange_sync=True).write({
                'grafts': self.grafts,
                'service_type': self.service_type,
                'booking_type': self.booking_type,
            })

    # @api.onchange('service_type')
    # def _onchange_custom_field(self):
    #     """
    #     Update the custom_field in res.partner when the custom_field in crm.lead is modified.
    #     """
    #     if self.partner_id and self.service_type:
    #         self.partner_id.service_type = self.service_type

    # @api.onchange('booking_type')
    # def _onchange_custom_field(self):
    #     """
    #     Update the custom_field in res.partner when the custom_field in crm.lead is modified.
    #     """
    #     if self.partner_id and self.booking_type:
    #         self.partner_id.booking_type = self.booking_type