# models/hair_transplant_vital.py - ENHANCED WITH MOBILE SEARCH
from odoo import models, fields, api


class HairTransplantVital(models.Model):
    _name = 'hospital.hair.transplant.vital'
    _description = 'Hair Transplant Assessment'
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

    # ============================================================================
    # EXISTING HAIR TRANSPLANT FIELDS (Keep all your current fields)
    # ============================================================================

    # Hair Assessment
    hair_type = fields.Selection([
        ('straight', 'Straight'),
        ('wavy', 'Wavy'),
        ('curly', 'Curly'),
        ('coily', 'Coily')
    ], string="Hair Type", tracking=True)

    hair_color = fields.Selection([
        ('black', 'Black'),
        ('brown', 'Brown'),
        ('blonde', 'Blonde'),
        ('red', 'Red'),
        ('gray', 'Gray'),
        ('white', 'White')
    ], string="Hair Color", tracking=True)

    hair_thickness = fields.Selection([
        ('fine', 'Fine'),
        ('medium', 'Medium'),
        ('thick', 'Thick')
    ], string="Hair Thickness", tracking=True)
    
    hair_density = fields.Float(string="Hair Density (hairs/cm²)", tracking=True)
    hair_caliber = fields.Float(string="Hair Caliber (microns)", tracking=True)
    
    # Consultant
    consultant = fields.Many2one('res.users', string="HT Consultant", tracking=True)
    
    # Baldness Assessment 
    baldness_stage = fields.Char(string="Baldness Stage", tracking=True)
    progression_rate = fields.Selection([
        ('slow', 'Slow'),
        ('moderate', 'Moderate'),
        ('fast', 'Fast')
    ], string="Progression Rate", tracking=True)
    family_history = fields.Boolean(string="Family History of Baldness", tracking=True)
    age_onset = fields.Integer(string="Age of Onset", tracking=True)
    
    # Blood Investigation Fields
    blood_investigation = fields.Text(string="Blood Investigation", tracking=True)
    hemoglobin = fields.Float(string="Hemoglobin (g/dL)", tracking=True)
    hematocrit = fields.Float(string="Hematocrit (%)", tracking=True)
    platelet_count = fields.Integer(string="Platelet Count", tracking=True)
    pt_inr = fields.Float(string="PT/INR", tracking=True)
    aptt = fields.Float(string="APTT (seconds)", tracking=True)
    blood_sugar = fields.Float(string="Blood Sugar (mg/dL)", tracking=True)
    creatinine = fields.Float(string="Creatinine (mg/dL)", tracking=True)
    hepatitis_b = fields.Selection([
        ('positive', 'Positive'),
        ('negative', 'Negative'),
        ('not_tested', 'Not Tested')
    ], string="Hepatitis B", default='not_tested', tracking=True)
    hepatitis_c = fields.Selection([
        ('positive', 'Positive'),
        ('negative', 'Negative'),
        ('not_tested', 'Not Tested')
    ], string="Hepatitis C", default='not_tested', tracking=True)
    hiv = fields.Selection([
        ('positive', 'Positive'),
        ('negative', 'Negative'),
        ('not_tested', 'Not Tested')
    ], string="HIV", default='not_tested', tracking=True)
    
    # Remarks
    remarks = fields.Text(string="Remarks", tracking=True)
    
    # Medical History Questions
    family_history_hair_loss = fields.Text(string="Family history of hair loss?", tracking=True)
    hair_loss_ongoing = fields.Text(string="Is hair loss still going on?", tracking=True)
    other_hair_problems = fields.Text(string="Any other hair problem?", tracking=True)
    dandruff = fields.Boolean(string="Dandruff", tracking=True)
    itching = fields.Boolean(string="Itching", tracking=True) 
    white_hairs = fields.Boolean(string="White hairs", tracking=True)
    pimples_scalp = fields.Boolean(string="Pimples on scalp", tracking=True)
    known_medical_problems = fields.Text(string="Any known medical problem? (High B.P./Low B.P./High Sugar)", tracking=True)
    smoking_tobacco = fields.Text(string="Do you smoke/Tobacco?", tracking=True)
    drink_alcohol = fields.Text(string="Drink alcohol?", tracking=True)
    previous_medical_treatment = fields.Text(string="Any medical treatment done before?", tracking=True)
    current_hair_treatment = fields.Text(string="Any hair treatment at present doing?", tracking=True)
    
    # Detailed Donor Area Assessment
    donor_hair_quality = fields.Selection([
        ('thin', 'Thin'),
        ('average', 'Average'), 
        ('thick', 'Thick'),
        ('white', 'White')
    ], string="Quality of Hair", tracking=True)
    donor_density_grade = fields.Selection([
        ('good', 'Good'),
        ('average', 'Average'),
        ('weak', 'Weak')
    ], string="Density", tracking=True)
    donor_skin_quality = fields.Selection([
        ('hard', 'Hard'),
        ('soft', 'Soft'),
        ('scars', 'Scars')
    ], string="Donor Skin Quality", tracking=True)
    donor_skin_condition = fields.Selection([
        ('pimple', 'Pimple'),
        ('dandruff', 'Dandruff'),
        ('keloid', 'Keloid')
    ], string="Skin Condition", tracking=True)
    approx_graft_1st_ht = fields.Integer(string="Approx. Possible Graft In 1st HT", tracking=True)
    approx_graft_2nd_ht = fields.Integer(string="2nd HT", tracking=True)
    beard_area_hair_graft_quality = fields.Selection([
        ('thin', 'Thin'),
        ('average', 'Average'),
        ('thick', 'Thick'),
        ('white', 'White')
    ], string="Beard Area Hair Graft Quality", tracking=True)
    
    # Detailed Baldness Assessment
    grade_of_baldness = fields.Char(string="Grade Of Baldness", tracking=True)
    totally_bald_area = fields.Float(string="Totally Bald Area", tracking=True)
    partially_bald_area = fields.Float(string="Partially Bald Area", tracking=True) 
    no_of_sessions_required = fields.Integer(string="No. Of Session Required", tracking=True)
    actual_graft_requirement = fields.Integer(string="Actual Graft Requirement", tracking=True)
    graft_for_planning = fields.Integer(string="Graft For Planning", tracking=True)
    recipient_skin_quality = fields.Selection([
        ('good', 'Good'),
        ('average', 'Average'),
        ('poor', 'Poor')
    ], string="Recipient Skin Quality", tracking=True)
    prp_advised = fields.Boolean(string="PRP Advised", tracking=True)
    
    # Planning and Expectation
    planning_date = fields.Date(string="Planning Date", tracking=True)
    patient_expectation = fields.Text(string="Patient Expectation", tracking=True)
    followed_by = fields.Char(string="Followed By", tracking=True)
    
    # Specific Blood Investigation Tests
    cbc_done = fields.Boolean(string="Complete Blood Count (CBC)")
    rbs_done = fields.Boolean(string="Random Blood Sugar (RBS)")
    pt_inr_done = fields.Boolean(string="Prothrombin Time & INR")
    crp_done = fields.Boolean(string="C-Reactive Protein (CRP)")
    bt_ct_done = fields.Boolean(string="Bleeding Time (BT) & Clotting Time (CT)")
    hiv_hbsag_hcv_done = fields.Boolean(string="HIV & HbsAg & HCV (Hepatitis C)")
    ecg_chest_xray_done = fields.Boolean(string="ECG and Chest X-Ray")
    md_physician_fitness = fields.Boolean(string="M.D. Physician Fitness")
    other_investigations = fields.Text(string="Others", tracking=True)

    # Donor Area Assessment
    donor_area_density = fields.Float(string="Donor Area Density (grafts/cm²)", tracking=True)
    donor_area_quality = fields.Selection([
        ('excellent', 'Excellent'),
        ('good', 'Good'),
        ('fair', 'Fair'),
        ('poor', 'Poor')
    ], string="Donor Area Quality", tracking=True)

    scalp_laxity = fields.Selection([
        ('tight', 'Tight'),
        ('medium', 'Medium'),
        ('loose', 'Loose')
    ], string="Scalp Laxity", tracking=True)

    # Recipient Area
    balding_pattern = fields.Selection([
        ('norwood_1', 'Norwood I'),
        ('norwood_2', 'Norwood II'),
        ('norwood_3', 'Norwood III'),
        ('norwood_4', 'Norwood IV'),
        ('norwood_5', 'Norwood V'),
        ('norwood_6', 'Norwood VI'),
        ('norwood_7', 'Norwood VII'),
        ('ludwig_1', 'Ludwig I'),
        ('ludwig_2', 'Ludwig II'),
        ('ludwig_3', 'Ludwig III')
    ], string="Balding Pattern", tracking=True)

    area_to_cover = fields.Float(string="Area to Cover (cm²)", tracking=True)
    required_grafts = fields.Integer(string="Required Grafts", tracking=True)
    available_grafts = fields.Integer(string="Available Grafts", tracking=True)

    # Assessment Results
    feasibility = fields.Selection([
        ('excellent', 'Excellent Candidate'),
        ('good', 'Good Candidate'),
        ('fair', 'Fair Candidate'),
        ('poor', 'Poor Candidate'),
        ('not_suitable', 'Not Suitable')
    ], string="Feasibility Assessment", tracking=True)

    recommended_technique = fields.Selection([
        ('fue', 'FUE (Follicular Unit Extraction)'),
        ('fut', 'FUT (Follicular Unit Transplantation)'),
        ('dhi', 'DHI (Direct Hair Implantation)'),
        ('combination', 'Combination Technique')
    ], string="Recommended Technique", tracking=True)

    sessions_required = fields.Integer(string="Sessions Required", default=1, tracking=True)
    grafts_per_session = fields.Integer(string="Grafts per Session", tracking=True)

    # Treatment Plan
    pre_surgery_instructions = fields.Text(string="Pre-Surgery Instructions", tracking=True)
    post_surgery_care = fields.Text(string="Post-Surgery Care", tracking=True)
    expected_results = fields.Text(string="Expected Results", tracking=True)
    cost_estimate = fields.Float(string="Cost Estimate", tracking=True)

    # Assessment Notes
    notes = fields.Text(string="Assessment Notes", tracking=True)
    recommendations = fields.Text(string="Recommendations", tracking=True)
    follow_up_date = fields.Date(string="Follow-up Date", tracking=True)

    # ============================================================================
    # MULTIPLE IMAGES SUPPORT
    # ============================================================================
    image_ids = fields.One2many('hospital.hair.transplant.vital.image', 'hair_transplant_vital_id', string="Assessment Images")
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
            'res_model': 'hospital.hair.transplant.vital.image',
            'view_mode': 'kanban,list,form',
            'domain': [('hair_transplant_vital_id', '=', self.id)],
            'context': {
                'default_hair_transplant_vital_id': self.id,
                'default_name': f'Hair Transplant Assessment {fields.Date.today()}'
            }
        }

    # ============================================================================
    # SAVE AND NAVIGATION ACTIONS
    # ============================================================================
    def action_save_hair_transplant_vital(self):
        """Save and return to hair transplant assessments list"""
        return {
            'type': 'ir.actions.act_window',
            'name': 'Hair Transplant Assessments',
            'res_model': 'hospital.hair.transplant.vital',
            'view_mode': 'list,form',
            'target': 'current',
        }

    def action_go_back(self):
        """Go back to hair transplant assessments list"""
        return {
            'type': 'ir.actions.act_window',
            'name': 'Hair Transplant Assessments',
            'res_model': 'hospital.hair.transplant.vital',
            'view_mode': 'list',
            'target': 'current',
        }

    @api.model_create_multi
    def create(self, vals_list):
        """Override create to log activity"""
        hair_vitals = super().create(vals_list)
        
        for hair_vital in hair_vitals:
            # Log hair transplant vital creation activity
            self.env['hospital.user.activity.log'].log_activity(
                user_id=self.env.user.id,
                activity_type='hair_vital',
                patient_id=hair_vital.patient_id.id,
                hair_vital_id=hair_vital.id,
                description=f"Hair transplant vital assessment created for {hair_vital.patient_id.name}"
            )
        
        return hair_vitals

    def write(self, vals):
        """Override write to log updates"""
        result = super().write(vals)
        
        # Log hair transplant vital update activity
        for record in self:
            self.env['hospital.user.activity.log'].log_activity(
                user_id=self.env.user.id,
                activity_type='hair_vital_update',
                patient_id=record.patient_id.id,
                hair_vital_id=record.id,
                description=f"Hair transplant vital assessment updated for {record.patient_id.name}"
            )
        
        return result