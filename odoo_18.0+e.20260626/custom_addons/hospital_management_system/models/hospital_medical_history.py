from odoo import models, fields, api


class HospitalMedicalHistory(models.Model):
    _name = 'hospital.medical.history'
    _description = 'Medical Prescription'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    patient_id = fields.Many2one('hospital.patient', string="Patient", required=True, tracking=True)
    patient_age = fields.Char(string="Age", related='patient_id.age', store=True)
    patient_name = fields.Char(string="Patient Name", related='patient_id.name', store=True)
    patient_image = fields.Image(string="Patient Photo", related='patient_id.image_small', store=True)

    # Add patient PAT ID field for the prescription list
    patient_pat_id = fields.Char(string="Patient ID", related='patient_id.patient_id', store=True,
                                 readonly=True)

    # Smart Button Count Fields
    appointment_count = fields.Integer(compute='_compute_patient_counts')
    ht_consultant_count = fields.Integer(compute='_compute_patient_counts')
    opportunity_count = fields.Integer(compute='_compute_patient_counts')
    past_prescription_count = fields.Integer(compute='_compute_patient_counts')
    service_booking_count = fields.Integer(compute='_compute_patient_counts')
    session_payment_count = fields.Integer(compute='_compute_patient_counts')
    surgery_schedule_count = fields.Integer(compute='_compute_patient_counts')

    @api.depends('patient_id')
    def _compute_patient_counts(self):
        """Compute smart button counts for selected patient"""
        for record in self:
            if record.patient_id and record.patient_id.id:
                # Count appointments for this patient
                record.appointment_count = self.env['hospital.appointment'].search_count([
                    ('patient_id', '=', record.patient_id.id)
                ])


                # Count HT consultant (hair transplant vital) for this patient
                record.ht_consultant_count = self.env['hospital.hair.transplant.vital'].search_count([
                    ('patient_id', '=', record.patient_id.id)
                ])

                # Count past prescriptions for this patient - handle NewId case
                if hasattr(record, '_origin') and record._origin:
                    exclude_id = record._origin.id
                else:
                    exclude_id = record.id if record.id else 0

                record.past_prescription_count = self.env['hospital.medical.history'].search_count([
                    ('patient_id', '=', record.patient_id.id),
                    ('id', '!=', exclude_id)
                ])

                # Count opportunities for this patient
                record.opportunity_count = self.env['crm.lead'].search_count([
                    ('partner_id', '=', record.patient_id.id)
                ])


                # Count service bookings
                record.service_booking_count = self.env['hospital.service.booking'].search_count([
                    ('patient_id', '=', record.patient_id.id)
                ])

                # Count session payments
                record.session_payment_count = self.env['hospital.service.session.payment'].search_count([
                    ('patient_id', '=', record.patient_id.id)
                ])

                # Count surgery schedules
                record.surgery_schedule_count = self.env['hospital.surgery.schedule'].search_count([
                    ('patient_id', '=', record.patient_id.id)
                ])

            else:
                record.appointment_count = 0
                record.ht_consultant_count = 0
                record.past_prescription_count = 0
                record.opportunity_count = 0
                record.service_booking_count = 0
                record.session_payment_count = 0
                record.surgery_schedule_count = 0
    # Smart Button Action Methods
    def action_view_appointments(self):
        """View appointments for this patient"""
        return {
            'type': 'ir.actions.act_window',
            'name': 'Patient Appointments',
            'res_model': 'hospital.appointment',
            'view_mode': 'list,form',
            'domain': [('patient_id', '=', self.patient_id.id)],
            'context': {
                'default_patient_id': self.patient_id.id,
                'create': True
            }
        }


    def action_view_ht_consultant(self):
        """View HT consultant (hair transplant vital) for this patient"""
        return {
            'type': 'ir.actions.act_window',
            'name': 'HT Consultant',
            'res_model': 'hospital.hair.transplant.vital',
            'view_mode': 'list,form',
            'domain': [('patient_id', '=', self.patient_id.id)],
            'context': {
                'default_patient_id': self.patient_id.id,
                'create': True
            }
        }

    def action_view_patient_info(self):
        """View patient information"""
        return {
            'type': 'ir.actions.act_window',
            'name': 'Patient Information',
            'res_model': 'hospital.patient',
            'view_mode': 'form',
            'res_id': self.patient_id.id,
        }

    def action_view_past_prescriptions(self):
        """View past prescriptions for this patient"""
        return {
            'type': 'ir.actions.act_window',
            'name': 'Past Prescriptions',
            'res_model': 'hospital.medical.history',
            'view_mode': 'list,form',
            'domain': [
                ('patient_id', '=', self.patient_id.id),
                ('id', '!=', self.id)
            ],
            'context': {
                'default_patient_id': self.patient_id.id,
                'create': True
            }
        }

    def action_view_opportunities(self):
        """View CRM opportunities for this patient"""
        return {
            'type': 'ir.actions.act_window',
            'name': 'Patient Opportunities',
            'res_model': 'crm.lead',
            'view_mode': 'list,form',
            'domain': [('partner_id', '=', self.patient_id.id)],
            'context': {
                'default_partner_id': self.patient_id.id,
                'default_name': f'Opportunity for {self.patient_id.name}',
                'create': True
            }
        }


    def action_view_service_bookings(self):
        """View patient service bookings"""
        return {
            'name': f'{self.patient_id.name} - Service Bookings',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'view_mode': 'list,form,kanban',
            'domain': [('patient_id', '=', self.patient_id.id)],
            'context': {
                'default_patient_id': self.patient_id.id,
            },
            'target': 'current',
        }
    
    def action_create_service_booking(self):
        """Create a new service booking for this patient"""
        return {
            'name': f'New Service Booking - {self.patient_id.name}',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'view_mode': 'form',
            'context': {
                'default_patient_id': self.patient_id.id,
            },
            'target': 'current',
        }
    
    def action_view_session_payments(self):
        """View patient session payments"""
        return {
            'name': f'{self.patient_id.name} - Session Payments',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.session.payment',
            'view_mode': 'list,form',
            'domain': [('patient_id', '=', self.patient_id.id)],
            'context': {
                'default_patient_id': self.patient_id.id,
            },
            'target': 'current',
        }

    def action_view_surgery_schedules(self):
        """View patient surgery schedules"""
        return {
            'name': f'{self.patient_id.name} - Surgery Schedules',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.surgery.schedule',
            'view_mode': 'list,form,calendar,kanban',
            'domain': [('patient_id', '=', self.patient_id.id)],
            'context': {
                'default_patient_id': self.patient_id.id,
            },
            'target': 'current',
        }


    @api.model_create_multi
    def create(self, vals_list):
        """Override create to log medical prescription activity"""
        prescriptions = super().create(vals_list)
        
        for prescription in prescriptions:
            # Log prescription creation activity
            self.env['hospital.user.activity.log'].log_activity(
                user_id=self.env.user.id,
                activity_type='prescription',
                patient_id=prescription.patient_id.id,
                prescription_id=prescription.id,
                description=f"Medical prescription created for {prescription.patient_id.name} by Dr. {prescription.doctor_id.name if prescription.doctor_id else 'N/A'}"
            )
        
        return prescriptions

    def write(self, vals):
        """Override write to log prescription updates"""
        result = super().write(vals)
        
        # Log prescription update activity
        for record in self:
            self.env['hospital.user.activity.log'].log_activity(
                user_id=self.env.user.id,
                activity_type='prescription_update',
                patient_id=record.patient_id.id,
                prescription_id=record.id,
                description=f"Medical prescription updated for {record.patient_id.name}"
            )
        
        return result

    def unlink(self):
        """Override unlink to log prescription deletions"""
        # Log before deletion to capture patient info
        for record in self:
            self.env['hospital.user.activity.log'].log_activity(
                user_id=self.env.user.id,
                activity_type='prescription_delete',
                patient_id=record.patient_id.id,
                description=f"Medical prescription deleted for {record.patient_id.name}"
            )
        
        return super().unlink()

    # Doctor field
    doctor_id = fields.Many2one(
        'res.partner',
        string="Doctor",
        required=True,
        domain="['&', ('is_company', '=', False), '|', ('category_id.name', 'ilike', 'doctor'), ('category_id.name', 'ilike', 'consultant')]",
        help="Select the doctor who is treating this patient",
        tracking=True
    )

    treatment_line_ids = fields.One2many(
        'hospital.treatment',
        'history_id',
        string='Treatment Plans'
    )

    pre_treatment_advice = fields.Text(
        string="Pre Treatment Advice",
        help="Instructions to follow before treatment",
        tracking=True
    )

    post_treatment_advice = fields.Text(
        string="Post Treatment Advice",
        help="Care instructions after treatment",
        tracking=True
    )

    diagnosis_date = fields.Date(string="Diagnosed On", tracking=True)
    condition = fields.Char(string="Condition", tracking=True)
    notes = fields.Text(string="Details", tracking=True)

    # Surgery Date field
    surgery_date = fields.Date(string="Surgery Date", help="Date when surgery is scheduled or performed", tracking=True)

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

        # Urine Tests
        ('urine_routine', 'Urine Routine & Microscopy'),
        ('urine_culture', 'Urine Culture & Sensitivity'),
        ('24hr_urine', '24-Hour Urine Collection'),
        ('urine_protein', 'Urine Protein Test'),

        # Cardiac Tests
        ('ecg', 'ECG (Electrocardiogram)'),
        ('echo', 'Echocardiogram'),
        ('stress_test', 'Cardiac Stress Test'),
        ('holter_monitor', 'Holter Monitor'),
        ('cardiac_enzymes', 'Cardiac Enzymes'),

        # Imaging Tests
        ('chest_xray', 'Chest X-Ray'),
        ('abdominal_xray', 'Abdominal X-Ray'),
        ('ct_scan', 'CT Scan'),
        ('mri', 'MRI Scan'),
        ('ultrasound', 'Ultrasound'),
        ('mammography', 'Mammography'),
        ('bone_density', 'Bone Density (DEXA)'),
        ('pet_scan', 'PET Scan'),

        # Respiratory Tests
        ('pulmonary_function', 'Pulmonary Function Test'),
        ('arterial_blood_gas', 'Arterial Blood Gas (ABG)'),
        ('sputum_test', 'Sputum Examination'),

        # Neurological Tests
        ('eeg', 'EEG (Electroencephalogram)'),
        ('nerve_conduction', 'Nerve Conduction Study'),
        ('lumbar_puncture', 'Lumbar Puncture (CSF)'),

        # Cancer Screening
        ('pap_smear', 'Pap Smear'),
        ('psa', 'PSA (Prostate)'),
        ('tumor_markers', 'Tumor Markers'),
        ('colonoscopy', 'Colonoscopy'),
        ('biopsy', 'Tissue Biopsy'),

        # Infectious Disease Tests
        ('hepatitis_panel', 'Hepatitis Panel'),
        ('hiv_test', 'HIV Test'),
        ('covid_test', 'COVID-19 Test'),
        ('tuberculosis', 'Tuberculosis Test'),
        ('malaria', 'Malaria Test'),
        ('dengue', 'Dengue Test'),

        # Hormonal Tests
        ('hormone_panel', 'Hormone Panel'),
        ('testosterone', 'Testosterone'),
        ('estrogen', 'Estrogen'),
        ('cortisol', 'Cortisol'),
        ('growth_hormone', 'Growth Hormone'),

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

        # ==================== SKIN & AESTHETIC TESTS ====================

        # Dermatological Examination
        ('skin_examination', 'Comprehensive Skin Examination'),
        ('mole_mapping', 'Mole Mapping'),
        ('skin_cancer_screening', 'Skin Cancer Screening'),
        ('dermatoscopy', 'Dermatoscopy'),

        # Allergy & Sensitivity Tests
        ('patch_test', 'Patch Test'),
        ('skin_prick_test', 'Skin Prick Test'),
        ('contact_allergy_test', 'Contact Allergy Test'),
        ('cosmetic_allergy_test', 'Cosmetic Allergy Test'),

        # Skin Analysis & Assessment
        ('skin_type_analysis', 'Skin Type Analysis'),
        ('skin_aging_assessment', 'Skin Aging Assessment'),
        ('pigmentation_analysis', 'Pigmentation Analysis'),
        ('wrinkle_assessment', 'Wrinkle Assessment'),
        ('acne_assessment', 'Acne Assessment'),
        ('rosacea_assessment', 'Rosacea Assessment'),

        # UV & Sun Damage
        ('uv_damage_assessment', 'UV Damage Assessment'),
        ('wood_lamp_examination', 'Wood\'s Lamp Examination'),
        ('skin_photo_damage', 'Skin Photo Damage Analysis'),

        # Skin Biopsy & Pathology
        ('skin_biopsy', 'Skin Biopsy'),
        ('punch_biopsy', 'Punch Biopsy'),
        ('shave_biopsy', 'Shave Biopsy'),
        ('excisional_biopsy', 'Excisional Biopsy'),

        # Aesthetic Assessment
        ('botox_assessment', 'Botox Assessment'),
        ('filler_assessment', 'Dermal Filler Assessment'),
        ('laser_treatment_assessment', 'Laser Treatment Assessment'),
        ('chemical_peel_assessment', 'Chemical Peel Assessment'),
        ('microneedling_assessment', 'Microneedling Assessment'),

        # Skin Conditions Testing
        ('psoriasis_assessment', 'Psoriasis Assessment'),
        ('eczema_assessment', 'Eczema Assessment'),
        ('fungal_test', 'Fungal Test (KOH)'),
        ('bacterial_culture', 'Bacterial Culture'),
        ('viral_culture', 'Viral Culture'),

        # Body Contouring Assessment
        ('body_fat_analysis', 'Body Fat Analysis'),
        ('cellulite_assessment', 'Cellulite Assessment'),
        ('skin_elasticity_test', 'Skin Elasticity Test'),
        ('body_contouring_consultation', 'Body Contouring Consultation'),

        # ==================== SPECIALIZED AESTHETIC TESTS ====================

        # Laser Treatment Pre-Assessment
        ('laser_skin_type', 'Laser Skin Type Assessment'),
        ('fitzpatrick_scale', 'Fitzpatrick Skin Scale'),
        ('melasma_assessment', 'Melasma Assessment'),
        ('hair_removal_assessment', 'Laser Hair Removal Assessment'),

        # Injectable Treatment Assessment
        ('facial_anatomy_assessment', 'Facial Anatomy Assessment'),
        ('muscle_movement_analysis', 'Muscle Movement Analysis'),
        ('volume_loss_assessment', 'Volume Loss Assessment'),

        # Other Specialized Tests
        ('visia_skin_analysis', 'VISIA Skin Analysis'),
        ('skin_hydration_test', 'Skin Hydration Test'),
        ('sebum_production_test', 'Sebum Production Test'),
        ('skin_ph_test', 'Skin pH Test'),

    ], string="Test Type", tracking=True)

    test_type_ids = fields.Many2many(
        'hospital.test.type',
        string="Test Types",
        help="Select all applicable test types",
        tracking=True
    )

    medicine_line_ids = fields.One2many('hospital.medicine.line', 'history_id', string="Medicines")

    def get_active_treatments(self):
        """Get all active treatments for this patient"""
        return self.treatment_line_ids.filtered(lambda t: t.treatment_status in ['planned', 'ongoing'])

    def get_completed_treatments(self):
        """Get all completed treatments for this patient"""
        return self.treatment_line_ids.filtered(lambda t: t.treatment_status == 'completed')

    # Enhanced search functionality for the prescription list
    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        """Enhanced search for medical history records"""
        if args is None:
            args = []

        if name:
            # Search by patient name or doctor name
            domain = [
                '|', '|',
                ('patient_name', operator, name),
                ('doctor_id.name', operator, name),
                ('condition', operator, name)
            ]
            args = domain + args

        return super().name_search(name='', args=args, operator=operator, limit=limit)

    def name_get(self):
        """Enhanced display name for medical history"""
        result = []
        for record in self:
            # Format: "Patient Name - Dr. Doctor Name"
            name_parts = []

            if record.patient_name:
                name_parts.append(record.patient_name)

            if record.doctor_id:
                name_parts.append(f"Dr. {record.doctor_id.name}")

            if record.diagnosis_date:
                name_parts.append(f"[{record.diagnosis_date}]")

            display_name = " - ".join(name_parts) if name_parts else "Medical Record"
            result.append((record.id, display_name))

        return result

    def action_save_patient(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Medical History',
            'res_model': 'hospital.medical.history',
            'view_mode': 'list,form',
            'target': 'current',
        }

    def get_next_appointment_date(self):
        """Get the next confirmed appointment date/time for this patient"""
        self.ensure_one()
        today = fields.Datetime.now()
        appointment = self.env['hospital.appointment'].search([
            ('patient_id', '=', self.patient_id.id),
            ('state', '=', 'confirmed'),
            ('appointment_date', '>=', today)
        ], order='appointment_date asc', limit=1)
        
        if appointment:
            return appointment.appointment_date.strftime('%d-%m-%Y %I:%M %p')
        return False

    def get_next_surgery_date(self):
        """Get the next confirmed surgery date/time for this patient"""
        self.ensure_one()
        today = fields.Datetime.now()
        surgery = self.env['hospital.surgery.schedule'].search([
            ('patient_id', '=', self.patient_id.id),
            ('state', '=', 'confirmed'),
            ('surgery_datetime', '>=', today)
        ], order='surgery_datetime asc', limit=1)
        
        if surgery:
            return surgery.surgery_datetime.strftime('%d-%m-%Y %I:%M %p')
        return False

    def action_print_prescription(self):
        """Print prescription - SIMPLE VERSION THAT WORKS"""
        self.ensure_one()

        # Method 1: Try the standard way first
        try:
            report = self.env['ir.actions.report']._get_report_from_name(
                'hospital_management_system.prescription_report_template')
            return report.report_action(self)
        except:
            # Method 2: Fallback to direct PDF generation
            try:
                return self.env.ref('hospital_management_system.action_report_prescription').report_action(self)
            except:
                # Method 3: Last resort - show error message
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Report Error',
                        'message': 'Prescription report is not available. Please contact system administrator.',
                        'type': 'warning',
                    }
                }