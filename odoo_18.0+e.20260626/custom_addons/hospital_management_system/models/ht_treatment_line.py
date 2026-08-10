# models/ht_treatment_line.py - HT Treatment Line for Hair Transplant Procedures
from odoo import models, fields, api


class HTTreatmentLine(models.Model):
    _name = 'hospital.ht.treatment.line'
    _description = 'HT Treatment Line'

    ht_prescription_id = fields.Many2one('hospital.ht.medical.prescription', string="HT Medical Prescription", ondelete='cascade')

    # HT-Specific Treatment Categories
    treatment_category = fields.Selection([
        ('preparation', 'Pre-Surgery Preparation'),
        ('extraction', 'Graft Extraction'),
        ('implantation', 'Graft Implantation'),
        ('post_care', 'Post-Surgery Care'),
        ('follow_up', 'Follow-up Treatment'),
        ('maintenance', 'Maintenance Treatment'),
        ('correction', 'Correction/Touch-up')
    ], string="Treatment Category", required=True)

    # HT Treatment Types
    treatment_name = fields.Selection([
        # Main HT Procedures
        ('fue_extraction', 'FUE (Follicular Unit Extraction)'),
        ('fut_extraction', 'FUT (Follicular Unit Transplantation)'),
        ('dhi_implantation', 'DHI (Direct Hair Implantation)'),
        ('fue_sapphire', 'Sapphire FUE'),
        ('robotic_fue', 'Robotic FUE'),
        
        # Preparation Treatments
        ('scalp_preparation', 'Scalp Preparation'),
        ('donor_area_shaving', 'Donor Area Shaving'),
        ('local_anesthesia', 'Local Anesthesia'),
        ('sedation', 'Conscious Sedation'),
        
        # Supporting Treatments
        ('prp_therapy', 'PRP Therapy'),
        ('stem_cell_therapy', 'Stem Cell Therapy'),
        ('scalp_micropigmentation', 'Scalp Micropigmentation'),
        ('laser_therapy', 'Low-Level Laser Therapy'),
        ('mesotherapy', 'Mesotherapy for Scalp'),
        
        # Post-Care Treatments
        ('wound_care', 'Wound Care'),
        ('bandage_removal', 'Bandage Removal'),
        ('suture_removal', 'Suture Removal'),
        ('scalp_massage', 'Therapeutic Scalp Massage'),
        ('washing_instruction', 'First Hair Wash'),
        
        # Follow-up Treatments
        ('progress_assessment', 'Progress Assessment'),
        ('touch_up_procedure', 'Touch-up Procedure'),
        ('scar_treatment', 'Scar Treatment'),
        ('density_enhancement', 'Density Enhancement'),
        
        ('other', 'Other HT Treatment')
    ], string="Treatment Name", required=True)

    # Treatment Details
    technique_details = fields.Text(string="Technique Details", 
                                  help="Specific details about the technique used")
    
    area_treated = fields.Selection([
        ('frontal_hairline', 'Frontal Hairline'),
        ('temporal_regions', 'Temporal Regions'),
        ('mid_scalp', 'Mid Scalp'),
        ('crown', 'Crown'),
        ('vertex', 'Vertex'),
        ('donor_area', 'Donor Area'),
        ('full_scalp', 'Full Scalp'),
        ('eyebrows', 'Eyebrows'),
        ('beard', 'Beard'),
        ('mustache', 'Mustache'),
        ('body_hair', 'Body Hair'),
        ('other', 'Other Area')
    ], string="Area Treated")

    # Graft Information
    grafts_planned = fields.Integer(string="Grafts Planned")
    grafts_extracted = fields.Integer(string="Grafts Extracted")
    grafts_implanted = fields.Integer(string="Grafts Implanted")
    graft_survival_rate = fields.Float(string="Expected Survival Rate (%)", default=95.0)
    
    # Session Information
    session_number = fields.Integer(string="Session Number", default=1)
    session_duration = fields.Float(string="Duration (Hours)", help="Expected duration in hours")
    sessions_required = fields.Integer(string="Total Sessions Required", default=1)
    interval_between_sessions = fields.Integer(string="Interval Between Sessions (Days)", default=90)

    # Scheduling
    scheduled_date = fields.Datetime(string="Scheduled Date")
    actual_start_time = fields.Datetime(string="Actual Start Time")
    actual_end_time = fields.Datetime(string="Actual End Time")
    
    # Status
    treatment_status = fields.Selection([
        ('scheduled', 'Scheduled'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('postponed', 'Postponed'),
        ('cancelled', 'Cancelled'),
        ('requires_revision', 'Requires Revision')
    ], string="Status", default='scheduled')

    # Quality Metrics
    patient_comfort = fields.Selection([
        ('1', 'Very Uncomfortable'),
        ('2', 'Uncomfortable'),
        ('3', 'Neutral'),
        ('4', 'Comfortable'),
        ('5', 'Very Comfortable')
    ], string="Patient Comfort Level")

    complications = fields.Text(string="Complications", 
                              help="Any complications that occurred during treatment")
    
    # Results and Follow-up
    immediate_results = fields.Text(string="Immediate Results",
                                  help="Results visible immediately after treatment")
    
    expected_results = fields.Text(string="Expected Results",
                                 help="What results to expect and when")
    
    next_session_notes = fields.Text(string="Next Session Notes",
                                   help="Notes for the next treatment session")

    # Staff and Equipment
    primary_surgeon = fields.Many2one('res.users', string="Primary Surgeon")
    assisting_staff = fields.Many2many('res.users', string="Assisting Staff")
    equipment_used = fields.Text(string="Equipment Used")
    
    # Cost Information
    treatment_cost = fields.Float(string="Treatment Cost")
    additional_charges = fields.Float(string="Additional Charges")
    
    # Instructions
    pre_treatment_instructions = fields.Text(string="Pre-Treatment Instructions")
    post_treatment_instructions = fields.Text(string="Post-Treatment Instructions")
    
    # Notes
    treatment_notes = fields.Text(string="Treatment Notes")
    
    @api.onchange('treatment_category')
    def _onchange_treatment_category(self):
        """Update treatment options based on category"""
        if self.treatment_category == 'extraction':
            return {
                'domain': {
                    'treatment_name': [('treatment_name', 'in', 
                                     ['fue_extraction', 'fut_extraction', 'robotic_fue', 'fue_sapphire'])]
                }
            }
        elif self.treatment_category == 'implantation':
            return {
                'domain': {
                    'treatment_name': [('treatment_name', 'in', 
                                     ['dhi_implantation', 'fue_sapphire', 'fue_extraction'])]
                }
            }
    
    @api.onchange('treatment_name')
    def _onchange_treatment_name(self):
        """Set default values based on treatment name"""
        if self.treatment_name in ['fue_extraction', 'fut_extraction']:
            self.session_duration = 6.0  # 6 hours typical
            self.graft_survival_rate = 95.0
        elif self.treatment_name == 'dhi_implantation':
            self.session_duration = 8.0  # 8 hours typical
            self.graft_survival_rate = 98.0

    def name_get(self):
        """Custom name display"""
        result = []
        for record in self:
            category = dict(record._fields['treatment_category'].selection)[record.treatment_category] if record.treatment_category else ''
            treatment = dict(record._fields['treatment_name'].selection)[record.treatment_name] if record.treatment_name else ''
            name = f"{category} - {treatment}"
            if record.session_number > 1:
                name += f" (Session {record.session_number})"
            result.append((record.id, name))
        return result
    
    # ============================================================================
    # COMPUTED FIELDS TO MATCH MEDICAL PRESCRIPTION REPORT FORMAT
    # ============================================================================
    
    # Additional fields to match medical prescription report format
    indication = fields.Char(string="Indication", compute="_compute_indication", store=True)
    sessions = fields.Char(string="Sessions", compute="_compute_sessions", store=True) 
    time_intervals = fields.Char(string="Time Intervals", compute="_compute_time_intervals", store=True)
    treatment_area = fields.Selection(related="area_treated", string="Treatment Area", store=True)
    intensity_level = fields.Char(string="Intensity Level", default="Standard")
    start_date = fields.Date(string="Start Date")
    end_date = fields.Date(string="End Date")
    notes = fields.Text(string="Notes")
    side_effects = fields.Text(string="Side Effects")
    
    @api.depends('treatment_category', 'treatment_name')
    def _compute_indication(self):
        for record in self:
            if record.treatment_category:
                record.indication = dict(record._fields['treatment_category'].selection).get(record.treatment_category, '')
            else:
                record.indication = ''
    
    @api.depends('sessions_required', 'session_duration')
    def _compute_sessions(self):
        for record in self:
            if record.sessions_required and record.session_duration:
                record.sessions = f"{record.sessions_required} sessions, {record.session_duration}h each"
            elif record.sessions_required:
                record.sessions = f"{record.sessions_required} session(s)"
            else:
                record.sessions = "1 session"
    
    @api.depends('interval_between_sessions')
    def _compute_time_intervals(self):
        for record in self:
            if record.interval_between_sessions:
                record.time_intervals = f"Every {record.interval_between_sessions} days"
            else:
                record.time_intervals = "As scheduled"