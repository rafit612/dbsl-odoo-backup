from odoo import models, fields
from odoo import api, SUPERUSER_ID


class HospitalMedicineLine(models.Model):
    _name = 'hospital.medicine.line'
    _description = 'Medicine Prescription Line'

    history_id = fields.Many2one('hospital.medical.history', string="Medical Prescription")
    
    # Medicine source selection - needed for commission products
    medicine_source = fields.Selection([
        ('medicine', 'Medicine'),
        ('product', 'Product')
    ], string="Medicine Source", default='medicine', required=True)
    
    # Simple medicine names - Many2many field
    medicine_name_simple = fields.Many2many(
        'hospital.medicine.master.simple',
        string="Medicines", 
        help="Select multiple medicines - can type new medicine names"
    )
    
    # Commission product field - needed for business
    medicine_product_id = fields.Many2one(
        'product.product', 
        string="Commission Product",
        domain="[('is_product_commission', '=', True)]",
        help="Select from commission products in inventory"
    )
    
    # Computed field for display
    display_medicine_name = fields.Char(
        string="Medicine", 
        compute='_compute_display_medicine_name', 
        store=True,
        help="Display name of selected medicine"
    )

    dosage = fields.Char(string="Dosage")

    # Time-based medication schedule with custom dosage amounts
    morning_before = fields.Boolean(string="Morning Before")
    morning_before_dose = fields.Float(string="Morning Before Dose", default=1.0, digits=(3,1), help="Amount (e.g., 0.5, 1, 1.5)")
    
    morning_after = fields.Boolean(string="Morning After")
    morning_after_dose = fields.Float(string="Morning After Dose", default=1.0, digits=(3,1), help="Amount (e.g., 0.5, 1, 1.5)")
    
    afternoon_before = fields.Boolean(string="Afternoon Before")
    afternoon_before_dose = fields.Float(string="Afternoon Before Dose", default=1.0, digits=(3,1), help="Amount (e.g., 0.5, 1, 1.5)")
    
    afternoon_after = fields.Boolean(string="Afternoon After")
    afternoon_after_dose = fields.Float(string="Afternoon After Dose", default=1.0, digits=(3,1), help="Amount (e.g., 0.5, 1, 1.5)")
    
    night_before = fields.Boolean(string="Night Before")
    night_before_dose = fields.Float(string="Night Before Dose", default=1.0, digits=(3,1), help="Amount (e.g., 0.5, 1, 1.5)")
    
    night_after = fields.Boolean(string="Night After")
    night_after_dose = fields.Float(string="Night After Dose", default=1.0, digits=(3,1), help="Amount (e.g., 0.5, 1, 1.5)")

    # NEW: Notes field for each medicine line
    notes = fields.Text(string="Doctor's Notes", help="Special instructions or notes for this medicine")

    # NEW: Duration field
    duration = fields.Char(string="Duration", help="How long to take this medicine (e.g., '7 days', '2 weeks')")

    # NEW: Priority field
    priority = fields.Selection([
        ('low', 'Low'),
        ('normal', 'Normal'),
        ('high', 'High'),
        ('urgent', 'Urgent')
    ], string="Priority", default='normal')

    # NEW: Medicine status
    status = fields.Selection([
        ('active', 'Active'),
        ('completed', 'Completed'),
        ('discontinued', 'Discontinued')
    ], string="Status", default='active')

    # Computed field for dosage schedule pattern
    dosage_schedule = fields.Char(
        string="Schedule Pattern", 
        compute="_compute_dosage_schedule", 
        help="Combined dosage schedule (e.g., 1B+1A+0)"
    )

    @api.depends('morning_before', 'morning_after', 'afternoon_before', 
                 'afternoon_after', 'night_before', 'night_after',
                 'morning_before_dose', 'morning_after_dose', 'afternoon_before_dose',
                 'afternoon_after_dose', 'night_before_dose', 'night_after_dose')
    def _compute_dosage_schedule(self):
        """Generate dosage schedule pattern with custom amounts like 0.5B+1A+0"""
        for record in self:
            def format_dose(amount):
                """Format dose amount - remove .0 for whole numbers"""
                if amount == int(amount):
                    return str(int(amount))
                return str(amount)
            
            # Morning schedule
            morning_parts = []
            if record.morning_before:
                dose = format_dose(record.morning_before_dose)
                morning_parts.append(f"{dose}B")
            if record.morning_after:
                dose = format_dose(record.morning_after_dose)
                morning_parts.append(f"{dose}A")
            
            morning = "+".join(morning_parts) if morning_parts else "0"
            
            # Afternoon schedule  
            afternoon_parts = []
            if record.afternoon_before:
                dose = format_dose(record.afternoon_before_dose)
                afternoon_parts.append(f"{dose}B")
            if record.afternoon_after:
                dose = format_dose(record.afternoon_after_dose)
                afternoon_parts.append(f"{dose}A")
                
            afternoon = "+".join(afternoon_parts) if afternoon_parts else "0"
            
            # Night schedule
            night_parts = []
            if record.night_before:
                dose = format_dose(record.night_before_dose)
                night_parts.append(f"{dose}B")
            if record.night_after:
                dose = format_dose(record.night_after_dose)
                night_parts.append(f"{dose}A")
                
            night = "+".join(night_parts) if night_parts else "0"
            
            # Combine the pattern
            record.dosage_schedule = f"{morning} | {afternoon} | {night}"
    
    @api.depends('medicine_source', 'medicine_name_simple', 'medicine_product_id')
    def _compute_display_medicine_name(self):
        """Compute display name based on selected medicine source"""
        for record in self:
            if record.medicine_source == 'medicine' and record.medicine_name_simple:
                # Join multiple medicine names
                medicine_names = [med.name for med in record.medicine_name_simple]
                record.display_medicine_name = ', '.join(medicine_names)
            elif record.medicine_source == 'product' and record.medicine_product_id:
                record.display_medicine_name = record.medicine_product_id.name
            else:
                record.display_medicine_name = ""
    
    
    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        """Enhanced search for medicine names to provide auto-suggestions"""
        if args is None:
            args = []
        
        if name and self.env.context.get('medicine_name_search'):
            # Get medicine suggestions
            suggestions = self.get_medicine_suggestions(name)
            return [(suggestion, suggestion) for suggestion in suggestions[:limit]]
        
        return super().name_search(name=name, args=args, operator=operator, limit=limit)
    
    @api.model
    def _migrate_existing_data(self):
        """Migrate existing medicine_name (Many2one) data to medicine_name_simple (Char)"""
        records = self.search([
            ('medicine_name', '!=', False),
            ('medicine_name_simple', '=', False)
        ])
        
        for record in records:
            if record.medicine_name and record.medicine_name.name:
                record.medicine_name_simple = record.medicine_name.name
                
        return True