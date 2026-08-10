# models/ht_medical_prescription.py - HT Medical Prescription - SAME FORMAT AS MEDICAL PRESCRIPTION
from odoo import models, fields, api


class HTMedicalPrescription(models.Model):
    _name = 'hospital.ht.medical.prescription'
    _description = 'HT Medical Prescription'

    # Basic Patient Information - SAME AS MEDICAL PRESCRIPTION
    patient_id = fields.Many2one('hospital.patient', string="Patient", required=True)
    patient_age = fields.Char(string="Age", related='patient_id.age', store=True)
    patient_name = fields.Char(string="Patient Name", related='patient_id.name', store=True)
    patient_mobile = fields.Char(string="Patient Mobile", related='patient_id.contact_number', store=True, readonly=True)

    # Doctor field - SAME AS MEDICAL PRESCRIPTION
    doctor_id = fields.Many2one(
        'res.partner',
        string="Doctor",
        required=True,
        domain="['&', ('is_company', '=', False), '|', ('category_id.name', 'ilike', 'doctor'), ('category_id.name', 'ilike', 'consultant')]",
        help="Select the doctor who is treating this patient"
    )

    # Treatment Plans - Use HT-specific treatment or create computed field to work with existing
    treatment_line_ids = fields.One2many(
        'hospital.ht.treatment.line',
        'ht_prescription_id',
        string='Treatment Plans'
    )

    # Advice Fields - SAME AS MEDICAL PRESCRIPTION
    pre_treatment_advice = fields.Text(
        string="Pre Treatment Advice",
        help="Instructions to follow before treatment"
    )

    post_treatment_advice = fields.Text(
        string="Post Treatment Advice",
        help="Care instructions after treatment"
    )

    # Basic Fields - SAME AS MEDICAL PRESCRIPTION
    diagnosis_date = fields.Date(string="Diagnosed On")
    condition = fields.Char(string="Condition")
    notes = fields.Text(string="Details")
    surgery_date = fields.Date(string="Surgery Date", help="Date when surgery is scheduled or performed")
    # Test Type Field - SAME AS MEDICAL PRESCRIPTION WITH HT-SPECIFIC OPTIONS
    test_type = fields.Selection([
        # ==================== GENERAL MEDICAL TESTS ====================

        # Blood Tests
        ('complete_blood_count', 'Complete Blood Count (CBC)'),
        ('blood_glucose', 'Blood Glucose Test'),
        ('hba1c', 'HbA1c (Diabetes)'),
        ('lipid_profile', 'Lipid Profile'),
        ('liver_function', 'Liver Function Test (LFT)'),
        ('kidney_function', 'Kidney Function Test (KFT)'),
        ('thyroid_function', 'Thyroid Function Test (TFT)'),
        ('vitamin_d', 'Vitamin D Test'),
        ('vitamin_b12', 'Vitamin B12 Test'),
        ('iron_studies', 'Iron Studies'),
        ('esr_crp', 'ESR & CRP'),
        ('blood_electrolytes', 'Blood Electrolytes'),
        ('coagulation_profile', 'Coagulation Profile (PT/INR, APTT)'),
        ('blood_group', 'Blood Grouping & Cross Matching'),

        # ==================== HAIR TRANSPLANT SPECIFIC TESTS ====================

        # Pre-Surgery Blood Tests
        ('ht_blood_workup', 'HT Pre-Surgery Blood Workup'),
        ('ht_coagulation', 'HT Coagulation Profile'),
        ('ht_infection_screen', 'HT Infection Screening'),

        # Hair & Scalp Analysis
        ('scalp_examination', 'Scalp Examination'),
        ('hair_analysis', 'Hair Analysis'),
        ('hair_density_test', 'Hair Density Test'),
        ('hair_pull_test', 'Hair Pull Test'),
        ('trichoscopy', 'Trichoscopy'),
        ('hair_microscopy', 'Hair Microscopy'),

        # Donor Area Assessment
        ('donor_area_assessment', 'Donor Area Assessment'),
        ('donor_hair_quality', 'Donor Hair Quality Test'),
        ('scalp_laxity_test', 'Scalp Laxity Test'),

        # Hormonal Tests for Hair Loss
        ('androgenic_alopecia_panel', 'Androgenic Alopecia Panel'),
        ('dht_test', 'DHT (Dihydrotestosterone) Test'),
        ('thyroid_hair_loss', 'Thyroid Function for Hair Loss'),
        ('iron_hair_loss', 'Iron Studies for Hair Loss'),
        ('hormonal_hair_profile', 'Hormonal Hair Loss Profile'),

        # Specialized Hair Tests
        ('norwood_scale_assessment', 'Norwood Scale Assessment'),
        ('ludwig_scale_assessment', 'Ludwig Scale Assessment'),
        ('hair_transplant_consultation', 'Hair Transplant Consultation'),
        ('fut_assessment', 'FUT Assessment'),
        ('fue_assessment', 'FUE Assessment'),

    ], string="Test Type")

    # Test Types - SAME AS MEDICAL PRESCRIPTION
    test_type_ids = fields.Many2many(
        'hospital.test.type',
        string="Test Types",
        help="Select all applicable test types"
    )

    # Medicine Lines - SAME AS MEDICAL PRESCRIPTION (but with correct relationship)
    medicine_line_ids = fields.One2many('hospital.ht.medicine.line', 'ht_prescription_id', string="Medicines")
    # Helper Methods - SAME AS MEDICAL PRESCRIPTION
    def get_active_treatments(self):
        """Get all active treatments for this patient"""
        return self.treatment_line_ids.filtered(lambda t: t.treatment_status in ['planned', 'ongoing'])

    def get_completed_treatments(self):
        """Get all completed treatments for this patient"""
        return self.treatment_line_ids.filtered(lambda t: t.treatment_status == 'completed')

    # Enhanced search functionality - SAME AS MEDICAL PRESCRIPTION
    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        """Enhanced search for HT prescription records"""
        if args is None:
            args = []

        if name:
            # Search by patient name, mobile, or doctor name
            domain = [
                '|', '|', '|',
                ('patient_name', operator, name),
                ('patient_mobile', operator, name),
                ('doctor_id.name', operator, name),
                ('condition', operator, name)
            ]
            args = domain + args

        return super().name_search(name='', args=args, operator=operator, limit=limit)

    def name_get(self):
        """Enhanced display name for HT prescription - SAME AS MEDICAL PRESCRIPTION"""
        result = []
        for record in self:
            # Format: "Patient Name (Mobile) - Dr. Doctor Name"
            name_parts = []

            if record.patient_name:
                patient_info = record.patient_name
                if record.patient_mobile:
                    patient_info += f" ({record.patient_mobile})"
                name_parts.append(patient_info)

            if record.doctor_id:
                name_parts.append(f"Dr. {record.doctor_id.name}")

            if record.diagnosis_date:
                name_parts.append(f"[{record.diagnosis_date}]")

            display_name = " - ".join(name_parts) if name_parts else "HT Medical Record"
            result.append((record.id, display_name))

        return result

    def action_save_patient(self):
        """Save and return to list - SAME AS MEDICAL PRESCRIPTION"""
        return {
            'type': 'ir.actions.act_window',
            'name': 'HT Medical Prescription',
            'res_model': 'hospital.ht.medical.prescription',
            'view_mode': 'list,form',
            'target': 'current',
        }

    def action_print_prescription(self):
        """Print HT prescription - SAME AS MEDICAL PRESCRIPTION"""
        self.ensure_one()

        # Method 1: Try the standard way first
        try:
            report = self.env['ir.actions.report']._get_report_from_name(
                'hospital_management_system.ht_prescription_report_template')
            return report.report_action(self)
        except Exception as e:
            # Method 2: Fallback to direct PDF generation
            try:
                return self.env.ref('hospital_management_system.action_report_ht_prescription').report_action(self)
            except Exception as e2:
                # Method 3: Last resort - show error message
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Report Error',
                        'message': f'HT Prescription report error: {str(e)} / {str(e2)}',
                        'type': 'warning',
                    }
                }