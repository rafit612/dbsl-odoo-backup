# models/discount_system.py - Discount Codes & Referral System
from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError
from datetime import datetime, timedelta
import random
import string


class DiscountCode(models.Model):
    _name = 'hospital.discount.code'
    _description = 'Discount Codes Management'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'

    # Basic Information
    name = fields.Char(string="Discount Code", required=True, help="Unique discount code", tracking=True)
    description = fields.Text(string="Description", help="Description of the discount offer", tracking=True)
    discount_name = fields.Char(string="Discount Name", help="Human-readable name for the discount (e.g., Summer2018, Women Day)", tracking=True)
    
    # Discount Type
    discount_type = fields.Selection([
        ('percentage', 'Percentage'),
        ('fixed', 'Fixed Amount')
    ], string="Discount Type", required=True, default='percentage', tracking=True)
    
    # Discount Value
    discount_value = fields.Float(string="Discount Value", required=True, help="Percentage (0-100) or Fixed Amount", tracking=True)
    max_discount_amount = fields.Float(string="Maximum Discount Amount", help="Maximum discount amount for percentage discounts")
    
    # Validity
    valid_from = fields.Datetime(string="Valid From", default=fields.Datetime.now)
    valid_until = fields.Datetime(string="Valid Until", required=True)
    is_active = fields.Boolean(string="Active", default=True)
    
    # Usage Limits
    usage_limit = fields.Integer(string="Usage Limit", help="Maximum number of times this code can be used (0 = unlimited)")
    usage_count = fields.Integer(string="Times Used", default=0, readonly=True)
    usage_remaining = fields.Integer(string="Remaining Uses", compute='_compute_usage_remaining', store=True)
    
    # Customer Usage Restrictions
    allow_multiple_use_per_customer = fields.Boolean(string="Allow Multiple Use Per Customer", default=True, 
                                                   help="If unchecked, each customer can only use this code once")
    customer_usage_limit = fields.Integer(string="Usage Limit Per Customer", default=1, 
                                        help="Maximum times each customer can use this code (0 = unlimited per customer)")
    
    # Customer Usage History
    customer_usage_ids = fields.One2many('hospital.discount.customer.usage', 'discount_code_id', string="Customer Usage History")
    unique_customers_count = fields.Integer(string="Unique Customers", compute='_compute_customer_stats', store=True)
    
    # Purchase Conditions
    min_purchase_amount = fields.Float(string="Minimum Purchase Amount", help="Minimum order value to apply discount")
    max_purchase_amount = fields.Float(string="Maximum Purchase Amount", help="Maximum order value to apply discount (0 = no limit)")
    
    # Service Restrictions
    applicable_to = fields.Selection([
        ('all', 'All Services'),
        ('specific', 'Specific Services'),
        ('category', 'Service Categories')
    ], string="Applicable To", default='all')
    
    service_ids = fields.Many2many('product.template', 'discount_product_rel', 
                                  string="Specific Services", 
                                  domain="[('is_hospital_service', '=', True)]",
                                  help="Services this discount applies to")
    product_category_ids = fields.Many2many('product.category', 'discount_product_category_rel',
                                   string="Product Categories",
                                   help="Product categories this discount applies to")
    
    # Statistics
    total_discount_given = fields.Float(string="Total Discount Given", readonly=True)
    booking_ids = fields.One2many('hospital.service.booking', 'discount_code_id', string="Bookings Used")
    
    # Status
    status = fields.Selection([
        ('active', 'Active'),
        ('expired', 'Expired'),
        ('exhausted', 'Usage Exhausted'),
        ('inactive', 'Inactive')
    ], string="Status", compute='_compute_status', store=True)
    
    # Constraints
    _sql_constraints = [
        ('unique_discount_code', 'unique(name)', 'Discount code must be unique!')
    ]
    
    @api.depends('usage_limit', 'usage_count')
    def _compute_usage_remaining(self):
        for record in self:
            if record.usage_limit > 0:
                record.usage_remaining = record.usage_limit - record.usage_count
            else:
                record.usage_remaining = -1  # Unlimited
    
    @api.depends('customer_usage_ids.customer_id')
    def _compute_customer_stats(self):
        for record in self:
            unique_customers = record.customer_usage_ids.mapped('customer_id')
            record.unique_customers_count = len(unique_customers)
    
    @api.depends('is_active', 'valid_until', 'usage_limit', 'usage_count')
    def _compute_status(self):
        now = fields.Datetime.now()
        for record in self:
            if not record.is_active:
                record.status = 'inactive'
            elif record.valid_until and record.valid_until < now:
                record.status = 'expired'
            elif record.usage_limit > 0 and record.usage_count >= record.usage_limit:
                record.status = 'exhausted'
            else:
                record.status = 'active'
    
    def validate_discount(self, booking_amount, service_package=None, customer=None):
        """Validate if discount can be applied to a booking"""
        now = fields.Datetime.now()
        
        # Check if code is active
        if not self.is_active:
            raise ValidationError("Discount code is inactive.")
        
        # Check validity dates
        if now < self.valid_from:
            raise ValidationError("Discount code is not yet valid.")
        if now > self.valid_until:
            raise ValidationError("Discount code has expired.")
        
        # Check usage limits
        if self.usage_limit > 0 and self.usage_count >= self.usage_limit:
            raise ValidationError("Discount code usage limit exceeded.")
        
        # Check purchase amount conditions
        if self.min_purchase_amount > 0 and booking_amount < self.min_purchase_amount:
            raise ValidationError(f"Minimum purchase amount is ৳{self.min_purchase_amount:.2f}")
        
        if self.max_purchase_amount > 0 and booking_amount > self.max_purchase_amount:
            raise ValidationError(f"Maximum purchase amount is ৳{self.max_purchase_amount:.2f}")
        
        # Check service restrictions
        if self.applicable_to == 'specific' and service_package:
            if service_package not in self.service_ids:
                raise ValidationError("This discount is not applicable to the selected service.")
        
        elif self.applicable_to == 'category' and service_package:
            # Check if product category matches
            if service_package.categ_id not in self.product_category_ids:
                raise ValidationError("This discount is not applicable to this service category.")
        
        # Check customer usage restrictions
        if customer and not self.allow_multiple_use_per_customer:
            existing_usage = self.customer_usage_ids.filtered(lambda u: u.customer_id == customer)
            if existing_usage:
                raise ValidationError(f"This discount code can only be used once per customer. You have already used this code.")
        
        elif customer and self.customer_usage_limit > 0:
            customer_usage_count = len(self.customer_usage_ids.filtered(lambda u: u.customer_id == customer))
            if customer_usage_count >= self.customer_usage_limit:
                raise ValidationError(f"You have reached the maximum usage limit ({self.customer_usage_limit}) for this discount code.")
        
        return True
    
    def calculate_discount(self, booking_amount):
        """Calculate discount amount for a booking"""
        if self.discount_type == 'percentage':
            discount_amount = (booking_amount * self.discount_value) / 100
            if self.max_discount_amount > 0:
                discount_amount = min(discount_amount, self.max_discount_amount)
        else:  # fixed
            discount_amount = self.discount_value
        
        # Don't exceed booking amount
        discount_amount = min(discount_amount, booking_amount)
        return discount_amount
    
    def apply_discount(self, booking):
        """Apply discount to a booking - only tracks usage, statistics updated on payment"""
        discount_amount = self.calculate_discount(booking.final_price)
        
        # Don't update usage statistics here - wait for payment like referral codes
        # self.usage_count += 1
        # self.total_discount_given += discount_amount
        
        return discount_amount
    
    def process_discount_payment(self, booking, payment_type='full_package'):
        """Process discount usage when customer makes payment"""
        discount_amount = booking.discount_amount
        
        # Update usage statistics
        self.usage_count += 1
        self.total_discount_given += discount_amount
        
        # Create customer usage record
        self.env['hospital.discount.customer.usage'].create({
            'discount_code_id': self.id,
            'customer_id': booking.patient_id.id,
            'booking_id': booking.id,
            'discount_amount': discount_amount,
            'original_amount': booking.original_price or booking.total_package_price,
            'final_amount': booking.final_price,
            'payment_type': payment_type,
            'usage_date': fields.Datetime.now()
        })
        
        # Create usage history record
        self.env['hospital.discount.usage.history'].create({
            'code_id': self.id,
            'booking_id': booking.id,
            'original_amount': booking.original_price or booking.total_package_price,
            'discount_amount': discount_amount,
            'final_amount': booking.final_price
        })
        
        return True
    
    @api.model
    def generate_code_from_name(self, name):
        """Generate unique discount code from name"""
        if not name:
            return self.generate_random_code()
        
        # Clean the name - remove special characters and spaces
        clean_name = ''.join(c for c in name.upper() if c.isalnum() or c.isspace())
        words = clean_name.split()
        
        if not words:
            return self.generate_random_code()
        
        # Extract year from name if present
        year = None
        name_parts = []
        
        for word in words:
            # Check if word contains a year (4 digits)
            year_match = [char for char in word if char.isdigit()]
            if len(year_match) == 4 or (len(year_match) >= 2 and len(word) >= 4):
                # Extract year (last 4 digits or last 2 digits)
                year_digits = ''.join(year_match)
                if len(year_digits) >= 4:
                    year = year_digits[-4:]  # Last 4 digits
                elif len(year_digits) >= 2:
                    year = year_digits[-2:]  # Last 2 digits
                    if int(year) > 50:  # Assume 51-99 means 1951-1999
                        year = '19' + year
                    else:  # 00-50 means 2000-2050
                        year = '20' + year
                
                # Remove year from word for abbreviation
                word_clean = ''.join(c for c in word if not c.isdigit())
                if word_clean:
                    name_parts.append(word_clean)
            else:
                name_parts.append(word)
        
        # Generate abbreviation from name parts
        if len(name_parts) == 1:
            # Single word - take first 3 characters
            abbrev = name_parts[0][:3]
        elif len(name_parts) == 2:
            # Two words - take first 2 chars from first word, 1 from second
            abbrev = name_parts[0][:2] + name_parts[1][:1]
        else:
            # Multiple words - take first char from each word, up to 3 chars
            abbrev = ''.join(word[0] for word in name_parts[:3])
        
        # Add year if found, otherwise add current year
        if not year:
            year = str(datetime.now().year)
        
        base_code = abbrev.upper() + year
        
        # Ensure uniqueness
        code = base_code
        counter = 1
        while self.search([('name', '=', code)], limit=1):
            code = f"{base_code}_{counter}"
            counter += 1
        
        return code
    
    @api.model
    def generate_random_code(self, prefix='AVNDISC', length=6):
        """Generate a random discount code"""
        suffix = ''.join(random.choices(string.ascii_uppercase + string.digits, k=length))
        base_code = f"{prefix}{suffix}"
        
        # Ensure uniqueness
        code = base_code
        counter = 1
        while self.search([('name', '=', code)], limit=1):
            code = f"{base_code}_{counter}"
            counter += 1
        
        return code
    
    @api.onchange('discount_name')
    def _onchange_discount_name(self):
        """Auto-generate discount code from discount name"""
        if self.discount_name and not self.name:
            # Only auto-generate if name field is empty (not manually set)
            generated_code = self.generate_code_from_name(self.discount_name)
            self.name = generated_code
    
    def action_generate_code(self):
        """Manually trigger code generation"""
        if self.discount_name:
            generated_code = self.generate_code_from_name(self.discount_name)
            self.name = generated_code
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '✅ Code Generated!',
                    'message': f'Discount code "{generated_code}" has been generated from "{self.discount_name}"',
                    'type': 'success'
                }
            }
        else:
            # Generate random code
            generated_code = self.generate_random_code()
            self.name = generated_code
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '✅ Random Code Generated!',
                    'message': f'Random discount code "{generated_code}" has been generated',
                    'type': 'success'
                }
            }
    
    def action_view_usage_history(self):
        """View usage history for this discount code"""
        return {
            'type': 'ir.actions.act_window',
            'name': f'Usage History - {self.name}',
            'res_model': 'hospital.discount.usage.history',
            'view_mode': 'list',
            'domain': [('code_id', '=', self.id)],
            'context': {'default_code_id': self.id}
        }
    
    def action_view_bookings(self):
        """View bookings that used this discount code"""
        return {
            'type': 'ir.actions.act_window',
            'name': f'Bookings - {self.name}',
            'res_model': 'hospital.service.booking',
            'view_mode': 'list,form',
            'domain': [('discount_code_id', '=', self.id)],
            'context': {'default_discount_code_id': self.id}
        }
    
    def action_view_customers(self):
        """View customers who used this discount code"""
        return {
            'type': 'ir.actions.act_window',
            'name': f'Customers - {self.name}',
            'res_model': 'hospital.discount.customer.usage',
            'view_mode': 'list,form',
            'domain': [('discount_code_id', '=', self.id)],
            'context': {'default_discount_code_id': self.id}
        }


class ReferralCode(models.Model):
    _name = 'hospital.referral.code'
    _description = 'Referral System Management'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'

    # Basic Information
    name = fields.Char(string="Referral Name", required=True, tracking=True)
    referral_code = fields.Char(string="Referral Code", required=True, help="Mobile number or unique code", tracking=True)
    referral_type = fields.Selection([
        ('mobile', 'Mobile Number'),
        ('unique', 'Unique Code')
    ], string="Code Type", default='mobile', tracking=True)
    
    # Referrer Information (Mandatory)
    referrer_name = fields.Char(string="Referrer Name", required=True, tracking=True)
    referrer_mobile = fields.Char(string="Referrer Mobile", required=True, tracking=True)
    referrer_email = fields.Char(string="Referrer Email")
    referrer_address = fields.Text(string="Referrer Address")
    
    # Referrer Type (Mandatory)
    referrer_type = fields.Selection([
        ('doctor', 'Doctor'),
        ('nurse', 'Nurse'),
        ('mr', 'Medical Representative (MR)'),
        ('patient', 'Patient'),
        ('businessman', 'Businessman'),
        ('employee', 'Employee'),
        ('student', 'Student'),
        ('homemaker', 'Homemaker'),
        ('freelancer', 'Freelancer'),
        ('retired', 'Retired'),
        ('other', 'Other')
    ], string="Referrer Type", required=True, tracking=True)
    
    # Location Information (Mandatory)
    division_id = fields.Many2one('bangladesh.division', string="Division", required=True, tracking=True)
    district_id = fields.Many2one('bangladesh.district', string="District", required=True, tracking=True)
    thana_id = fields.Many2one('bangladesh.thana', string="Thana/Upazila", required=True, tracking=True)
    
    # Conditional Fields Based on Referrer Type
    
    # For Doctor/Nurse
    medical_designation = fields.Char(string="Designation", help="e.g., Cardiologist, Senior Nurse, etc.")
    hospital_name = fields.Char(string="Hospital/Clinic Name")
    medical_license_no = fields.Char(string="Medical License Number")
    specialization = fields.Char(string="Specialization", help="Area of medical expertise")
    
    # For Medical Representative (MR)
    pharma_company = fields.Char(string="Pharmaceutical Company")
    mr_territory = fields.Char(string="Territory/Area")
    mr_employee_id = fields.Char(string="MR Employee ID")
    
    # For Businessman
    company_name = fields.Char(string="Company Name")
    business_designation = fields.Char(string="Designation/Position")
    business_type = fields.Selection([
        ('manufacturing', 'Manufacturing'),
        ('trading', 'Trading'),
        ('service', 'Service'),
        ('retail', 'Retail'),
        ('wholesale', 'Wholesale'),
        ('import_export', 'Import/Export'),
        ('other', 'Other')
    ], string="Business Type")
    
    # For Employee
    employer_name = fields.Char(string="Employer/Organization")
    employee_designation = fields.Char(string="Job Title/Designation")
    employee_id = fields.Char(string="Employee ID")
    
    # For Student
    educational_institution = fields.Char(string="Educational Institution")
    course_study = fields.Char(string="Course of Study")
    academic_year = fields.Char(string="Academic Year/Level")
    
    # For Other/General
    other_profession = fields.Char(string="Profession Details")
    other_organization = fields.Char(string="Organization/Workplace")
    
    # Discount Configuration
    discount_type = fields.Selection([
        ('percentage', 'Percentage'),
        ('fixed', 'Fixed Amount')
    ], string="Discount Type", required=True, default='fixed')
    discount_value = fields.Float(string="Discount Value", required=True)
    
    # Service Restrictions
    applicable_to = fields.Selection([
        ('all', 'All Services'),
        ('specific', 'Specific Services')
    ], string="Applicable To", default='all')
    service_ids = fields.Many2many('product.template', 'referral_product_rel', 
                                  string="Specific Services",
                                  domain="[('is_hospital_service', '=', True)]")
    
    # Referrer Rewards
    referrer_reward_type = fields.Selection([
        ('percentage', 'Percentage of Sale'),
        ('fixed', 'Fixed Amount'),
        ('credit', 'Store Credit')
    ], string="Referrer Reward Type", default='fixed')
    referrer_reward_value = fields.Float(string="Referrer Reward Value", required=True)
    
    # Referrer Account Balance
    total_earned = fields.Float(string="Total Earned", readonly=True, help="Total amount earned by referrer")
    available_balance = fields.Float(string="Available Balance", readonly=True, help="Available balance for referrer")
    withdrawn_amount = fields.Float(string="Withdrawn Amount", readonly=True, help="Amount already withdrawn")
    
    # Preferred withdrawal method
    preferred_withdrawal_method = fields.Selection([
        ('cash', 'Cash'),
        ('bank_transfer', 'Bank Transfer'),
        ('mobile_banking', 'Mobile Banking'),
        ('check', 'Check')
    ], string="Preferred Withdrawal Method", default='cash')
    
    # Status and Validity
    is_active = fields.Boolean(string="Active", default=True)
    valid_from = fields.Datetime(string="Valid From", default=fields.Datetime.now)
    valid_until = fields.Datetime(string="Valid Until")
    
    # Usage Statistics
    usage_count = fields.Integer(string="Times Used", readonly=True)
    total_discount_given = fields.Float(string="Total Discount Given", readonly=True)
    booking_ids = fields.One2many('hospital.service.booking', 'referral_code_id', string="Bookings")
    reward_history_ids = fields.One2many('hospital.referral.reward.history', 'referral_id', string="Reward History")
    withdrawal_history_ids = fields.One2many('hospital.referral.withdrawal.history', 'referral_id', string="Withdrawal History")
    
    # Smart button counts
    booking_count = fields.Integer(string="Booking Count", compute='_compute_booking_count', store=False)
    reward_history_count = fields.Integer(string="Reward History Count", compute='_compute_reward_history_count', store=False)
    withdrawal_count = fields.Integer(string="Withdrawal Count", compute='_compute_withdrawal_count', store=False)
    invoice_count = fields.Integer(string="Invoice Count", compute='_compute_invoice_count', store=False)
    
    # Service-Specific Rates
    service_rate_ids = fields.One2many('hospital.referral.service.rate', 'referral_id', string="Service-Specific Rates")
    
    # Computed Status
    status = fields.Selection([
        ('active', 'Active'),
        ('expired', 'Expired'),
        ('inactive', 'Inactive')
    ], string="Status", compute='_compute_status', store=True)
    
    @api.depends('is_active', 'valid_until')
    def _compute_status(self):
        now = fields.Datetime.now()
        for record in self:
            if not record.is_active:
                record.status = 'inactive'
            elif record.valid_until and record.valid_until < now:
                record.status = 'expired'
            else:
                record.status = 'active'
    
    def _compute_booking_count(self):
        """Count referral bookings"""
        for record in self:
            record.booking_count = len(record.booking_ids)
    
    def _compute_reward_history_count(self):
        """Count reward history records"""
        for record in self:
            record.reward_history_count = len(record.reward_history_ids)
    
    def _compute_withdrawal_count(self):
        """Count withdrawal history records"""
        for record in self:
            withdrawal_history = self.env['hospital.referral.withdrawal.history'].search_count([
                ('referral_id', '=', record.id)
            ])
            record.withdrawal_count = withdrawal_history
            
    def _compute_invoice_count(self):
        """Count linked vendor bills"""
        for record in self:
            count = self.env['account.move'].search_count([
                ('referral_withdrawal_id.referral_id', '=', record.id),
                ('move_type', '=', 'in_invoice')
            ])
            record.invoice_count = count
    
    def validate_referral(self, service_package=None):
        """Validate if referral code can be applied"""
        now = fields.Datetime.now()
        
        if not self.is_active:
            raise ValidationError("Referral code is inactive.")
        
        if self.valid_until and now > self.valid_until:
            raise ValidationError("Referral code has expired.")
        
        if now < self.valid_from:
            raise ValidationError("Referral code is not yet valid.")
        
        # Check service restrictions
        if self.applicable_to == 'specific' and service_package:
            if service_package not in self.service_ids:
                raise ValidationError("This referral code is not applicable to the selected service.")
        
        return True
    
    def calculate_discount(self, booking_amount, service_package=None):
        """Calculate discount amount for customer - supports service-specific rates"""
        # Check if there's a service-specific rate
        if service_package and self.service_rate_ids:
            service_rate = self.service_rate_ids.filtered(lambda r: r.service_id == service_package)
            if service_rate:
                # Use service-specific discount rate
                if service_rate.customer_discount_type == 'percentage':
                    discount_amount = (booking_amount * service_rate.customer_discount_value) / 100
                else:  # fixed
                    discount_amount = service_rate.customer_discount_value
                
                # Don't exceed booking amount
                discount_amount = min(discount_amount, booking_amount)
                return discount_amount
        
        # Fall back to default rates
        if self.discount_type == 'percentage':
            discount_amount = (booking_amount * self.discount_value) / 100
        else:  # fixed
            discount_amount = self.discount_value
        
        # Don't exceed booking amount
        discount_amount = min(discount_amount, booking_amount)
        return discount_amount
    
    def calculate_referrer_reward(self, booking_amount, discount_amount, service_package=None):
        """Calculate reward amount for referrer - supports service-specific rates"""
        # Check if there's a service-specific rate
        if service_package and self.service_rate_ids:
            service_rate = self.service_rate_ids.filtered(lambda r: r.service_id == service_package)
            if service_rate:
                # Use service-specific reward rate
                if service_rate.referrer_reward_type == 'percentage':
                    reward_amount = (booking_amount * service_rate.referrer_reward_value) / 100
                elif service_rate.referrer_reward_type == 'fixed':
                    reward_amount = service_rate.referrer_reward_value
                else:  # discount_percentage - percentage of the discount amount
                    reward_amount = (discount_amount * service_rate.referrer_reward_value) / 100
                
                return reward_amount
        
        # Fall back to default rates  
        if self.referrer_reward_type == 'percentage':
            reward_amount = (booking_amount * self.referrer_reward_value) / 100
        elif self.referrer_reward_type == 'fixed':
            reward_amount = self.referrer_reward_value
        else:  # credit - same as fixed but goes to balance
            reward_amount = self.referrer_reward_value
        
        return reward_amount
    
    def apply_referral(self, booking):
        """Apply referral discount and calculate referrer reward - only tracks usage, reward distributed on payment"""
        discount_amount = self.calculate_discount(booking.final_price, booking.service_package_id)
        reward_amount = self.calculate_referrer_reward(booking.final_price, discount_amount, booking.service_package_id)
        
        # Update usage statistics only (don't add reward to balance yet - wait for payment)
        self.usage_count += 1
        self.total_discount_given += discount_amount
        
        return discount_amount, reward_amount

    def process_referral_reward(self, booking, payment_type='full_package', reward_amount=None):
        """Process reward for referrer when customer makes payment"""
        # Retrieve or calculate reward amount
        if reward_amount is None:
             # We need to recalculate because it might depend on the final paid amount
             discount_amount = self.calculate_discount(booking.final_price, booking.service_package_id)
             reward_amount = self.calculate_referrer_reward(booking.final_price, discount_amount, booking.service_package_id)
        else:
             # Use provided amount (e.g. for session-wise rewards)
             # Discount amount might zero or irrelevant for partial reward history
             discount_amount = 0.0
        
        # Update referrer balance
        self.total_earned += reward_amount
        self.available_balance += reward_amount
        
        # Create reward history record
        self.env['hospital.referral.reward.history'].create({
            'referral_id': self.id,
            'booking_id': booking.id,
            'booking_amount': booking.final_price,
            'customer_discount': discount_amount,
            'referrer_reward': reward_amount,
            'payment_type': payment_type,
            'status': 'processed',
            'date_created': fields.Datetime.now()
        })
        
        return True
    
    @api.onchange('division_id')
    def _onchange_division_id(self):
        """Filter districts based on selected division"""
        if self.division_id:
            self.district_id = False
            self.thana_id = False
            return {'domain': {'district_id': [('division_id', '=', self.division_id.id)]}}
        else:
            return {'domain': {'district_id': []}}
    
    @api.onchange('district_id')
    def _onchange_district_id(self):
        """Filter thanas based on selected district"""
        if self.district_id:
            self.thana_id = False
            return {'domain': {'thana_id': [('district_id', '=', self.district_id.id)]}}
        else:
            return {'domain': {'thana_id': []}}
    
    @api.model
    def find_by_code(self, code):
        """Find referral by code (mobile number or unique code)"""
        return self.search([('referral_code', '=', code), ('is_active', '=', True)], limit=1)
    
    def action_view_bookings(self):
        """View bookings that used this referral code"""
        return {
            'type': 'ir.actions.act_window',
            'name': f'Referral Bookings - {self.name}',
            'res_model': 'hospital.service.booking',
            'view_mode': 'list,form',
            'domain': [('referral_code_id', '=', self.id)],
            'context': {'default_referral_code_id': self.id}
        }
        
    def action_view_invoices(self):
        """View linked vendor bills"""
        self.ensure_one()
        return {
            'name': 'Referral Invoices',
            'view_mode': 'list,form',
            'res_model': 'account.move',
            'type': 'ir.actions.act_window',
            'domain': [('referral_withdrawal_id.referral_id', '=', self.id), ('move_type', '=', 'in_invoice')],
            'context': {'default_move_type': 'in_invoice', 'create': False}
        }
    
    def action_view_reward_history(self):
        """View reward history for this referral code"""
        return {
            'type': 'ir.actions.act_window',
            'name': f'Reward History - {self.name}',
            'res_model': 'hospital.referral.reward.history',
            'view_mode': 'list',
            'domain': [('referral_id', '=', self.id)],
            'context': {'default_referral_id': self.id}
        }
    
    def action_view_withdrawal_history(self):
        """View withdrawal history for this referral code"""
        return {
            'type': 'ir.actions.act_window',
            'name': f'Withdrawal History - {self.name}',
            'res_model': 'hospital.referral.withdrawal.history',
            'view_mode': 'list',
            'domain': [('referral_id', '=', self.id)],
            'context': {'default_referral_id': self.id}
        }
    
    def action_download_reward_pdf(self):
        """Simple action - just show a message for now"""
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': '📄 PDF Report',
                'message': f'Reward summary for {self.referrer_name}: Total Earned ৳{self.total_earned:.2f}, Available ৳{self.available_balance:.2f}',
                'type': 'success'
            }
        }
    
    def action_withdraw_balance(self):
        """One-click withdrawal - withdraw full available balance"""
        if self.available_balance <= 0:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '❌ No Balance',
                    'message': 'No balance available for withdrawal.',
                    'type': 'warning'
                }
            }
        
        # Store withdrawal amount before updating balance
        withdrawal_amount = self.available_balance
        
        # Create withdrawal history record
        withdrawal_record = self.env['hospital.referral.withdrawal.history'].create({
            'referral_id': self.id,
            'withdrawal_amount': withdrawal_amount,
            'withdrawal_method': self.preferred_withdrawal_method or 'cash',
            'status': 'processed',
            'processed_date': fields.Datetime.now(),
            'notes': f'One-click withdrawal of full available balance via {dict(self._fields["preferred_withdrawal_method"].selection)[self.preferred_withdrawal_method or "cash"]}',
            'processed_by': self.env.user.id
        })
        
        # Update referrer balance
        self.write({
            'available_balance': 0.0,
            'withdrawn_amount': self.withdrawn_amount + withdrawal_amount
        })
        
        # Create and Post Vendor Bill
        partner = self.env['res.partner'].search([('name', '=', self.referrer_name), ('mobile', '=', self.referrer_mobile)], limit=1)
        if not partner:
            # Create partner if not exists (minimal)
            partner = self.env['res.partner'].create({
                'name': self.referrer_name,
                'mobile': self.referrer_mobile,
                'supplier_rank': 1, # Vendor
            })

        # Create Bill
        journal = self.env['account.journal'].search([('type', '=', 'purchase')], limit=1)
        if journal:
            move = self.env['account.move'].create({
                'move_type': 'in_invoice', # Vendor Bill
                'partner_id': partner.id,
                'invoice_date': fields.Date.today(),
                'journal_id': journal.id,
                'referral_withdrawal_id': withdrawal_record.id, # Link for SMS trigger on payment
                'invoice_line_ids': [(0, 0, {
                    'name': f'Referral Withdrawal: {self.name}',
                    'quantity': 1,
                    'price_unit': withdrawal_amount,
                })],
            })

            # Leave as draft for manual confirmation
            # move.action_post() 
            
            return {
                'name': 'Referral Bill',
                'type': 'ir.actions.act_window',
                'res_model': 'account.move',
                'res_id': move.id,
                'view_mode': 'form',
                'target': 'current',
            }
        
        # Fallback if no journal found (should not happen in prod)
        return {
             'type': 'ir.actions.client',
             'tag': 'display_notification',
             'params': {
                 'title': '⚠️ Configuration Error',
                 'message': 'Purchase Journal not found. Please configure accounting.',
                 'type': 'warning'
             }
         }

    
    def process_withdrawal(self, withdrawal_amount, withdrawal_method='cash', notes=''):
        """Process withdrawal request"""
        if withdrawal_amount > self.available_balance:
            raise UserError(f"Insufficient balance. Available: ৳{self.available_balance:.2f}")
        
        # Deduct from available balance
        self.available_balance -= withdrawal_amount
        self.withdrawn_amount += withdrawal_amount
        
        # Create withdrawal history record
        record = self.env['hospital.referral.withdrawal.history'].create({
            'referral_id': self.id,
            'withdrawal_amount': withdrawal_amount,
            'withdrawal_method': withdrawal_method,
            'notes': notes,
            'status': 'processed',
            'processed_date': fields.Datetime.now()
        })
        
        return record
    
    def action_partial_withdraw(self):
        """Open wizard for partial withdrawal with custom amount"""
        if self.available_balance <= 0:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '❌ No Balance',
                    'message': 'No balance available for withdrawal.',
                    'type': 'warning'
                }
            }
        
        return {
            'type': 'ir.actions.act_window',
            'name': 'Partial Withdrawal',
            'res_model': 'hospital.referral.withdrawal',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_referral_id': self.id,
                'default_referrer_name': self.referrer_name,
                'default_referrer_mobile': self.referrer_mobile,
                'default_withdrawal_method': self.preferred_withdrawal_method,
            }
        }
    
    def _send_withdrawal_sms(self, withdrawn_amount, remaining_balance, withdrawal_method):
        """Send SMS notification after withdrawal"""
        if not self.referrer_mobile:
            return False
        
        try:
            # Get SMS service
            sms_service = self.env['hospital.mutho.sms'].search([('is_active', '=', True)], limit=1)
            if not sms_service:
                return False
            
            # Get SMS template
            template = self.env['hospital.sms.template'].search([('name', '=', 'Referral Withdrawal Notification')], limit=1)
            if not template:
                return False
            
            # Format message with variables
            message = template.message_template.format(
                withdrawn_amount=f"{withdrawn_amount:,.2f}",
                remaining_balance=f"{remaining_balance:,.2f}",
                withdrawal_method=dict(self._fields['preferred_withdrawal_method'].selection).get(withdrawal_method, withdrawal_method),
                hospital_name=sms_service.name or "Hospital"
            )
            
            # Send SMS
            result = sms_service.send_sms(self.referrer_mobile, message)
            
            return result.get('success', False)
            
        except Exception as e:
            # Log error but don't fail withdrawal process
            import logging
            _logger = logging.getLogger(__name__)
            _logger.error(f"Failed to send withdrawal SMS: {str(e)}")
            return False


class ReferralServiceRate(models.Model):
    _name = 'hospital.referral.service.rate'
    _description = 'Service-Specific Referral Rates'
    _rec_name = 'service_id'

    referral_id = fields.Many2one('hospital.referral.code', string="Referral Code", required=True, ondelete='cascade')
    service_id = fields.Many2one('product.template', string="Service/Package", required=True)
    
    # Customer discount for this service
    customer_discount_type = fields.Selection([
        ('percentage', 'Percentage'),
        ('fixed', 'Fixed Amount')
    ], string="Customer Discount Type", required=True, default='fixed')
    customer_discount_value = fields.Float(string="Customer Discount Value", required=True)
    
    # Referrer reward for this service  
    referrer_reward_type = fields.Selection([
        ('percentage', 'Percentage of Sale'),
        ('fixed', 'Fixed Amount'),
        ('discount_percentage', 'Percentage of Customer Discount')
    ], string="Referrer Reward Type", required=True, default='fixed')
    referrer_reward_value = fields.Float(string="Referrer Reward Value", required=True)
    
    # Constraints
    _sql_constraints = [
        ('unique_service_per_referral', 'unique(referral_id, service_id)', 
         'Each service can only have one rate per referral code!')
    ]


class ReferralRewardHistory(models.Model):
    _name = 'hospital.referral.reward.history'
    _description = 'Referral Reward History'
    _order = 'create_date desc'

    referral_id = fields.Many2one('hospital.referral.code', string="Referral Code", required=True)
    booking_id = fields.Many2one('hospital.service.booking', string="Booking", required=True)
    customer_name = fields.Char(related='booking_id.patient_name', string="Customer", readonly=True)
    service_name = fields.Char(related='booking_id.service_name', string="Service", readonly=True)
    
    booking_amount = fields.Float(string="Booking Amount", required=True)
    customer_discount = fields.Float(string="Customer Discount", required=True)
    referrer_reward = fields.Float(string="Referrer Reward", required=True)
    
    date_created = fields.Datetime(string="Date", default=fields.Datetime.now, readonly=True)
    status = fields.Selection([
        ('pending', 'Pending'),
        ('processed', 'Processed'),
        ('paid', 'Paid')
    ], string="Status", default='pending', readonly=True)
    
    # Additional fields for payment tracking
    payment_type = fields.Selection([
        ('session', 'Session Payment'),
        ('full_package', 'Full Package Payment'),
        ('sale_order', 'Sale Order')
    ], string="Payment Type", default='session')
    session_payment_id = fields.Many2one('hospital.service.session.payment', string="Session Payment")
    description = fields.Text(string="Description")


class DiscountCustomerUsage(models.Model):
    _name = 'hospital.discount.customer.usage'
    _description = 'Discount Code Customer Usage Tracking'
    _order = 'usage_date desc'

    discount_code_id = fields.Many2one('hospital.discount.code', string="Discount Code", required=True)
    customer_id = fields.Many2one('hospital.patient', string="Customer", required=True)
    booking_id = fields.Many2one('hospital.service.booking', string="Booking", required=True)
    
    # Usage Details
    usage_date = fields.Datetime(string="Used Date", required=True)
    discount_amount = fields.Float(string="Discount Amount", required=True)
    original_amount = fields.Float(string="Original Amount", required=True)
    final_amount = fields.Float(string="Final Amount", required=True)
    
    # Payment Info
    payment_type = fields.Selection([
        ('session', 'Session Payment'),
        ('full_package', 'Full Package Payment'),
        ('booking_fee', 'Booking Fee Payment'),
        ('sale_order', 'Sale Order Confirmed')
    ], string="Payment Type", default='full_package')
    
    # Related Fields for easy access
    customer_name = fields.Char(related='customer_id.name', string="Customer Name", readonly=True)
    customer_mobile = fields.Char(related='customer_id.contact_number', string="Mobile", readonly=True)
    service_name = fields.Char(related='booking_id.service_name', string="Service", readonly=True)
    
    # Constraints
    _sql_constraints = [
        ('unique_customer_booking_discount', 'unique(discount_code_id, customer_id, booking_id)', 
         'Customer can only use a discount code once per booking!')
    ]


class DiscountUsageHistory(models.Model):
    _name = 'hospital.discount.usage.history'
    _description = 'Discount Usage History'
    _order = 'create_date desc'

    code_id = fields.Many2one('hospital.discount.code', string="Discount Code", required=True)
    booking_id = fields.Many2one('hospital.service.booking', string="Booking", required=True)
    customer_name = fields.Char(related='booking_id.patient_name', string="Customer", readonly=True)
    service_name = fields.Char(related='booking_id.service_name', string="Service", readonly=True)
    
    original_amount = fields.Float(string="Original Amount", required=True)
    discount_amount = fields.Float(string="Discount Amount", required=True)
    final_amount = fields.Float(string="Final Amount", required=True)
    
    date_used = fields.Datetime(string="Date Used", default=fields.Datetime.now, readonly=True)


class ReferralWithdrawal(models.TransientModel):
    _name = 'hospital.referral.withdrawal'
    _description = 'Referral Balance Withdrawal'

    referral_id = fields.Many2one('hospital.referral.code', string="Referral Code", required=True)
    referrer_name = fields.Char(string="Referrer Name", readonly=True)
    referrer_mobile = fields.Char(string="Referrer Mobile", readonly=True)
    
    available_balance = fields.Float(string="Available Balance", readonly=True, compute='_compute_available_balance')
    withdrawal_amount = fields.Float(string="Withdrawal Amount", required=True)
    
    @api.depends('referral_id')
    def _compute_available_balance(self):
        """Compute available balance from referral code"""
        for record in self:
            if record.referral_id:
                # Get fresh data from database
                fresh_referral = record.env['hospital.referral.code'].browse(record.referral_id.id)
                record.available_balance = fresh_referral.available_balance
            else:
                record.available_balance = 0.0
    
    @api.onchange('referral_id')
    def _onchange_referral_id(self):
        """Update withdrawal amount when referral_id changes"""
        if self.referral_id:
            # Get fresh referral record to ensure latest balance
            fresh_referral = self.env['hospital.referral.code'].browse(self.referral_id.id)
            # Update withdrawal amount to match available balance
            self.withdrawal_amount = fresh_referral.available_balance
    
    withdrawal_method = fields.Selection([
        ('cash', 'Cash'),
        ('bank_transfer', 'Bank Transfer'),
        ('mobile_banking', 'Mobile Banking'),
        ('check', 'Check')
    ], string="Withdrawal Method", required=True, default='cash')
    
    notes = fields.Text(string="Notes")
    
    @api.constrains('withdrawal_amount')
    def _check_withdrawal_amount(self):
        for record in self:
            if record.withdrawal_amount <= 0:
                raise ValidationError("Withdrawal amount must be greater than zero.")
            if record.withdrawal_amount > record.available_balance:
                raise ValidationError(f"Withdrawal amount cannot exceed available balance of ৳{record.available_balance:.2f}")
    
    @api.onchange('withdrawal_amount')
    def _onchange_withdrawal_amount(self):
        if self.withdrawal_amount and self.withdrawal_amount > self.available_balance:
            return {
                'warning': {
                    'title': 'Insufficient Balance',
                    'message': f'Available balance is only ৳{self.available_balance:.2f}. Please enter a lower amount.'
                }
            }
    
    def action_process_withdrawal(self):
        """Process the withdrawal"""
        if self.withdrawal_amount <= 0:
            raise UserError("Please enter a valid withdrawal amount.")
        
        if self.withdrawal_amount > self.available_balance:
            raise UserError(f"Insufficient balance. Available: ৳{self.available_balance:.2f}")
        
        # Store remaining balance before withdrawal
        remaining_balance = self.available_balance - self.withdrawal_amount
        
        # Process the withdrawal (returns record)
        withdrawal_record = self.referral_id.process_withdrawal(
            self.withdrawal_amount,
            self.withdrawal_method,
            self.notes
        )
        
        # Create and Post Vendor Bill
        partner = self.env['res.partner'].search([('name', '=', self.referrer_name), ('mobile', '=', self.referrer_mobile)], limit=1)
        if not partner:
            partner = self.env['res.partner'].create({
                'name': self.referrer_name,
                'mobile': self.referrer_mobile,
                'supplier_rank': 1, # Vendor
            })

        # Create Bill
        journal = self.env['account.journal'].search([('type', '=', 'purchase')], limit=1)
        if journal:
            move = self.env['account.move'].create({
                'move_type': 'in_invoice', # Vendor Bill
                'partner_id': partner.id,
                'invoice_date': fields.Date.today(),
                'journal_id': journal.id,
                'referral_withdrawal_id': withdrawal_record.id, # Link for SMS trigger on payment
                'invoice_line_ids': [(0, 0, {
                    'name': f'Referral Withdrawal (Partial): {self.referral_id.name}',
                    'quantity': 1,
                    'price_unit': self.withdrawal_amount,
                })],
            })

            # move.action_post()
            
            return {
                'name': 'Referral Bill',
                'type': 'ir.actions.act_window',
                'res_model': 'account.move',
                'res_id': move.id,
                'view_mode': 'form',
                'target': 'current',
            }
        
        # Fallback if no journal found (should not happen in prod)
        return {
             'type': 'ir.actions.client',
             'tag': 'display_notification',
             'params': {
                 'title': '⚠️ Configuration Error',
                 'message': 'Purchase Journal not found. Please configure accounting.',
                 'type': 'warning'
             }
         }


class ReferralWithdrawalHistory(models.Model):
    _name = 'hospital.referral.withdrawal.history'
    _description = 'Referral Withdrawal History'
    _order = 'processed_date desc'

    referral_id = fields.Many2one('hospital.referral.code', string="Referral Code", required=True)
    referrer_name = fields.Char(related='referral_id.referrer_name', string="Referrer Name", readonly=True)
    
    withdrawal_amount = fields.Float(string="Withdrawal Amount", required=True)
    withdrawal_method = fields.Selection([
        ('cash', 'Cash'),
        ('bank_transfer', 'Bank Transfer'),
        ('mobile_banking', 'Mobile Banking'),
        ('check', 'Check')
    ], string="Withdrawal Method", required=True)
    
    status = fields.Selection([
        ('pending', 'Pending'),
        ('processed', 'Processed'),
        ('cancelled', 'Cancelled')
    ], string="Status", default='pending')
    
    processed_date = fields.Datetime(string="Processed Date")
    notes = fields.Text(string="Notes")
    processed_by = fields.Many2one('res.users', string="Processed By", default=lambda self: self.env.user)
    
    def action_print_withdrawal_receipt(self):
        """Print withdrawal receipt"""
        return self.env.ref('hospital_management_system.action_report_referral_withdrawal_receipt').report_action(self)