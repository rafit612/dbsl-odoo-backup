# models/ht_medical_line.py - HT Medical Line for Hair Transplant Prescriptions
from odoo import models, fields, api


class HTMedicineLine(models.Model):
    _name = 'hospital.ht.medicine.line'
    _description = 'HT Medicine Prescription Line'

    ht_prescription_id = fields.Many2one('hospital.ht.medical.prescription', string="HT Medical Prescription", ondelete='cascade')
    medicine_name = fields.Many2one('hospital.medicine.master', string="Medicine", required=True)

    # Basic Prescription Info
    dosage = fields.Char(string="Dosage", help="e.g., 500mg, 1 tablet")
    frequency = fields.Selection([
        ('once_daily', 'Once Daily'),
        ('twice_daily', 'Twice Daily'),
        ('thrice_daily', 'Thrice Daily'),
        ('four_times', 'Four Times Daily'),
        ('as_needed', 'As Needed'),
        ('custom', 'Custom')
    ], string="Frequency", default='once_daily')
    
    duration = fields.Char(string="Duration", help="How long to take this medicine (e.g., '7 days', '2 weeks', '1 month')")

    # HT-Specific Time Schedule (different from aesthetic)
    morning_before = fields.Boolean(string="Morning Before Food")
    morning_after = fields.Boolean(string="Morning After Food")
    afternoon_before = fields.Boolean(string="Afternoon Before Food")
    afternoon_after = fields.Boolean(string="Afternoon After Food")
    evening_before = fields.Boolean(string="Evening Before Food")
    evening_after = fields.Boolean(string="Evening After Food")
    night_before = fields.Boolean(string="Night Before Food")
    night_after = fields.Boolean(string="Night After Food")

    # HT-Specific Fields
    medicine_type = fields.Selection([
        ('antibiotic', 'Antibiotic'),
        ('painkiller', 'Painkiller'),
        ('anti_inflammatory', 'Anti-inflammatory'),
        ('vitamin', 'Vitamin/Supplement'),
        ('growth_stimulant', 'Hair Growth Stimulant'),
        ('immunosuppressant', 'Immunosuppressant'),
        ('antifungal', 'Antifungal'),
        ('steroid', 'Steroid'),
        ('other', 'Other')
    ], string="Medicine Type", help="Category of medicine for HT")
    
    purpose = fields.Selection([
        ('pre_surgery', 'Pre-Surgery Preparation'),
        ('post_surgery', 'Post-Surgery Recovery'),
        ('infection_prevention', 'Infection Prevention'),
        ('pain_management', 'Pain Management'),
        ('healing_support', 'Healing Support'),
        ('hair_growth', 'Hair Growth Support'),
        ('maintenance', 'Maintenance'),
        ('complication_treatment', 'Complication Treatment')
    ], string="Purpose", help="Why this medicine is prescribed for HT")

    # Administration Details
    route = fields.Selection([
        ('oral', 'Oral'),
        ('topical', 'Topical Application'),
        ('injection', 'Injection'),
        ('iv', 'Intravenous'),
        ('spray', 'Spray'),
        ('drops', 'Drops')
    ], string="Route", default='oral', help="How to take/apply the medicine")

    # Priority and Status
    priority = fields.Selection([
        ('low', 'Low'),
        ('normal', 'Normal'),
        ('high', 'High'),
        ('critical', 'Critical')
    ], string="Priority", default='normal')

    status = fields.Selection([
        ('prescribed', 'Prescribed'),
        ('dispensed', 'Dispensed'),
        ('started', 'Started'),
        ('completed', 'Completed'),
        ('discontinued', 'Discontinued'),
        ('side_effects', 'Side Effects Reported')
    ], string="Status", default='prescribed')

    # Start and End dates
    start_date = fields.Date(string="Start Date", help="When to start this medicine")
    end_date = fields.Date(string="End Date", help="When to stop this medicine")

    # Special Instructions
    special_instructions = fields.Text(string="Special Instructions", 
                                     help="HT-specific instructions (e.g., 'Take with plenty of water', 'Apply only to transplanted area')")
    
    side_effects_warning = fields.Text(string="Side Effects Warning",
                                     help="Potential side effects to watch for")
    
    notes = fields.Text(string="Doctor's Notes", help="Additional notes from HT consultant")

    # Monitoring
    requires_monitoring = fields.Boolean(string="Requires Monitoring", 
                                       help="Check if this medicine needs regular monitoring")
    monitoring_instructions = fields.Text(string="Monitoring Instructions",
                                        help="How to monitor this medicine's effects")

    # Quantity and Refills
    quantity = fields.Integer(string="Quantity", help="Number of tablets/bottles/units")
    refills_allowed = fields.Integer(string="Refills Allowed", default=0)
    
    @api.onchange('medicine_type', 'purpose')
    def _onchange_medicine_category(self):
        """Set default instructions based on medicine type and purpose"""
        if self.medicine_type == 'antibiotic' and self.purpose == 'post_surgery':
            self.special_instructions = "Take full course even if feeling better. Do not skip doses."
            self.requires_monitoring = True
        elif self.medicine_type == 'painkiller':
            self.special_instructions = "Take with food to avoid stomach upset. Do not exceed recommended dose."
        elif self.medicine_type == 'growth_stimulant':
            self.special_instructions = "Apply only to transplanted area. Avoid contact with eyes."

    def name_get(self):
        """Custom name display"""
        result = []
        for record in self:
            name = f"{record.medicine_name.name} - {record.dosage} ({record.frequency})"
            result.append((record.id, name))
        return result