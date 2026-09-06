# -*- coding: utf-8 -*-

from odoo import models, fields, api
from odoo.exceptions import ValidationError

class MedicalTest(models.Model):
    _name = 'medical.test'
    _description = 'Medical Test Database (Laboratory Tests & Diagnostics)'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'name'
    _order = 'name, category'

    # Basic Information
    name = fields.Char(string="Test Name", required=True, index=True, tracking=True)
    code = fields.Char(string="Test Code", index=True, tracking=True)
    category = fields.Selection([
        ('hematology', 'Hematology'),
        ('diabetes', 'Diabetes/Endocrinology'),
        ('lipid', 'Lipid Profile'),
        ('liver', 'Liver Function'),
        ('kidney', 'Kidney Function'),
        ('thyroid', 'Thyroid Function'),
        ('cardiac', 'Cardiac Markers'),
        ('vitamins', 'Vitamins'),
        ('hormones', 'Hormones'),
        ('urine', 'Urine Analysis'),
        ('microbiology', 'Microbiology'),
        ('tumor', 'Tumor Markers'),
        ('general', 'General Laboratory'),
        ('other', 'Other')
    ], string="Test Category", required=True, index=True, tracking=True)

    test_type = fields.Selection([
        ('single', 'Single Test'),
        ('profile', 'Profile Test'),
        ('culture', 'Culture Test'),
        ('24hour', '24-Hour Test'),
        ('other', 'Other')
    ], string="Test Type", default='single', tracking=True)

    # Pricing Information
    price = fields.Float(string="Price", default=0.0, tracking=True)
    currency = fields.Selection([
        ('BDT', 'Bangladeshi Taka'),
        ('USD', 'US Dollar'),
        ('EUR', 'Euro')
    ], string="Currency", default='BDT')

    # Test Details
    description = fields.Text(string="Description")
    sample_type = fields.Selection([
        ('blood', 'Blood'),
        ('urine', 'Urine'),
        ('stool', 'Stool'),
        ('sputum', 'Sputum'),
        ('saliva', 'Saliva'),
        ('other', 'Other')
    ], string="Sample Type", default='blood', tracking=True)

    reporting_time = fields.Char(string="Reporting Time", help="Time required to get results")
    preparation_required = fields.Boolean(string="Preparation Required", default=False)
    preparation_instructions = fields.Text(string="Preparation Instructions")

    # Reference Values - Enhanced for clinical use
    reference_range_male = fields.Char(string="Male Reference Range", help="Normal range for adult males", tracking=True)
    reference_range_female = fields.Char(string="Female Reference Range", help="Normal range for adult females", tracking=True)
    reference_range_child = fields.Char(string="Child Reference Range", help="Normal range for children/pediatric", tracking=True)
    reference_range_adult = fields.Char(string="Adult Reference Range", help="General adult range (both genders)", tracking=True)
    unit = fields.Char(string="Unit of Measurement", help="e.g., mg/dL, mmol/L, units/L", tracking=True)

    # Additional Reference Information
    critical_low = fields.Char(string="Critical Low Value", help="Critically low value requiring immediate attention")
    critical_high = fields.Char(string="Critical High Value", help="Critically high value requiring immediate attention")
    panic_values = fields.Text(string="Panic Values", help="Values that require immediate physician notification")
    age_specific_ranges = fields.Text(string="Age-Specific Ranges", help="Different ranges for different age groups")

    # Reference Value Validity
    reference_source = fields.Char(string="Reference Source", help="Laboratory or organization that established these ranges")
    last_updated_reference = fields.Date(string="Reference Values Last Updated", help="When reference ranges were last reviewed")

    # Clinical Information
    clinical_significance = fields.Text(string="Clinical Significance", tracking=True)
    indications = fields.Text(string="Test Indications", tracking=True)
    methodology = fields.Char(string="Test Methodology", tracking=True)

    # Enhanced CSV Fields - Data Quality & Analytics
    match_confidence = fields.Float(string="Match Confidence", help="Confidence score for data matching (0.0-1.0)")
    extraction_method = fields.Char(string="Extraction Method", help="Method used to extract this data")
    range_validation_score = fields.Float(string="Range Validation Score", help="Score for reference range validation")
    total_quality_score = fields.Float(string="Total Quality Score", help="Overall data quality score")
    quality_score = fields.Float(string="Quality Score", help="Quality assessment score")

    # Enhanced Test Information
    test_indication = fields.Text(string="Test Indication", help="Clinical indications for ordering this test")
    sample_requirements = fields.Text(string="Sample Requirements", help="Specific sample collection and handling requirements")
    reference_validity = fields.Char(string="Reference Validity", help="Validity period or source of reference ranges")
    subcategory = fields.Char(string="Subcategory", help="More specific category within main category")
    demographics_info = fields.Text(string="Demographics Info", help="Demographic-specific information")
    additional_range_info = fields.Text(string="Additional Range Info", help="Additional reference range information")

    # Status and Management
    is_active = fields.Boolean(string="Active", default=True, tracking=True)
    active = fields.Boolean(string="Archive", default=True, help="Uncheck to archive this test record")

    # Additional Information
    notes = fields.Text(string="Notes")
    last_updated = fields.Datetime(string="Last Updated", default=fields.Datetime.now)

    # Computed Fields
    formatted_price = fields.Char(string="Formatted Price", compute='_compute_formatted_price')

    @api.depends('price', 'currency')
    def _compute_formatted_price(self):
        """Compute formatted price with currency"""
        for record in self:
            if record.price:
                record.formatted_price = f"{record.price:.2f} {record.currency}"
            else:
                record.formatted_price = "Price not available"

    def name_get(self):
        result = []
        for record in self:
            name = f"{record.name}"
            if record.price:
                name += f" ({record.price:.0f} {record.currency})"
            result.append((record.id, name))
        return result

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        """Enhanced search by name, category, and test type"""
        if args is None:
            args = []

        if name:
            domain = ['|', '|', '|',
                     ('name', operator, name),
                     ('code', operator, name),
                     ('category', operator, name),
                     ('description', operator, name)]
            domain += args
            records = self.search(domain, limit=limit)
            return records.name_get()

        return super().name_search(name=name, args=args, operator=operator, limit=limit)

    # Utility methods for different test categories
    @api.model
    def get_hematology_tests(self):
        return self.search([('category', '=', 'hematology')])

    @api.model
    def get_diabetes_tests(self):
        return self.search([('category', '=', 'diabetes')])

    @api.model
    def get_liver_function_tests(self):
        return self.search([('category', '=', 'liver')])

    @api.model
    def get_kidney_function_tests(self):
        return self.search([('category', '=', 'kidney')])

    @api.model
    def get_thyroid_tests(self):
        return self.search([('category', '=', 'thyroid')])

    @api.model
    def get_cardiac_tests(self):
        return self.search([('category', '=', 'cardiac')])

    @api.model
    def get_tests_by_price_range(self, min_price, max_price):
        return self.search([('price', '>=', min_price), ('price', '<=', max_price)])

    @api.model
    def get_tests_by_sample_type(self, sample_type):
        return self.search([('sample_type', '=', sample_type)])

    @api.constrains('price')
    def _check_price(self):
        """Validate price"""
        for record in self:
            if record.price < 0:
                raise ValidationError("Price cannot be negative")

    @api.model
    def create(self, vals):
        """Override create to auto-generate test code if not provided"""
        if not vals.get('code'):
            # Generate test code based on category and sequence
            category_code = vals.get('category', 'GEN')[:3].upper()
            sequence = self.env['ir.sequence'].next_by_code('medical.test') or '001'
            vals['code'] = f"{category_code}-{sequence}"

        return super().create(vals)