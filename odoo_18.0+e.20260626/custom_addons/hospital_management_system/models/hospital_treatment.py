# FILE LOCATION: hospital_management_system/models/hospital_treatment.py
# CREATE THIS NEW FILE

from odoo import models, fields, api


class HospitalTreatment(models.Model):
    _name = 'hospital.treatment'
    _description = 'Patient Treatment Plan'

    # Link to Medical History
    history_id = fields.Many2one('hospital.medical.history', string="Medical Prescription")

    # Patient info (auto-filled from medical history)
    patient_id = fields.Many2one('hospital.patient', string="Patient", related='history_id.patient_id', store=True)

    # Treatment Details - New Many2many field (renamed to avoid conflicts)
    indication_ids = fields.Many2many(
        'hospital.indication.master',
        'hospital_treatment_indication_rel',
        'treatment_id',
        'indication_id',
        string="Indications",
        help="Medical indications or conditions being treated"
    )
    
    # Keep old field for backward compatibility during migration
    indication = fields.Selection([
        ('acne', 'Acne'),
        ('vitiligo', 'Vitiligo'),
        ('hair_fall', 'Hair Fall'),
        ('birth_mark', 'Birth Mark'),
        ('melasma', 'Melasma'),
        ('wrinkles', 'Wrinkles'),
        ('scars', 'Scars'),
        ('pigmentation', 'Pigmentation'),
        ('rosacea', 'Rosacea'),
        ('age_spots', 'Age Spots'),
        ('sun_damage', 'Sun Damage'),
        ('stretch_marks', 'Stretch Marks'),
        ('tattoo_removal', 'Tattoo Removal'),
        ('vascular_lesions', 'Vascular Lesions'),
        ('psoriasis', 'Psoriasis'),
        ('eczema', 'Eczema'),
        ('others', 'Others')
    ], string="Legacy Indication", help="Legacy indication field - will be migrated")

    # MODIFIED: Connect to Services, Products & Packages (Services Only)
    # MODIFIED: Connect to Services, Products & Packages (Services Only)
    product_tmpl_id = fields.Many2one(
        'product.template', 
        string="Suggested Service",
        domain="[('is_hospital_service', '=', True), ('type', '=', 'service')]",
        help="Doctor can suggest a service from the service catalog"
    )
    
    # Service name (auto-filled from selected service)
    service_name = fields.Char(
        string="Service Name", 
        related='product_tmpl_id.name', 
        readonly=True,
        store=False
    )
    
    # Keep original treatment_name field as Selection (for compatibility)
    treatment_name = fields.Selection([
        # Laser Treatments
        ('co2_laser', 'CO2 Laser'),
        ('excimer_laser', 'Excimer Laser'),
        ('pico_laser', 'Pico Laser'),
        ('nd_yag_laser', 'Nd:YAG Laser'),
        ('alexandrite_laser', 'Alexandrite Laser'),
        ('diode_laser', 'Diode Laser'),
        ('ipl_treatment', 'IPL Treatment'),
        ('fraxel_laser', 'Fraxel Laser'),

        # Injectable Treatments
        ('biotin_prp', 'Biotin PRP'),
        ('prp_therapy', 'PRP Therapy'),
        ('botox_injection', 'Botox Injection'),
        ('dermal_filler', 'Dermal Filler'),
        ('mesotherapy', 'Mesotherapy'),
        ('vitamin_injection', 'Vitamin Injection'),

        # Chemical Treatments
        ('chemical_peel', 'Chemical Peel'),
        ('glycolic_peel', 'Glycolic Acid Peel'),
        ('salicylic_peel', 'Salicylic Acid Peel'),
        ('tca_peel', 'TCA Peel'),

        # Physical Treatments
        ('microneedling', 'Microneedling'),
        ('dermabrasion', 'Dermabrasion'),
        ('cryotherapy', 'Cryotherapy'),
        ('radiofrequency', 'Radiofrequency'),
        ('ultrasound_therapy', 'Ultrasound Therapy'),

        # LED/Light Therapy
        ('led_therapy', 'LED Light Therapy'),
        ('blue_light_therapy', 'Blue Light Therapy'),
        ('red_light_therapy', 'Red Light Therapy'),

        # Others
        ('photodynamic_therapy', 'Photodynamic Therapy'),
        ('plasma_pen', 'Plasma Pen'),
        ('hifu_treatment', 'HIFU Treatment'),
        ('others', 'Others')
    ], string="Treatment", help="Type of treatment to be performed")

    sessions = fields.Char(
        string="Sessions",
        required=True,
        help="Treatment frequency and duration (e.g., '1x weekly, 3-6 months')"
    )

    time_intervals = fields.Char(
        string="Time Intervals",
        required=True,
        help="Gap between each session (e.g., 'After every 07 days')"
    )

    # Additional Treatment Info
    treatment_area = fields.Char(string="Treatment Area", help="Body area to be treated (e.g., face, hands, legs)")

    intensity_level = fields.Selection([
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
        ('variable', 'Variable')
    ], string="Intensity Level", help="Treatment intensity level")

    expected_results = fields.Text(string="Expected Results", help="What results to expect from this treatment")

    side_effects = fields.Text(string="Possible Side Effects", help="Potential side effects to monitor")

    treatment_status = fields.Selection([
        ('planned', 'Planned'),
        ('ongoing', 'Ongoing'),
        ('completed', 'Completed'),
        ('discontinued', 'Discontinued'),
        ('on_hold', 'On Hold')
    ], string="Status", default='planned')

    start_date = fields.Date(string="Start Date", help="When treatment began/will begin")
    end_date = fields.Date(string="End Date", help="When treatment ended/is expected to end")

    notes = fields.Text(string="Treatment Notes", help="Additional notes about this treatment")

    # Track who created/modified
    created_by = fields.Many2one('res.users', string="Created By", default=lambda self: self.env.user)

    @api.onchange('indication_ids')
    def _onchange_indication_ids(self):
        """Filter services based on indication - doctors can still select any service"""
        # This is just a suggestion filter, doctors can still choose any service
        domain = []
        indication_names = [ind.name.lower() for ind in self.indication_ids] if self.indication_ids else []
        
        # Fetch all hospital services first to avoid JSONB SQL error
        all_services = self.env['product.template'].search([
            ('is_hospital_service', '=', True), 
            ('type', '=', 'service')
        ])
        
        target_ids = []
        if 'vitiligo' in indication_names:
            # Suggest laser services for vitiligo (Python Filter)
            target_ids = [p.id for p in all_services if 'laser' in (p.name or '').lower()]
        elif 'acne' in indication_names:
            # Suggest treatments good for acne (Python Filter)
            target_ids = [p.id for p in all_services if any(x in (p.name or '').lower() for x in ['light', 'peel'])]
        else:
            # Default: show all services
            target_ids = all_services.ids
            
        return {'domain': {'product_tmpl_id': [('id', 'in', target_ids)]}}

    @api.onchange('product_tmpl_id')
    def _onchange_product_tmpl_id(self):
        """Auto-populate sessions and time_intervals from selected service"""
        if self.product_tmpl_id:
            # Auto-populate sessions (e.g., "6 sessions")
            if self.product_tmpl_id.sessions:
                self.sessions = f"{self.product_tmpl_id.sessions} sessions"
            
            # Auto-populate time intervals (e.g., "After every 7 days")
            if self.product_tmpl_id.session_interval_days:
                self.time_intervals = f"After every {self.product_tmpl_id.session_interval_days} days"

    def name_get(self):
        """Custom name display"""
        result = []
        for record in self:
            # Join multiple indication names - prioritize new Many2many field
            indication_names = [ind.name for ind in record.indication_ids] if record.indication_ids else []
            if not indication_names and record.indication:
                # Fallback to legacy field
                indication_names = [dict(record._fields['indication'].selection).get(record.indication, 'No Indication')]
            
            indication_name = ', '.join(indication_names) if indication_names else 'No Indication'
            
            # Priority: service_name (from catalog) > treatment_name (hardcoded) > default
            display_treatment = record.service_name or (
                dict(record._fields['treatment_name'].selection).get(record.treatment_name) if record.treatment_name 
                else 'No Treatment Selected'
            )
            name = f"{indication_name} - {display_treatment}"
            result.append((record.id, name))
        return result

    def action_save_treatment(self):
        """Save treatment and return to list"""
        return {
            'type': 'ir.actions.act_window',
            'name': 'Treatment Plans',
            'res_model': 'hospital.treatment',
            'view_mode': 'list,form',
            'target': 'current',
        }