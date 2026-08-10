# models/skin_vital.py - ENHANCED WITH MOBILE SEARCH
from odoo import models, fields, api


class SkinVital(models.Model):
    _name = 'hospital.skin.vital'
    _description = 'Patient Skin Vital Signs'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # ============================================================================
    # CORE FIELDS (Keep existing ones)
    # ============================================================================
    patient_id = fields.Many2one('hospital.patient', string="Patient", required=True, tracking=True)

    # ENHANCED: Add mobile field like in appointments
    patient_id_auto = fields.Char(string="Patient ID", related='patient_id.patient_id', readonly=True)
    patient_mobile = fields.Char(string="Mobile/Phone", related='patient_id.contact_number', readonly=True)

    date = fields.Datetime(string="Assessment Date", default=fields.Datetime.now, tracking=True)
    assessed_by = fields.Many2one(
        'res.partner',
        string="Assessed By",
        domain="['&', ('is_company', '=', False), '|', ('category_id.name', 'ilike', 'doctor'), ('category_id.name', 'ilike', 'consultant')]",
        help="Select the doctor or consultant who assessed this patient",
        tracking=True
    )

    # Existing skin assessment fields (keep all your current fields)
    skin_type = fields.Selection([
        ('type_i', 'Type I - Very Fair'),
        ('type_ii', 'Type II - Fair'),
        ('type_iii', 'Type III - Medium'),
        ('type_iv', 'Type IV - Olive'),
        ('type_v', 'Type V - Brown'),
        ('type_vi', 'Type VI - Dark Brown/Black')
    ], string="Skin Type", tracking=True)

    skin_condition = fields.Selection([
        ('normal', 'Normal'),
        ('dry', 'Dry'),
        ('oily', 'Oily'),
        ('combination', 'Combination'),
        ('sensitive', 'Sensitive'),
        ('acne_prone', 'Acne Prone')
    ], string="Skin Condition", tracking=True)

    # skin_concerns = fields.Many2many('skin.concern', string="Skin Concerns")
    skin_concerns = fields.Selection([
        ('wrinkles', 'Wrinkles'),
        ('acne', 'Acne'),
        ('dark_spots', 'Dark Spots'),
        ('large_pores', 'Large Pores'),
        ('dryness', 'Dryness'),
        ('oiliness', 'Excess Oiliness'),
        ('sensitivity', 'Sensitive Skin'),
        ('sun_damage', 'Sun Damage'),
    ], string="Primary Skin Concern", tracking=True)
    treatment_plan = fields.Text(string="Treatment Plan", tracking=True)
    remarks = fields.Text(string="Remarks", tracking=True)

    # ============================================================================
    # SKIN CONCERNS & GOALS
    # ============================================================================
    skin_improvement_goals = fields.Text(string="If there was something you could change or improve about your skin, what would it be?", 
                                       help="Client's skin improvement goals and expectations", tracking=True)

    # ============================================================================
    # SKIN HISTORY - Multiple Selection Checkboxes
    # ============================================================================
    skin_history_dry = fields.Boolean(string="Dry")
    skin_history_oily = fields.Boolean(string="Oily") 
    skin_history_combination = fields.Boolean(string="Combination")
    skin_history_discoloration = fields.Boolean(string="Discoloration")
    skin_history_acne_scarring = fields.Boolean(string="Acne Scarring")
    skin_history_uneven_texture = fields.Boolean(string="Uneven Texture")
    skin_history_fine_lines = fields.Boolean(string="Fine Lines & Wrinkles")
    skin_history_enlarged_pores = fields.Boolean(string="Enlarged Pores")
    skin_history_sun_damage = fields.Boolean(string="Sun Damage")
    skin_history_rosacea = fields.Boolean(string="Rosacea")
    skin_history_acne_breakouts = fields.Boolean(string="Acne/Breakouts")
    skin_history_dark_circles = fields.Boolean(string="Dark Under-Eye Circles")
    skin_history_other = fields.Text(string="Other Skin History")

    # ============================================================================
    # MEDICAL INFORMATION
    # ============================================================================
    medical_pregnant = fields.Boolean(string="Pregnant")
    medical_nursing = fields.Boolean(string="Nursing")
    medical_skin_allergies = fields.Boolean(string="Skin Allergies")
    medical_diabetes = fields.Boolean(string="Diabetes")
    medical_high_blood_pressure = fields.Boolean(string="High Blood Pressure")
    medical_heart_disease = fields.Boolean(string="Heart Disease")
    medical_autoimmune = fields.Boolean(string="Autoimmune Diseases")
    medical_enlarged_pores = fields.Boolean(string="Enlarged Pores (Medical)")
    medical_sun_damage = fields.Boolean(string="Sun Damage (Medical)")
    medical_rosacea = fields.Boolean(string="Rosacea (Medical)")
    medical_epilepsy = fields.Boolean(string="Epilepsy or Seizures")
    medical_asthma = fields.Boolean(string="Asthma")
    
    # Text fields for detailed medical information
    medical_allergies_detail = fields.Text(string="Allergies to Specific Ingredients or Products")
    medical_recent_surgeries = fields.Text(string="Recent Facial Surgeries or Treatments")
    medical_other_concerns = fields.Text(string="Other Medical Concerns")

    # ============================================================================
    # SKIN CARE HISTORY
    # ============================================================================
    skincare_morning_step1 = fields.Char(string="Morning Step 1")
    skincare_morning_step2 = fields.Char(string="Morning Step 2")
    skincare_morning_step3 = fields.Char(string="Morning Step 3")
    skincare_morning_step4 = fields.Char(string="Morning Step 4")
    skincare_morning_step5 = fields.Char(string="Morning Step 5")
    
    skincare_evening_step1 = fields.Char(string="Evening Step 1")
    skincare_evening_step2 = fields.Char(string="Evening Step 2")
    skincare_evening_step3 = fields.Char(string="Evening Step 3")
    skincare_evening_step4 = fields.Char(string="Evening Step 4")
    skincare_evening_step5 = fields.Char(string="Evening Step 5")
    
    # Previous treatments information
    previous_treatments = fields.Text(string="Have you ever, or are you currently receiving skin treatments? If yes, please tell us about your treatments")
    last_treatment_date = fields.Date(string="When was your last treatment?")

    # Emergency contact information
    emergency_contact_name = fields.Char(string="Emergency Contact Full Name")
    emergency_contact_phone = fields.Char(string="Emergency Contact Phone")
    emergency_contact_relationship = fields.Char(string="Relationship")

    # ============================================================================
    # SERVICES AND PRICING
    # ============================================================================
    # Services offered
    service_facial_treatment = fields.Boolean(string="Facial Treatment")
    service_chemical_peel = fields.Boolean(string="Chemical Peel")
    service_microdermabrasion = fields.Boolean(string="Microdermabrasion")
    service_laser_therapy = fields.Boolean(string="Laser Therapy")
    service_botox = fields.Boolean(string="Botox")
    service_dermal_fillers = fields.Boolean(string="Dermal Fillers")
    service_acne_treatment = fields.Boolean(string="Acne Treatment")
    service_anti_aging = fields.Boolean(string="Anti-Aging Treatment")
    service_skin_rejuvenation = fields.Boolean(string="Skin Rejuvenation")
    service_pigmentation_treatment = fields.Boolean(string="Pigmentation Treatment")
    service_scar_treatment = fields.Boolean(string="Scar Treatment")
    service_other = fields.Text(string="Other Services")
    
    # Pricing information
    consultation_fee = fields.Float(string="Consultation Fee", tracking=True)
    treatment_cost = fields.Float(string="Treatment Cost", tracking=True)
    package_deal = fields.Float(string="Package Deal", tracking=True)
    discount_percentage = fields.Float(string="Discount %", tracking=True)
    final_price = fields.Float(string="Final Price", compute="_compute_final_price", store=True)
    
    # Service notes
    service_notes = fields.Text(string="Service Notes")
    payment_terms = fields.Selection([
        ('cash', 'Cash'),
        ('card', 'Credit/Debit Card'),
        ('installment', 'Installment'),
        ('package', 'Package Plan')
    ], string="Payment Terms")
    
    @api.depends('treatment_cost', 'discount_percentage')
    def _compute_final_price(self):
        for record in self:
            if record.treatment_cost and record.discount_percentage:
                discount_amount = (record.treatment_cost * record.discount_percentage) / 100
                record.final_price = record.treatment_cost - discount_amount
            else:
                record.final_price = record.treatment_cost or 0.0

    # ============================================================================
    # MULTIPLE IMAGES SUPPORT
    # ============================================================================
    image_ids = fields.One2many('hospital.skin.vital.image', 'skin_vital_id', string="Assessment Images")
    image_count = fields.Integer(string="Total Images", compute='_compute_image_count')

    @api.depends('image_ids')
    def _compute_image_count(self):
        for record in self:
            record.image_count = len(record.image_ids)

    def action_view_images(self):
        """View all images for this assessment"""
        return {
            'type': 'ir.actions.act_window',
            'name': f'Assessment Images - {self.patient_id.name if self.patient_id else "Assessment"}',
            'res_model': 'hospital.skin.vital.image',
            'view_mode': 'kanban,list,form',
            'domain': [('skin_vital_id', '=', self.id)],
            'context': {
                'default_skin_vital_id': self.id,
                'default_name': f'Skin Assessment {fields.Date.today()}'
            }
        }

    # ============================================================================
    # SAVE AND NAVIGATION ACTIONS
    # ============================================================================
    def action_save_skin_vital(self):
        """Save and return to skin vitals list"""
        return {
            'type': 'ir.actions.act_window',
            'name': 'Skin Vitals',
            'res_model': 'hospital.skin.vital',
            'view_mode': 'list,form',
            'target': 'current',
        }

    def action_go_back(self):
        """Go back to skin vitals list"""
        return {
            'type': 'ir.actions.act_window',
            'name': 'Skin Vitals',
            'res_model': 'hospital.skin.vital',
            'view_mode': 'list',
            'target': 'current',
        }

    def action_print_aesthetic_history(self):
        """Print Aesthetic History Report"""
        self.ensure_one()
        return self.env.ref('hospital_management_system.action_report_aesthetic_history').report_action(self)

    @api.model_create_multi
    def create(self, vals_list):
        """Override create to log activity"""
        skin_vitals = super().create(vals_list)
        
        for skin_vital in skin_vitals:
            # Log skin vital creation activity
            self.env['hospital.user.activity.log'].log_activity(
                user_id=self.env.user.id,
                activity_type='skin_vital',
                patient_id=skin_vital.patient_id.id,
                skin_vital_id=skin_vital.id,
                description=f"Skin vital assessment created for {skin_vital.patient_id.name}"
            )
        
        return skin_vitals

    def write(self, vals):
        """Override write to log updates"""
        result = super().write(vals)
        
        # Log skin vital update activity
        for record in self:
            self.env['hospital.user.activity.log'].log_activity(
                user_id=self.env.user.id,
                activity_type='skin_vital_update',
                patient_id=record.patient_id.id,
                skin_vital_id=record.id,
                description=f"Skin vital assessment updated for {record.patient_id.name}"
            )
        
        return result