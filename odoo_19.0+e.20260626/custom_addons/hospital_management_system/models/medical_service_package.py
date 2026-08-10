# models/service_package.py - Services, Products & Packages
from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError
from datetime import datetime, timedelta
import logging

_logger = logging.getLogger(__name__)


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    # specific category for hospital services
    hospital_service_type = fields.Selection([
        ('facial', 'Facial Treatment'),
        ('laser', 'Laser Treatment'),
        ('body_contouring', 'Body Contouring'),
        ('hair_removal', 'Hair Removal'),
        ('bridal', 'Bridal Package'),
        ('student', 'Student Package'),
        ('skin_analysis', 'Skin Analysis'),
        ('sapphire_fue', 'Sapphire FUE'),
        ('dht', 'DHT'),
        ('big_fue', 'Big FUE'),
        ('other', 'Other')
    ], string="Category", help="Specific category for hospital services")

    is_hospital_service = fields.Boolean(string="Is Hospital Service", default=False)
    
    # Inventory Linkage
    inventory_product_id = fields.Many2one('product.product', string="Inventory Product", 
                                          domain=[('type', '=', 'product')],
                                          help="Link to an inventory product to inherit cost and pricing")

    # Session and Duration
    sessions = fields.Integer(string="Sessions", default=1, help="Number of sessions included", tracking=True)
    duration = fields.Float(string="Duration (hours)", help="Estimated duration per session", tracking=True)
    session_interval_days = fields.Integer(string="Days Between Sessions", default=7, help="Number of days between each session", tracking=True)
    flexible_sessions = fields.Boolean(string="Flexible Sessions", default=False, help="Allow customers to modify sessions and days between sessions during booking", tracking=True)

    # Package Cost Override (Specific to Packages)
    manual_total_cost = fields.Float(string="Manual Total Cost", help="Override calculated total cost for packages", tracking=True)
    use_manual_cost = fields.Boolean(string="Use Manual Cost", default=False, help="Use manual cost instead of calculated cost from package items", tracking=True)
    calculated_cost_from_items = fields.Float(string="Cost from Items", compute='_compute_calculated_cost_from_items', help="Total cost calculated from package line items")

    # Full Package/Service Pricing
    total_cost_price = fields.Float(string="Total Cost Price", compute='_compute_total_cost_price', store=True, help="Total cost for all sessions")
    selling_price = fields.Float(string="Final Selling Price", help="Override final selling price for full service/package", tracking=True)
    minimum_selling_price = fields.Float(string="Minimum Selling Price", help="Lowest allowed selling price - cannot discount below this amount", tracking=True)

    # Total Package Pricing (Computed)
    total_package_price = fields.Float(string="Total Package Price", compute='_compute_total_price', store=True, help="Total price for all sessions")

    # Hair Transplant Graft-based Pricing
    is_hair_transplant = fields.Boolean(string="Is Hair Transplant", compute='_compute_is_hair_transplant', store=True)
    cost_per_graft = fields.Float(string="Cost Per Graft", help="Internal cost per graft", tracking=True)
    selling_price_per_graft = fields.Float(string="Selling Price Per Graft", help="Selling price per graft", tracking=True)
    minimum_selling_price_per_graft = fields.Float(string="Minimum Selling Price per Graft", tracking=True)

    # Package Line Items
    package_line_ids = fields.One2many('hospital.service.package.item', 'product_tmpl_id', string="Package Items")

    # Service Details
    included_services = fields.Text(string="Included Services", help="List of services included in this package", tracking=True)
    terms_conditions = fields.Text(string="Terms & Conditions", tracking=True)

    # Statistical Fields
    booking_count = fields.Integer(string="Bookings", compute='_compute_booking_count')
    revenue_generated = fields.Float(string="Revenue Generated", compute='_compute_revenue')
    
    # Financial Metrics
    total_cost_all_bookings = fields.Float(string="Total Cost", compute='_compute_financial_metrics')
    total_profit_all_bookings = fields.Float(string="Total Profit", compute='_compute_financial_metrics')
    total_revenue_all_bookings = fields.Float(string="Total Revenue", compute='_compute_financial_metrics')
    profit_margin_percentage = fields.Float(string="Profit Margin %", compute='_compute_financial_metrics')
    total_sales_count = fields.Integer(string="Total Sales", compute='_compute_financial_metrics')

    @api.onchange('inventory_product_id')
    def _onchange_inventory_product_id(self):
        """Auto-populate pricing from inventory product"""
        if self.inventory_product_id:
            # Set Cost and Minimum Selling Price
            self.standard_price = self.inventory_product_id.standard_price
            self.minimum_selling_price = self.inventory_product_id.list_price
            
            # Default Selling Price (can be overridden)
            if not self.list_price or self.list_price == 0:
                self.list_price = self.inventory_product_id.list_price

    @api.depends('standard_price', 'sessions', 'manual_total_cost', 'use_manual_cost')
    def _compute_total_cost_price(self):
        for record in self:
            if record.manual_total_cost and record.use_manual_cost:
                 record.total_cost_price = record.manual_total_cost
            else:
                 record.total_cost_price = record.standard_price * record.sessions

    @api.depends('package_line_ids.line_cost_total')
    def _compute_calculated_cost_from_items(self):
        # Deprecated logic, keeping for safe measure but returning 0 or standard calculation if needed
        for record in self:
             record.calculated_cost_from_items = 0.0

    @api.depends('list_price', 'sessions', 'selling_price')
    def _compute_total_price(self):
        for record in self:
            if record.selling_price:
                record.total_package_price = record.selling_price
            else:
                record.total_package_price = record.list_price * record.sessions

    @api.depends('hospital_service_type')
    def _compute_is_hair_transplant(self):
        for record in self:
            record.is_hair_transplant = record.hospital_service_type in ['sapphire_fue', 'dht', 'big_fue']

    def _compute_booking_count(self):
        for record in self:
            booking_count = self.env['hospital.service.booking'].search_count([
                ('service_package_id', '=', record.id)
            ])
            record.booking_count = booking_count

    def _compute_revenue(self):
        for record in self:
            bookings = self.env['hospital.service.booking'].search([
                ('service_package_id', '=', record.id)
            ])
            total_revenue = sum(bookings.mapped('total_paid_amount'))
            record.revenue_generated = total_revenue

    def _compute_financial_metrics(self):
        for record in self:
            bookings = self.env['hospital.service.booking'].search([
                ('service_package_id', '=', record.id),
                ('manual_state', '!=', 'cancelled')
            ])
            if bookings:
                record.total_revenue_all_bookings = sum(bookings.mapped('final_price'))
                record.total_cost_all_bookings = sum(bookings.mapped('total_cost_price'))
                record.total_profit_all_bookings = record.total_revenue_all_bookings - record.total_cost_all_bookings
                if record.total_revenue_all_bookings > 0:
                    record.profit_margin_percentage = (record.total_profit_all_bookings / record.total_revenue_all_bookings) * 100
                else:
                    record.profit_margin_percentage = 0.0
                record.total_sales_count = len(bookings.filtered(lambda b: b.state not in ['draft', 'cancelled']))
            else:
                record.total_revenue_all_bookings = 0.0
                record.total_cost_all_bookings = 0.0
                record.total_profit_all_bookings = 0.0
                record.profit_margin_percentage = 0.0
                record.total_sales_count = 0

    def action_view_revenue(self):
        self.ensure_one()
        return {
            'name': "Revenue Analysis",
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'view_mode': 'list,form,graph,pivot',
            'domain': [('service_package_id', '=', self.id)],
            'context': {'default_service_package_id': self.id},
        }

    def action_view_profit_margin(self):
        self.ensure_one()
        return {
            'name': "Profit Margin Analysis",
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'view_mode': 'graph,pivot,list,form',
            'domain': [('service_package_id', '=', self.id)],
            'context': {'default_service_package_id': self.id},
        }

    def action_view_total_sales(self):
        self.ensure_one()
        return {
            'name': "Sales Analysis",
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'view_mode': 'list,form,graph,pivot',
            'domain': [('service_package_id', '=', self.id), ('state', 'not in', ['draft', 'cancelled'])],
            'context': {'default_service_package_id': self.id},
        }

    def action_view_bookings(self):
        return {
            'type': 'ir.actions.act_window',
            'name': f'Bookings - {self.name}',
            'res_model': 'hospital.service.booking',
            'view_mode': 'list,form',
            'domain': [('service_package_id', '=', self.id)],
            'context': {'default_service_package_id': self.id}
        }





class ServicePackageLegacy(models.Model):
    """
    Legacy model to prevent 'hospital.service.package' table deletion
    and satisfy existing Foreign Keys in 'hospital.service.booking'.
    """
    _name = 'hospital.service.package'
    _description = 'Legacy Service Package'
    name = fields.Char(string="Name")
    flexible_sessions = fields.Boolean(string="Flexible Sessions")
    is_hair_transplant = fields.Boolean(string="Is Hair Transplant")

    
class ServicePackageItem(models.Model):
    _name = 'hospital.service.package.item'
    _table = 'hospital_service_package_item'  # Explicitly set table name to avoid any auto-generated confusion
    _description = 'Service Package Line Items'
    _order = 'product_tmpl_id, sequence, id'

    # Basic Information
    product_tmpl_id = fields.Many2one('product.template', string="Package", required=True, ondelete='cascade')
    sequence = fields.Integer(string="Sequence", default=10)
    
    # Item Selection
    item_type = fields.Selection([
        ('service', 'Service'),
        ('product', 'Product')
    ], string="Item Type", required=True)
    
    service_id = fields.Many2one('product.template', string="Service", 
                                domain="[('type', '=', 'service')]", ondelete='cascade')
    product_id = fields.Many2one('product.template', string="Product", 
                                domain="[('type', 'in', ['product', 'consu'])]", ondelete='cascade')
    
    # Item Details
    name = fields.Char(string="Item Name", compute='_compute_item_details', store=True)
    description = fields.Text(string="Description")
    
    # Pricing
    currency_id = fields.Many2one('res.currency', string='Currency', 
                                 default=lambda self: self.env.company.currency_id)
    unit_cost = fields.Float(string="Unit Cost", compute='_compute_item_details', store=True)
    unit_price = fields.Float(string="Unit Selling Price", compute='_compute_item_details', store=True)
    quantity = fields.Float(string="Quantity", default=1.0, required=True)
    sessions = fields.Integer(string="Sessions", compute='_compute_item_details', store=True)
    
    # Discount
    discount_type = fields.Selection([
        ('fixed', 'Fixed Amount'),
        ('percent', 'Percentage')
    ], string="Discount Type", default='fixed')
    discount_amount = fields.Float(string="Discount Amount/Percentage", default=0.0)
    
    # Calculated Fields
    cost_subtotal = fields.Float(string="Cost Subtotal", compute='_compute_amounts', store=True)
    subtotal = fields.Float(string="Selling Subtotal", compute='_compute_amounts', store=True)
    discount_value = fields.Float(string="Discount Value", compute='_compute_amounts', store=True)
    line_cost_total = fields.Float(string="Line Cost Total", compute='_compute_amounts', store=True)
    line_total = fields.Float(string="Line Selling Total", compute='_compute_amounts', store=True)
    
    @api.depends('item_type', 'service_id', 'product_id')
    def _compute_item_details(self):
        for line in self:
            if line.item_type == 'service' and line.service_id:
                line.name = line.service_id.name
                line.unit_cost = line.service_id.standard_price
                line.unit_price = line.service_id.list_price
                line.sessions = line.service_id.sessions
            elif line.item_type == 'product' and line.product_id:
                line.name = line.product_id.name
                line.unit_cost = line.product_id.standard_price
                line.unit_price = line.product_id.list_price
                line.sessions = line.product_id.sessions
            else:
                line.name = ""
                line.unit_cost = 0.0
                line.unit_price = 0.0
                line.sessions = 1
    
    @api.depends('unit_cost', 'unit_price', 'quantity', 'sessions', 'discount_type', 'discount_amount')
    def _compute_amounts(self):
        for line in self:
            # Calculate cost subtotal
            line.cost_subtotal = line.unit_cost * line.quantity * line.sessions
            line.line_cost_total = line.cost_subtotal
            
            # Calculate selling subtotal
            line.subtotal = line.unit_price * line.quantity * line.sessions
            
            # Calculate discount value (only applies to selling price)
            if line.discount_type == 'fixed':
                line.discount_value = line.discount_amount
            else:  # percentage
                line.discount_value = (line.subtotal * line.discount_amount) / 100
            
            # Calculate line selling total
            line.line_total = line.subtotal - line.discount_value
    
    @api.onchange('item_type')
    def _onchange_item_type(self):
        """Clear the other field when item type changes"""
        if self.item_type == 'service':
            self.product_id = False
        elif self.item_type == 'product':
            self.service_id = False


class ServiceBooking(models.Model):
    _name = 'hospital.service.booking'
    _description = 'Service Package Bookings'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'booking_date desc'

    # Basic Information
    name = fields.Char(string="Booking Reference", required=True, copy=False, readonly=True, default='New')
    booking_date = fields.Datetime(string="Booking Date", default=fields.Datetime.now, tracking=True)
    
    # Customer Information
    patient_id = fields.Many2one('hospital.patient', string="Customer", required=True, tracking=True)
    patient_name = fields.Char(related='patient_id.name', string="Customer Name", readonly=True)
    patient_mobile = fields.Char(related='patient_id.contact_number', string="Mobile", readonly=True)
    
    # Related Records
    appointment_id = fields.Many2one('hospital.appointment', string="Related Appointment", help="Appointment that led to this service booking", tracking=True)
    
    # Service Information
    service_package_id = fields.Many2one('product.template', string="Service/Package", required=False, tracking=True, domain=[('is_hospital_service', '=', True)])
    legacy_service_name = fields.Char(string="Legacy Service Name", readonly=True, help="Name of service from previous system version")
    service_name = fields.Char(related='service_package_id.name', string="Service Name", readonly=True)
    sessions_included = fields.Integer(string="Sessions Included", compute='_compute_session_settings', store=True)
    
    # Flexible Session Customization
    is_flexible = fields.Boolean(related='service_package_id.flexible_sessions', string="Flexible Sessions", readonly=True)
    custom_sessions = fields.Integer(string="Custom Sessions", help="Override sessions when flexible is enabled")
    custom_session_interval = fields.Integer(string="Custom Days Between Sessions", help="Override days between sessions when flexible is enabled")
    
    # Service Provider & Sales Information
    service_provider_id = fields.Many2one('res.partner', string="Service Provider", 
                                         domain="[('is_company', '=', False), ('category_id.name', 'ilike', 'Provider')]",
                                         help="Select or create a service provider contact", tracking=True)
    sales_representative_id = fields.Many2one('hr.employee', string="Sales Representative", 
                                            help="Employee who sold this service", tracking=True)
    sale_order_id = fields.Many2one('sale.order', string="Sale Order", readonly=True, copy=False, help="Linked Sale Order")
    sale_order_state = fields.Selection(related='sale_order_id.state', string="Sale Order Status", readonly=True)
    session_interval_days = fields.Integer(string="Days Between Sessions", compute='_compute_session_settings', store=True)
    
    # Pricing
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id)
    price_per_session = fields.Float(string="Price Per Session", compute='_compute_price_per_session', store=True, help="Calculated as final_price / sessions")
    total_package_price = fields.Float(string="Total Package Price", compute='_compute_package_pricing', store=True, help="Total price for all sessions")
    final_price = fields.Float(string="Final Price", compute='_compute_final_price', store=True, help="Actual price customer will pay")
    
    # Hair Transplant Graft-based Pricing (visible only for hair transplant bookings)
    is_hair_transplant_booking = fields.Boolean(string="Is Hair Transplant Booking", related='service_package_id.is_hair_transplant', readonly=True)
    total_grafts = fields.Integer(string="Total Grafts", help="Number of grafts for this hair transplant booking", tracking=True)
    actual_cost_per_graft = fields.Float(string="Actual Cost Per Graft", related='service_package_id.cost_per_graft', readonly=True)
    actual_selling_price_per_graft = fields.Float(string="Actual Selling Price Per Graft", related='service_package_id.selling_price_per_graft', readonly=True)
    minimum_selling_price = fields.Float(string="Minimum Selling Price", related='service_package_id.minimum_selling_price', readonly=True)
    minimum_selling_price_per_graft = fields.Float(string="Minimum Selling Price per Graft", related='service_package_id.minimum_selling_price_per_graft', readonly=True)
    total_graft_cost = fields.Float(string="Total Graft Cost", compute='_compute_graft_pricing', store=True)
    selling_price_total_grafts = fields.Float(string="Selling Price Total Grafts", compute='_compute_graft_pricing', store=True, help="Total selling price for all grafts (becomes session price)")
    
    # Session Tracking
    sessions_completed = fields.Integer(string="Sessions Completed", default=0, tracking=True)
    sessions_remaining = fields.Integer(string="Sessions Remaining", compute='_compute_sessions_remaining')
    sessions_unpaid = fields.Integer(string="Unpaid Sessions", compute='_compute_unpaid_sessions', store=True)
    
    # Dynamic Status based on sessions
    state = fields.Selection([
        ('draft', 'Draft'),
        ('sale_created', 'Sales Created'),
        ('confirmed', 'Confirmed'),
        ('s1', 'Session 1 Completed'),
        ('s2', 'Session 2 Completed'),
        ('s3', 'Session 3 Completed'),
        ('s4', 'Session 4 Completed'),
        ('s5', 'Session 5 Completed'),
        ('s6', 'Session 6 Completed'),
        ('s7', 'Session 7 Completed'),
        ('s8', 'Session 8 Completed'),
        ('s9', 'Session 9 Completed'),
        ('s10', 'Session 10 Completed'),
        ('s11', 'Session 11 Completed'),
        ('s12', 'Session 12 Completed'),
        ('completed', 'All Sessions Completed'),
        ('cancelled', 'Cancelled')
    ], string="Status", default='draft', compute='_compute_state', store=True, tracking=True)
    
    manual_state = fields.Selection([
        ('draft', 'Draft'),
        ('sale_created', 'Sales Created'),
        ('confirmed', 'Confirmed'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled')
    ], string="Manual State", default='draft', tracking=True)
    
    
    # Booking Fees
    booking_fee = fields.Float(string="Booking Fee", default=0.0, tracking=True)
    booking_fee_invoice_id = fields.Many2one('account.move', string="Booking Fee Invoice", readonly=True, copy=False)
    booking_fee_paid = fields.Boolean(string="Booking Fee Paid", default=False, tracking=True)

    booking_payment_method = fields.Selection([
        ('cash', 'Cash'),
        ('bank', 'Bank Transfer'),
        ('card', 'Card Payment'),
        ('bkash', 'bKash'),
        ('nagad', 'Nagad'),
        ('upay', 'Upay'),
        ('rocket', 'Rocket'),
        ('online', 'Online Payment'),
        ('others', 'Others')
    ], string="Booking Payment Method", default='cash', tracking=True)
    
    # Referral Logic
    referral_code_id = fields.Many2one('hospital.referral.code', string="Referral Code", tracking=True)
    discount_amount = fields.Float(string="Discount Amount", default=0.0, tracking=True)
    discount_type = fields.Selection([('fixed', 'Fixed'), ('percentage', 'Percentage')], string="Discount Type")
    discount_code_id = fields.Many2one('hospital.discount.code', string="Discount Code", tracking=True)
    manual_discount_amount = fields.Float(string="Manual Discount", default=0.0, tracking=True)
    discount_code_input = fields.Char(string="Discount/Referral Code Input")
    
    referral_reward_paid_amount = fields.Float(string="Referral Reward Paid", default=0.0, copy=False, help="Total reward already paid to referrer")

    @api.constrains('sessions_completed', 'sessions_unpaid', 'state')
    def _trigger_referral_reward_check(self):
        """Trigger reward check on key field changes"""
        # Avoid recursion if logic writes to these fields (it writes to referral_reward_paid_amount, which is safe)
        self._check_referral_reward_trigger()

    def _check_referral_reward_trigger(self):
        """Check and process session-wise referral rewards"""
        for booking in self:
            if not booking.referral_code_id:
                continue

            # Calculate Total Potential Reward
            # We use the final price as basis, assuming it's the intended base.
            # CAUTION: If discount changes, total reward might change. 
            # We stick to current calculation.
            referral = booking.referral_code_id
            total_potential_reward = referral.calculate_referrer_reward(
                booking.final_price, 
                booking.discount_amount, 
                booking.service_package_id
            )

            if total_potential_reward <= 0:
                continue

            sessions_total = booking.sessions_included
            if sessions_total <= 0:
                continue

            reward_per_session = total_potential_reward / sessions_total

            # Calculate Qualified Sessions (Paid AND Delivered)
            delivered_count = booking.sessions_completed
            # sessions_unpaid is reliable? It usually tracks invoices.
            paid_count = sessions_total - booking.sessions_unpaid
            
            # Qualified is the Overlap
            qualified_count = min(delivered_count, paid_count)
            # Ensure non-negative
            qualified_count = max(0, qualified_count)

            earned_reward = qualified_count * reward_per_session
            
            # Check if we owe anything
            due_reward = earned_reward - booking.referral_reward_paid_amount
            
            if due_reward > 0.01: # 1 cent tolerance
                # Proccess Reward
                referral.process_referral_reward(
                    booking, 
                    payment_type='session', 
                    reward_amount=due_reward
                )
                # Update Paid Amount
                # Use sudo to bypass potential access rights if triggered by non-manager?
                # But here we are usually sudo or ample rights.
                booking.sudo().write({
                    'referral_reward_paid_amount': booking.referral_reward_paid_amount + due_reward
                })
    
    def action_create_sale_quotation(self):
        """Create a Sale Quotation for the booking content"""
        self.ensure_one()
        if not self.patient_id:
            raise UserError("Please select a patient first.")
        
        # Get Product Variant (Template -> Product)
        product = self.service_package_id.product_variant_id
        if not product:
             # Fallback if no variant found (rare for service)
             product = self.env['product.product'].search([('product_tmpl_id', '=', self.service_package_id.id)], limit=1)
        
        if not product:
             raise UserError("No product variant found for this service.")

        # Calculate Price and Discount Details
        # We want to show Original Price and Discount % on the Quote
        gross_total = self.total_package_price
        total_discount = self.discount_amount + self.manual_discount_amount
        
        # Avoid division by zero
        if self.sessions_included > 0:
            gross_price_per_unit = gross_total / self.sessions_included
        else:
            gross_price_per_unit = 0.0

        discount_percent = 0.0
        if gross_total > 0:
            discount_percent = (total_discount / gross_total) * 100

        partner = self.patient_id.partner_id
        if not partner:
            # Auto-create partner for legacy patients if missing
            partner = self.env['res.partner'].create({
                'name': self.patient_id.name,
                'phone': self.patient_id.contact_number,
                'customer_rank': 1,
            })
            # Link back to patient to fix future issues
            self.patient_id.partner_id = partner.id

        vals = {
            'partner_id': partner.id,
            'origin': self.name,
            'order_line': [(0, 0, {
                'product_id': product.id,
                'name': f"{self.service_package_id.name} ({self.sessions_included} Sessions)",
                'product_uom_qty': self.sessions_included,
                'price_unit': gross_price_per_unit, # Original Price
                'discount': discount_percent,       # Discount Percentage
            })]
        }
        sale_order = self.env['sale.order'].create(vals)
        self.sale_order_id = sale_order.id
        self.manual_state = 'sale_created'
        
        return self.action_view_sale_order()

    def action_view_sale_order(self):
        """Smart button action to view linked sale order"""
        self.ensure_one()
        if not self.sale_order_id:
             return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'No Sale Order',
                    'message': 'There is no Sale Order linked to this booking.',
                    'type': 'warning',
                    'sticky': False,
                }
            }
        return {
            'name': 'Sale Order',
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
            'view_mode': 'form',
            'res_id': self.sale_order_id.id,
            'target': 'current',
        }   
    def action_view_invoices(self):
        self.ensure_one()
        if not self.sale_order_id:
             return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'No Invoices',
                    'message': 'There is no Sale Order linked to this booking, so no invoices can be viewed.',
                    'type': 'warning',
                    'sticky': False,
                }
            }
        
        invoices = self.sale_order_id.invoice_ids
        action = {
            'name': 'Invoices',
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'context': {'create': False},
        }
        
        if len(invoices) == 1:
            action['view_mode'] = 'form'
            action['res_id'] = invoices.id
        else:
            action['view_mode'] = 'list,form'
            action['domain'] = [('id', 'in', invoices.ids)]
            
        return action

    def _compute_delivery_count(self):
        for record in self:
            if record.sale_order_id:
                record.delivery_count = len(record.sale_order_id.picking_ids)
            else:
                record.delivery_count = 0

    delivery_count = fields.Integer(string="Deliveries", compute='_compute_delivery_count')

    def action_view_deliveries(self):
        """Smart button action to view linked deliveries"""
        self.ensure_one()
        if not self.sale_order_id:
             return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'No Deliveries',
                    'message': 'There is no Sale Order linked to this booking, so no deliveries can be viewed.',
                    'type': 'warning',
                    'sticky': False,
                }
            }
        
        pickings = self.sale_order_id.picking_ids
        action = {
            'name': 'Deliveries',
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'list,form',
            'context': {'default_origin': self.name, 'create': False},
        }
        
        if len(pickings) == 1:
            action['view_mode'] = 'form'
            action['res_id'] = pickings.id
        else:
            action['domain'] = [('id', 'in', pickings.ids)]
            
        return action

    full_package_payment_method = fields.Selection([
        ('cash', 'Cash'),
        ('bank', 'Bank Transfer'),
        ('card', 'Card Payment'),
        ('bkash', 'bKash'),
        ('nagad', 'Nagad'),
        ('upay', 'Upay'),
        ('others', 'Others'),
    ], string="Full Package Payment Method", compute='_compute_payment_method', store=True)
    
    # Amount Tracking for Receipt
    booking_amount = fields.Float(string="Booking Amount", compute='_compute_booking_amount', store=True)
    remaining_amount = fields.Float(string="Remaining Amount to Pay", compute='_compute_remaining_amount', store=True)
    
    # Costing and Profit Analysis
    total_cost_price = fields.Float(string="Total Cost Price", compute='_compute_total_cost_booking', store=True)
    profit_amount = fields.Float(string="Profit Amount", compute='_compute_profit_analysis', store=True)
    profit_margin = fields.Float(string="Profit Margin %", compute='_compute_profit_analysis', store=True)
    discount_percentage = fields.Float(string="Discount %", compute='_compute_discount_percentage', store=True)
    
    # Package Information
    is_package_deal = fields.Boolean(string="Package Deal", compute='_compute_is_package_deal', store=True,
                                     help="True if this booking uses package pricing (override selling price)")
    package_discount = fields.Float(string="Package Discount", compute='_compute_package_discount', store=True,
                                    help="Discount amount when buying as package vs individual sessions")
    
    # Overall Payment Status
    payment_status = fields.Selection([
        ('unpaid', 'Unpaid'),
        ('booking_paid', 'Booking Fee Paid'),
        ('partial', 'Partially Paid'),
        ('paid', 'Fully Paid')
    ], string="Payment Status", compute='_compute_payment_status', store=True)
    
    # Session Payment Lines
    session_payment_ids = fields.One2many('hospital.service.session.payment', 'booking_id', string="Session Payments")
    
    
    # Booking Payment Lines
    booking_payment_ids = fields.One2many('hospital.booking.payment', 'booking_id', string="Booking Payments")
    booking_payment_count = fields.Integer(string="Booking Payment Count", compute='_compute_booking_payment_count', store=True)
    
    # Next Session Information
    next_session_date = fields.Datetime(string="Next Session Date", compute='_compute_next_session_info', store=False)
    next_session_number = fields.Integer(string="Next Session Number", compute='_compute_next_session_info', store=False)
    
    # Discount System
    discount_code_input = fields.Char(string="Discount/Referral Code", help="Enter discount code or referral code", tracking=True)
    discount_code_id = fields.Many2one('hospital.discount.code', string="Applied Discount Code", readonly=True, tracking=True)
    referral_code_id = fields.Many2one('hospital.referral.code', string="Applied Referral Code", readonly=True, tracking=True)
    
    # Discount Amounts
    original_price = fields.Float(string="Original Price", help="Price before any discounts", tracking=True)
    discount_amount = fields.Float(string="Discount Amount", readonly=True, tracking=True)
    discount_type = fields.Selection([
        ('discount', 'Discount Code'),
        ('referral', 'Referral Code'),
        ('manual', 'Manual Discount'),
        ('combined', 'Combined Discounts')
    ], string="Discount Type Applied", readonly=True, tracking=True)
    
    # Manual Discount System
    manual_discount_amount = fields.Float(string="Manual Discount Amount", default=0.0, tracking=True)
    manual_discount_reason = fields.Text(string="Manual Discount Reason", help="Reason for manual discount (e.g., aid, special case)", tracking=True)
    
    # Hair Transplant Per-Graft Manual Discount
    manual_discount_per_graft = fields.Float(string="Manual Discount per Graft", default=0.0, tracking=True, help="Manual discount amount per graft for hair transplant procedures")
    manual_discount_total_grafts = fields.Float(string="Total Graft Discount", compute='_compute_manual_graft_discount', store=True, help="Total discount for all grafts")
    manual_discount_per_graft_percentage = fields.Float(string="Manual Discount per Graft (%)", compute='_compute_manual_graft_discount_percentage', store=True, help="Manual discount percentage per graft for hair transplant procedures")

    # Hair Transplant After-Discount Fields
    selling_price_per_graft_after_discount = fields.Float(string="Selling Price per Graft After Discount", compute='_compute_after_discount_pricing', store=True, help="Final selling price per graft after manual discount")
    total_selling_after_discount = fields.Float(string="Total Selling After Discount", compute='_compute_after_discount_pricing', store=True, help="Total selling price for all grafts after manual discount")


    manual_discount_authorized_by = fields.Many2one('hr.employee', string="Discount Authorized By", help="Doctor/Staff who authorized the manual discount", tracking=True)
    manual_discount_given_by = fields.Many2one('hr.employee', string="Discount Given By", help="Front desk staff who applied the manual discount", tracking=True)
    manual_discount_date = fields.Datetime(string="Manual Discount Date", tracking=True)
    total_discount_amount = fields.Float(string="Total Discount Amount", compute='_compute_total_discount', store=True)
    
    # Referrer Reward (for referral codes)
    referrer_reward_amount = fields.Float(string="Referrer Reward Amount", readonly=True, tracking=True)
    
    # Payment Tracking Fields
    total_paid_amount = fields.Float(string="Total Paid Amount", compute='_compute_payment_amounts', store=True)
    booking_fee_amount_paid = fields.Float(string="Booking Fee Amount Paid", compute='_compute_payment_amounts', store=True)
    
    # Notes
    notes = fields.Text(string="Notes", tracking=True)
    
    @api.depends('booking_payment_ids.amount')
    def _compute_payment_amounts(self):
        """Compute payment related amounts"""
        for record in self:
            total_paid = sum(record.booking_payment_ids.mapped('amount'))
            record.total_paid_amount = total_paid
            
            # Calculate booking fee amount paid
            booking_fee_payments = record.booking_payment_ids.filtered(lambda p: p.payment_type == 'booking_fee')
            record.booking_fee_amount_paid = sum(booking_fee_payments.mapped('amount'))
    
    @api.depends('sessions_included', 'sessions_completed')
    def _compute_sessions_remaining(self):
        for record in self:
            record.sessions_remaining = record.sessions_included - record.sessions_completed
    
    @api.depends('service_package_id.sessions', 'service_package_id.session_interval_days', 'custom_sessions', 'custom_session_interval', 'is_flexible')
    def _compute_session_settings(self):
        """Compute session count and interval based on flexibility settings"""
        for record in self:
            # Handle sessions count
            if record.is_flexible and record.custom_sessions:
                record.sessions_included = record.custom_sessions
            else:
                record.sessions_included = record.service_package_id.sessions or 1
            
            # Handle session interval
            if record.is_flexible and record.custom_session_interval:
                record.session_interval_days = record.custom_session_interval
            else:
                record.session_interval_days = record.service_package_id.session_interval_days or 7
    
    @api.depends('session_payment_ids.paid_status', 'sessions_included', 'sale_order_id.invoice_ids.payment_state', 'final_price')
    def _compute_unpaid_sessions(self):
        """Compute number of unpaid sessions"""
        for record in self:
            if record.session_payment_ids:
                # Count unpaid sessions
                unpaid_count = len(record.session_payment_ids.filtered(lambda s: not s.paid_status))
                record.sessions_unpaid = unpaid_count
            elif record.sale_order_id:
                # Calculate based on SO Invoices
                total_paid = 0.0
                for inv in record.sale_order_id.invoice_ids:
                    if inv.state == 'posted':
                        # Use amount_total - amount_residual to get paid amount
                        # Handle different currencies if needed (assuming same for simplicity or handling later)
                        total_paid += (inv.amount_total - inv.amount_residual)
                
                if record.final_price > 0.01:
                    # Calculate proportional paid sessions
                    # Floating point safety
                    ratio = total_paid / record.final_price
                    # If ratio > 0.99 (basically 1), consider all paid
                    if ratio >= 0.99:
                        record.sessions_unpaid = 0
                    else:
                        paid_sessions = int(ratio * record.sessions_included)
                        record.sessions_unpaid = max(0, record.sessions_included - paid_sessions)
                else:
                     record.sessions_unpaid = 0
            else:
                # If no session payments created yet, all sessions are unpaid
                record.sessions_unpaid = record.sessions_included
    
    @api.depends('final_price', 'sessions_included', 'service_package_id.list_price')
    def _compute_price_per_session(self):
        """Compute the effective price per session"""
        for record in self:
            if record.final_price > 0 and record.sessions_included > 0:
                record.price_per_session = record.final_price / record.sessions_included
            else:
                record.price_per_session = record.service_package_id.list_price
    
    @api.depends('total_grafts', 'actual_cost_per_graft', 'actual_selling_price_per_graft')
    def _compute_graft_pricing(self):
        """Compute graft-based pricing for hair transplant bookings"""
        for record in self:
            if record.is_hair_transplant_booking and record.total_grafts > 0:
                record.total_graft_cost = record.total_grafts * record.actual_cost_per_graft
                record.selling_price_total_grafts = record.total_grafts * record.actual_selling_price_per_graft
            else:
                record.total_graft_cost = 0.0
                record.selling_price_total_grafts = 0.0
    
    @api.depends('manual_discount_per_graft', 'total_grafts')
    def _compute_manual_graft_discount(self):
        """Compute total manual discount based on per-graft discount for hair transplant procedures"""
        for record in self:
            if record.is_hair_transplant_booking and record.manual_discount_per_graft > 0 and record.total_grafts > 0:
                record.manual_discount_total_grafts = record.manual_discount_per_graft * record.total_grafts
                # Auto-update the main manual_discount_amount field
                record.manual_discount_amount = record.manual_discount_total_grafts
            else:
                record.manual_discount_total_grafts = 0.0

    @api.depends('manual_discount_per_graft', 'actual_selling_price_per_graft')
    def _compute_manual_graft_discount_percentage(self):
        """Compute manual discount percentage per graft for hair transplant procedures"""
        for record in self:
            if (record.is_hair_transplant_booking and
                record.manual_discount_per_graft > 0 and
                record.actual_selling_price_per_graft > 0):
                record.manual_discount_per_graft_percentage = round((
                    record.manual_discount_per_graft / record.actual_selling_price_per_graft
                ) * 100, 2)
            else:
                record.manual_discount_per_graft_percentage = 0.0

    @api.depends('actual_selling_price_per_graft', 'manual_discount_per_graft', 'total_grafts')
    def _compute_after_discount_pricing(self):
        """Compute selling prices after manual discount for hair transplant procedures"""
        for record in self:
            if record.is_hair_transplant_booking and record.total_grafts > 0:
                record.selling_price_per_graft_after_discount = record.actual_selling_price_per_graft - record.manual_discount_per_graft
                record.total_selling_after_discount = record.selling_price_per_graft_after_discount * record.total_grafts
            else:
                record.selling_price_per_graft_after_discount = 0.0
                record.total_selling_after_discount = 0.0

    
    @api.depends('service_package_id.selling_price')
    def _compute_is_package_deal(self):
        for record in self:
            record.is_package_deal = bool(record.service_package_id.selling_price)
    
    @api.depends('final_price', 'total_package_price')
    def _compute_package_discount(self):
        for record in self:
            if record.service_package_id.selling_price and record.total_package_price > 0:
                # Discount = Individual items total - Final package price
                record.package_discount = record.total_package_price - record.final_price
            else:
                record.package_discount = 0.0
    
    @api.onchange('discount_code_input')
    def _onchange_discount_code_input(self):
        """Auto-detect and apply discount or referral code"""
        if not self.discount_code_input:
            # Clear applied discounts if code is removed
            self.discount_code_id = False
            self.referral_code_id = False
            self.discount_amount = 0.0
            self.discount_type = False
            self.referrer_reward_amount = 0.0
            return
        
        code = self.discount_code_input.strip().upper()
        
        # First check if it's a discount code
        discount_code = self.env['hospital.discount.code'].search([
            ('name', '=', code),
            ('status', '=', 'active')
        ], limit=1)
        
        if discount_code:
            try:
                # Validate discount code with customer info
                discount_code.validate_discount(self.total_package_price, self.service_package_id, self.patient_id)
                
                # Apply discount
                discount_amount = discount_code.calculate_discount(self.total_package_price)
                
                # Set discount fields
                self.discount_code_id = discount_code.id
                self.referral_code_id = False
                self.discount_amount = discount_amount
                self.discount_type = 'discount'
                self.referrer_reward_amount = 0.0
                self.original_price = self.total_package_price
                
                return {
                    'warning': {
                        'title': 'Discount Applied!',
                        'message': f'Discount code "{code}" applied. You save ৳{discount_amount:.2f}!'
                    },
                    'domain': {},
                    'value': {}
                }
            except ValidationError as e:
                return {
                    'warning': {
                        'title': 'Invalid Discount Code',
                        'message': str(e)
                    }
                }
        
        # Check if it's a referral code (mobile number or unique code)
        referral_code = self.env['hospital.referral.code'].find_by_code(code)
        
        if referral_code:
            try:
                # Validate referral code
                referral_code.validate_referral(self.service_package_id)
                
                # Calculate discount and referrer reward
                discount_amount = referral_code.calculate_discount(self.total_package_price, self.service_package_id)
                reward_amount = referral_code.calculate_referrer_reward(self.total_package_price, discount_amount, self.service_package_id)
                
                # Set referral fields
                self.discount_code_id = False
                self.referral_code_id = referral_code.id
                self.discount_amount = discount_amount
                self.discount_type = 'referral'
                self.referrer_reward_amount = reward_amount
                self.original_price = self.total_package_price
                
                return {
                    'warning': {
                        'title': 'Referral Applied!',
                        'message': f'Referral code "{code}" applied. You save ৳{discount_amount:.2f}! Referrer will earn ৳{reward_amount:.2f}'
                    },
                    'domain': {},
                    'value': {}
                }
            except ValidationError as e:
                return {
                    'warning': {
                        'title': 'Invalid Referral Code',
                        'message': str(e)
                    }
                }
        
        # Code not found
        return {
            'warning': {
                'title': 'Code Not Found',
                'message': f'The code "{code}" is not valid or has expired.'
            }
        }
    
    def action_check_discount_code(self):
        """Check and apply discount/referral code manually via button"""
        if self.sale_order_id:
             return {
                'warning': {
                    'title': 'Use Sales Quotation',
                    'message': 'Please apply discounts or referral codes directly on the linked Sales Quotation.'
                }
            }

        if not self.discount_code_input:
            return {
                'warning': {
                    'title': 'No Code Entered',
                    'message': 'Please enter a discount or referral code first.'
                }
            }
        
        code = self.discount_code_input.strip().upper()
        
        # Clear any existing discounts first
        self.discount_code_id = False
        self.referral_code_id = False
        self.discount_amount = 0.0
        self.discount_type = False
        self.referrer_reward_amount = 0.0
        self.original_price = 0.0
        
        # 1. Check if it's a Referral Code (Priority)
        referral_code = self.env['hospital.referral.code'].find_by_code(code)
        
        if referral_code:
            try:
                # Get the base price (before any discount)
                base_price = self.service_package_id.selling_price or self.total_package_price
                
                # Check Sale Order State
                if self.sale_order_id and self.sale_order_id.state not in ['draft', 'sent']:
                     raise ValidationError("Cannot apply referral code: Sales Order is already confirmed.")
                
                # Validate referral code
                referral_code.validate_referral(self.service_package_id)
                
                # Calculate discount and referrer reward
                discount_amount = referral_code.calculate_discount(base_price, self.service_package_id)
                reward_amount = referral_code.calculate_referrer_reward(base_price, discount_amount, self.service_package_id)
                
                # Apply referral
                self.referral_code_id = referral_code.id
                self.discount_amount = discount_amount
                self.discount_type = 'referral'
                self.referrer_reward_amount = reward_amount
                self.original_price = base_price
                
                # Regenerate session payments to apply discount
                self._update_session_payments_after_discount()
                
                return {
                    'type': 'ir.actions.act_window',
                    'res_model': 'hospital.service.booking',
                    'res_id': self.id,
                    'view_mode': 'form',
                    'target': 'current',
                    'context': {
                        'referral_applied': True,
                        'referral_message': f'Referral code "{code}" successfully applied! You save ৳{discount_amount:,.2f}. Referrer ({referral_code.referrer_name}) will earn ৳{reward_amount:,.2f}'
                    }
                }
                
            except ValidationError as e:
                return {
                    'warning': {
                        'title': 'Invalid Referral Code',
                        'message': str(e)
                    }
                }
        
        # 2. Check Odoo Sales Coupon / Promo Code (Loyalty Standard)
        if not self.sale_order_id:
             return {
                'warning': {
                    'title': 'No Quotation Found',
                    'message': 'To apply a promo code, please create a Quotation first (click "Create Quotation").'
                }
            }
            
        if self.sale_order_id.state not in ['draft', 'sent']:
             return {
                'warning': {
                    'title': 'Cannot Apply Code',
                    'message': 'Sales Order is already confirmed or cancelled.'
                }
            }
            
        if self.sale_order_id.invoice_ids:
              return {
                'warning': {
                    'title': 'Cannot Apply Code',
                    'message': 'Invoices have already been generated for this booking.'
                }
            }

        # Attempt to apply code on Sales Order
        # _try_apply_code returns dict with result or 'error'/'not_found'
        # OR a dict of {coupon: rewards} if successful (claimable rewards)
        res = self.sale_order_id._try_apply_code(code)
        
        if 'error' in res:
             return {
                'warning': {
                    'title': 'Invalid Promo Code',
                    'message': res['error']
                }
            }
        
        if res.get('not_found'):
             return {
                'warning': {
                    'title': 'Code Not Found',
                    'message': f'The code "{code}" is not valid or expired.'
                }
            }
        
        # If we got here, 'res' contains claimable rewards: {coupon: rewards}
        # We need to manually apply the reward since _try_apply_code doesn't do it automatically
        reward_applied = False
        if res:
            for coupon, rewards in res.items():
                if rewards:
                    # Apply the first available reward for this coupon
                    self.sale_order_id._apply_program_reward(rewards[0], coupon)
                    reward_applied = True
                    break # Stop after applying one reward
        
        if not reward_applied:
             return {
                'warning': {
                    'title': 'Code Valid but Not Applicable',
                    'message': 'The code is valid but no specific reward could be applied to this order (check conditions).'
                }
            }

        # Success! Update Programs & Rewards to ensure lines are recalculated/reordered
        self.sale_order_id._update_programs_and_rewards()
        
        # Sync Discount Amount from Sales Order Reward
        # reward_amount is computed on SO (sum of reward lines)
        so_reward_amount = self.sale_order_id.reward_amount
        
        self.discount_amount = abs(so_reward_amount)
        self.discount_type = 'discount'
        self.original_price = self.total_package_price
        
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'discount_applied': True,
                'discount_message': f'Promo code "{code}" applied successfully! Total Discount: ৳{self.discount_amount:,.2f}'
            }
        }
    
    def action_clear_discount_code(self):
        """Clear any applied discount or referral code"""
        # Store original values for notification
        discount_amount = self.discount_amount
        discount_type = self.discount_type
        
        # Clear all discount fields
        self.discount_code_input = ''
        self.discount_code_id = False
        self.referral_code_id = False
        self.discount_amount = 0.0
        self.discount_type = False
        self.referrer_reward_amount = 0.0
        self.original_price = 0.0
        
        # Regenerate session payments to remove discount
        self._update_session_payments_after_discount()
        
        # Return form reload action for instant update
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'discount_cleared': True,
                'clear_message': f'Discount of ৳{discount_amount:,.2f} has been removed.'
            }
        }
    
    @api.depends('sessions_completed', 'sessions_included', 'session_payment_ids.session_date', 'session_payment_ids.session_status')
    def _compute_next_session_info(self):
        for record in self:
            if record.sessions_completed >= record.sessions_included:
                # All sessions completed
                record.next_session_date = False
                record.next_session_number = 0
            else:
                # Find next session
                next_session_num = record.sessions_completed + 1
                next_session = record.session_payment_ids.filtered(
                    lambda s: s.session_number == next_session_num
                )
                if next_session:
                    record.next_session_date = next_session.session_date
                    record.next_session_number = next_session_num
                else:
                    record.next_session_date = False
                    record.next_session_number = next_session_num
    
    @api.depends('sale_order_id.amount_total', 'service_package_id.total_package_price', 'service_package_id.list_price', 'custom_sessions', 'is_flexible', 'sessions_included', 'selling_price_total_grafts', 'is_hair_transplant_booking')
    def _compute_package_pricing(self):
        for record in self:
            if record.is_hair_transplant_booking and record.selling_price_total_grafts > 0:
                # For hair transplant bookings, use graft-based pricing
                record.total_package_price = record.selling_price_total_grafts
            elif record.is_flexible and record.custom_sessions:
                # For flexible services with custom sessions: multiply price_per_session by custom_sessions
                record.total_package_price = record.service_package_id.list_price * record.custom_sessions
            elif record.service_package_id:
                # Prioritize Service Package Pricing over SO Total to avoid circular discount logic
                 record.total_package_price = record.service_package_id.total_package_price
            elif record.sale_order_id:
                 # Legacy/Fallback: Use SO Total if no package definition
                record.total_package_price = record.sale_order_id.amount_total
            else:
                 record.total_package_price = 0.0
    
    @api.depends('service_package_id.selling_price', 'service_package_id.total_package_price', 'total_package_price', 'discount_amount', 'manual_discount_amount')
    def _compute_final_price(self):
        for record in self:
            # Use the service package's override selling price if set, otherwise use calculated total
            if record.service_package_id.selling_price:
                base_price = record.service_package_id.selling_price
            else:
                base_price = record.total_package_price
            
            # Apply all discounts (code/referral + manual)
            total_discount = record.discount_amount + record.manual_discount_amount
            record.final_price = base_price - total_discount
    
    @api.depends('manual_state', 'sessions_completed', 'sessions_included', 'sale_order_id.state')
    def _compute_state(self):
        for record in self:
            if record.manual_state == 'draft':
                record.state = 'draft'
            elif record.manual_state == 'cancelled':
                record.state = 'cancelled'
            elif record.manual_state == 'confirmed':
                if record.sessions_completed == 0:
                    record.state = 'confirmed'
                elif record.sessions_completed >= record.sessions_included:
                    record.state = 'completed'
                else:
                    # Dynamic session state (S1, S2, S3, etc.)
                    session_num = min(record.sessions_completed, 12)  # Cap at 12 sessions
                    record.state = f's{session_num}'
            elif record.manual_state == 'completed':
                record.state = 'completed'
            elif record.manual_state == 'sale_created':
                if not record.sale_order_id or record.sale_order_id.state == 'cancel':
                    record.state = 'draft'
                else:
                    record.state = 'sale_created'
            else:
                record.state = 'draft'
    
    @api.depends('booking_fee_invoice_id.payment_state', 'session_payment_ids.paid_status', 'sale_order_id.invoice_ids.payment_state')
    def _compute_booking_fee_paid(self):
        for record in self:
            if record.sale_order_id:
                # Check if ANY invoice covering the booking fee amount is paid
                # Or check specific linked invoice
                invoice_paid = False
                
                # Primary check: Linked Booking Fee Invoice
                if record.booking_fee_invoice_id and record.booking_fee_invoice_id.payment_state in ['paid', 'in_payment']:
                    invoice_paid = True
                
                # Secondary check: Any invoice on SO is paid (implied booking fee paid if total paid > fee)
                # Ideally, we rely on the specific invoice or down payment line
                elif any(inv.payment_state in ['paid', 'in_payment'] for inv in record.sale_order_id.invoice_ids):
                     # Simple check: If total paid > booking fee
                     total_paid = sum(inv.amount_total - inv.amount_residual for inv in record.sale_order_id.invoice_ids if inv.state == 'posted')
                     if total_paid >= record.booking_fee:
                         invoice_paid = True

                record.booking_fee_paid = invoice_paid
                
                if invoice_paid and record.manual_state == 'sale_created':
                    record.manual_state = 'confirmed'
            else:
                # Legacy
                legacy_paid = any(p.name == 'Booking Fee' and p.paid_status == 'paid' for p in record.session_payment_ids)
                record.booking_fee_paid = legacy_paid

    booking_fee_paid = fields.Boolean(string="Booking Fee Paid", compute='_compute_booking_fee_paid', store=True)
    
    @api.depends('booking_fee_paid', 'session_payment_ids.paid_status', 'sessions_included')
    def _compute_payment_status(self):
        for record in self:
            paid_sessions = len(record.session_payment_ids.filtered('paid_status'))
            total_sessions = record.sessions_included
            
            if not record.booking_fee_paid and not paid_sessions:
                record.payment_status = 'unpaid'
            elif record.booking_fee_paid and not paid_sessions:
                record.payment_status = 'booking_paid'
            elif paid_sessions > 0 and paid_sessions < total_sessions:
                record.payment_status = 'partial'
            elif paid_sessions == total_sessions:
                record.payment_status = 'paid'
            else:
                record.payment_status = 'unpaid'
                
    @api.depends('sale_order_id.invoice_ids.state', 'sale_order_id.invoice_ids.journal_id')
    def _compute_payment_method(self):
        for record in self:
            if record.sale_order_id and record.sale_order_id.invoice_ids:
                # Get the last paid invoice
                paid_invoices = record.sale_order_id.invoice_ids.filtered(lambda i: i.state == 'posted')
                if paid_invoices:
                    # Find payments linked to these invoices
                    payments = paid_invoices._get_reconciled_payments()
                    if payments:
                        journal = payments[0].journal_id
                        if journal.type == 'cash':
                            record.full_package_payment_method = 'cash'
                        elif journal.type == 'bank':
                            record.full_package_payment_method = 'bank'
                        else:
                            record.full_package_payment_method = 'others'
                    else:
                        # Fallback if no payments found (e.g. paid by credit note or zero dollar)
                        # Could try invoice journal but that's usually 'sale'
                        record.full_package_payment_method = 'others'
                else:
                    record.full_package_payment_method = False
            else:
                record.full_package_payment_method = False
    
    @api.depends('booking_fee', 'final_price')
    def _compute_booking_amount(self):
        """Compute the booking amount - this is the amount paid upfront"""
        for record in self:
            record.booking_amount = record.booking_fee
    
    @api.depends('final_price', 'booking_fee', 'booking_fee_paid', 'session_payment_ids.paid_status', 'session_payment_ids.final_price', 'sale_order_id.invoice_ids.payment_state', 'sale_order_id.invoice_ids.amount_residual')
    def _compute_remaining_amount(self):
        """Compute remaining amount to be paid"""
        for record in self:
            if record.sale_order_id:
                # Use Sales Order Accounting
                total_invoiced = sum(inv.amount_total for inv in record.sale_order_id.invoice_ids if inv.state == 'posted')
                total_residual = sum(inv.amount_residual for inv in record.sale_order_id.invoice_ids if inv.state == 'posted')
                total_paid = total_invoiced - total_residual
                
                # If no invoices yet, paid is 0. 
                # (Assuming no direct payments on SO without invoices)
                
                record.remaining_amount = max(0, record.final_price - total_paid)
                record.total_paid_amount = total_paid # Update this field too if it exists
            else:
                # Legacy / Manual Mode
                total_paid = 0.0
                if record.booking_fee_paid:
                    total_paid += record.booking_fee
                paid_sessions = record.session_payment_ids.filtered('paid_status')
                total_paid += sum(paid_sessions.mapped('final_price'))
                record.remaining_amount = max(0, record.final_price - total_paid)
                record.total_paid_amount = total_paid
    
    @api.depends('service_package_id.standard_price', 'service_package_id.total_cost_price', 'custom_sessions', 'is_flexible', 'sessions_included', 'total_graft_cost', 'is_hair_transplant_booking')
    def _compute_total_cost_booking(self):
        """Compute total cost price for booking, considering flexible sessions and hair transplant grafts"""
        for record in self:
            if record.is_hair_transplant_booking and record.total_graft_cost > 0:
                # For hair transplant bookings, use graft-based cost
                record.total_cost_price = record.total_graft_cost
            elif record.is_flexible and record.custom_sessions:
                # For flexible services with custom sessions: multiply standard_price by custom_sessions
                record.total_cost_price = record.service_package_id.standard_price * record.custom_sessions
            else:
                # Use the service package's total cost price
                record.total_cost_price = record.service_package_id.total_cost_price
    
    @api.depends('final_price', 'total_cost_price')
    def _compute_profit_analysis(self):
        """Compute profit amount and margin percentage"""
        for record in self:
            if record.total_cost_price > 0 and record.final_price > 0:
                record.profit_amount = record.final_price - record.total_cost_price
                # Profit margin = (profit / selling price) * 100
                record.profit_margin = (record.profit_amount / record.final_price) * 100
            else:
                record.profit_amount = 0
                record.profit_margin = 0
    
    @api.depends('original_price', 'final_price', 'total_discount_amount')
    def _compute_discount_percentage(self):
        """Compute discount percentage for receipts"""
        for record in self:
            if record.original_price > 0 and record.total_discount_amount > 0:
                record.discount_percentage = (record.total_discount_amount / record.original_price) * 100
            else:
                record.discount_percentage = 0
    
    @api.depends('discount_amount', 'manual_discount_amount')
    def _compute_total_discount(self):
        """Compute total discount from all sources"""
        for record in self:
            record.total_discount_amount = record.discount_amount + record.manual_discount_amount
    
    @api.depends('booking_payment_ids')
    def _compute_booking_payment_count(self):
        """Compute the count of booking payment records"""
        for record in self:
            record.booking_payment_count = len(record.booking_payment_ids)
    
    @api.constrains('final_price', 'service_package_id', 'manual_discount_amount', 'custom_sessions', 'manual_discount_per_graft', 'total_grafts')
    def _check_minimum_selling_price(self):
        """Validate that final price is not below minimum selling price"""
        for record in self:
            if record.is_hair_transplant_booking:
                # For hair transplant bookings, validate both types of discounts
                minimum_per_graft = record.service_package_id.minimum_selling_price_per_graft
                
                if minimum_per_graft > 0 and record.total_grafts > 0:
                    # Calculate minimum total price based on per-graft minimum
                    minimum_total_price = minimum_per_graft * record.total_grafts
                    
                    # Check final price against total minimum
                    if record.final_price < minimum_total_price:
                        # For hair transplant, check if it's manual discount or referral discount causing issue
                        if record.manual_discount_per_graft > 0:
                            # Manual per-graft discount validation
                            actual_selling_per_graft = record.actual_selling_price_per_graft - record.manual_discount_per_graft
                            if actual_selling_per_graft < minimum_per_graft:
                                max_discount_per_graft = record.actual_selling_price_per_graft - minimum_per_graft
                                
                                raise ValidationError(
                                    f"🚫 HAIR TRANSPLANT GRAFT DISCOUNT EXCEEDS MINIMUM!\n\n"
                                    f"Service: {record.service_package_id.name}\n"
                                    f"Total Grafts: {record.total_grafts}\n\n"
                                    f"Base Price per Graft: ৳{record.actual_selling_price_per_graft:.2f}\n"
                                    f"Manual Discount per Graft: ৳{record.manual_discount_per_graft:.2f}\n"
                                    f"Final Price per Graft: ৳{actual_selling_per_graft:.2f}\n\n"
                                    f"Minimum Allowed per Graft: ৳{minimum_per_graft:.2f}\n"
                                    f"Maximum Discount per Graft: ৳{max_discount_per_graft:.2f}\n\n"
                                    f"⚠️ Please reduce the per-graft discount or get management authorization."
                                )
                        else:
                            # Referral/discount code validation for hair transplant (applies to total)
                            base_price = record.total_package_price + record.discount_amount + record.manual_discount_amount
                            max_discount_allowed = base_price - minimum_total_price
                            current_referral_discount = record.discount_amount
                            
                            raise ValidationError(
                                f"🚫 HAIR TRANSPLANT REFERRAL DISCOUNT EXCEEDS MINIMUM!\n\n"
                                f"Service: {record.service_package_id.name}\n"
                                f"Total Grafts: {record.total_grafts}\n\n"
                                f"Base Session Price: ৳{base_price:.2f}\n"
                                f"Referral/Code Discount: ৳{current_referral_discount:.2f}\n"
                                f"Final Session Price: ৳{record.final_price:.2f}\n\n"
                                f"Minimum Required (৳{minimum_per_graft:.2f}/graft): ৳{minimum_total_price:.2f}\n"
                                f"Maximum Session Discount: ৳{max_discount_allowed:.2f}\n\n"
                                f"⚠️ Please use a smaller referral discount or get management authorization."
                            )
            else:
                # For regular bookings, use existing validation logic
                if record.is_flexible and record.custom_sessions:
                    minimum_price = record.service_package_id.minimum_selling_price * record.custom_sessions
                else:
                    minimum_price = record.service_package_id.minimum_selling_price
                
                if minimum_price > 0:
                    if record.final_price < minimum_price:
                        # Calculate what discount would be acceptable
                        base_price = record.service_package_id.selling_price or record.total_package_price
                        max_discount_allowed = base_price - minimum_price
                        current_total_discount = record.discount_amount + record.manual_discount_amount
                        
                        raise ValidationError(
                            f"🚫 DISCOUNT EXCEEDS MINIMUM SELLING PRICE!\n\n"
                            f"Service: {record.service_package_id.name}\n"
                            f"Base Price: ৳{base_price:.2f}\n"
                            f"Code/Referral Discount: ৳{record.discount_amount:.2f}\n"
                            f"Manual Discount: ৳{record.manual_discount_amount:.2f}\n"
                            f"Total Discount: ৳{current_total_discount:.2f}\n\n"
                            f"Final Price: ৳{record.final_price:.2f}\n"
                            f"Minimum Allowed: ৳{minimum_price:.2f}\n\n"
                            f"Maximum Total Discount Allowed: ৳{max_discount_allowed:.2f}\n\n"
                            f"⚠️ Please reduce the manual discount or get management authorization."
                        )
    
    
    def action_apply_manual_discount(self):
        """Open manual discount wizard"""
        return {
            'name': 'Apply Manual Discount',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'res_id': self.id,
            'view_mode': 'form',
            'view_id': self.env.ref('hospital_management_system.view_service_booking_manual_discount').id,
            'target': 'new',
            'context': {
                'manual_discount_mode': True,
                'default_manual_discount_given_by': self.env.user.employee_id.id if self.env.user.employee_id else False,
            },
            'flags': {'form': {'action_buttons': True}}
        }

    def action_view_booking_details(self):
        """Open detailed view of booking for manual discount audit"""
        return {
            'name': f'Booking Details - {self.name}',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'res_id': self.id,
            'view_mode': 'form',
            'view_id': self.env.ref('hospital_management_system.view_manual_discount_detail_form').id,
            'target': 'new',
            'flags': {'form': {'action_buttons': False}}
        }
    
    def action_confirm_manual_discount(self):
        """Confirm the manual discount application"""
        if not self.manual_discount_amount:
            raise UserError("Please enter a manual discount amount.")
        
        if not self.manual_discount_reason:
            raise UserError("Please provide a reason for the manual discount.")
            
        if not self.manual_discount_authorized_by:
            raise UserError("Please select who authorized this discount.")
            
        # Set the discount application details
        self.manual_discount_date = fields.Datetime.now()
        if not self.manual_discount_given_by:
            self.manual_discount_given_by = self.env.user.employee_id.id if self.env.user.employee_id else False
        
        # Update discount type
        if self.discount_amount > 0 and self.manual_discount_amount > 0:
            self.discount_type = 'combined'
        elif self.manual_discount_amount > 0:
            self.discount_type = 'manual'
        
        # Regenerate session payments to reflect new discount
        self._update_session_payments_after_discount()
        
        return {'type': 'ir.actions.act_window_close'}

    def action_confirm(self):
        """Confirm the booking"""
        # Apply discount/referral codes permanently
        if self.discount_code_id:
            discount_amount = self.discount_code_id.apply_discount(self)
            # Create usage history
            self.env['hospital.discount.usage.history'].create({
                'code_id': self.discount_code_id.id,
                'booking_id': self.id,
                'original_amount': self.original_price,
                'discount_amount': discount_amount,
                'final_amount': self.final_price
            })
        
        elif self.referral_code_id:
            discount_amount, reward_amount = self.referral_code_id.apply_referral(self)
            self.discount_amount = discount_amount
            self.referrer_reward_amount = reward_amount
        
        self.manual_state = 'confirmed'
        self.sessions_completed = 0
    
    def action_complete_session(self):
        """Complete the next session"""
        if self.sessions_completed < self.sessions_included:
            self.sessions_completed += 1
            # State will be automatically computed based on sessions_completed

    def complete_next_sessions(self, count):
        """Complete the next N scheduled sessions"""
        # Get scheduled sessions
        sessions = self.session_payment_ids.filtered(
            lambda s: s.session_status not in ['completed', 'cancelled']
        ).sorted('session_number')
        
        to_complete = sessions[:int(count)]
        for session in to_complete:
            # We call the session's complete method which handles status and booking update
            # We rely on session.action_complete_session() to handle validation/checks
            # If session is unpaid, this might raise UserError, which is acceptable (blocks delivery)
            # unless we want to allow delivery without payment?
            # User requirement implies delivery DRIVES completion. 
            # If payment is strictly required, validation fails.
            session.action_complete_session(trigger_delivery=False)

    
    def action_undo_session(self):
        """Undo the last completed session"""
        if self.sessions_completed > 0:
            self.sessions_completed -= 1
    
    def action_complete_all(self):
        """Mark all sessions as completed"""
        self.manual_state = 'completed'
        self.sessions_completed = self.sessions_included
    
    def action_cancel(self):
        """Cancel the booking"""
        self.manual_state = 'cancelled'
    
    def action_reset_to_draft(self):
        """Reset to draft state"""
        self.manual_state = 'draft'
        self.sessions_completed = 0
    
    def action_pay_booking_fee(self):
        """Redirect to linked Sale Order for payment"""
        self.ensure_one()
        
        if self.sale_order_id:
            # Redirect to the linked Sale Order
            return {
                'name': self.sale_order_id.name,
                'type': 'ir.actions.act_window',
                'res_model': 'sale.order',
                'res_id': self.sale_order_id.id,
                'view_mode': 'form',
                'target': 'current',
            }
        
        # Fallback to internal payment tracking if no SO (Legacy)
        self.booking_fee_paid = True
        self._update_session_payments_for_booking_fee()
    
    def action_reschedule_sessions(self):
        """Reschedule all future sessions based on last session date"""
        from datetime import datetime, timedelta
        
        # Find the last completed session
        completed_sessions = self.session_payment_ids.filtered(
            lambda s: s.session_status == 'completed'
        ).sorted('session_number')
        
        if not completed_sessions:
            # No completed sessions, use booking date
            last_date = self.booking_date or datetime.now()
            start_session = 1
        else:
            # Use last completed session's scheduled date (not completion time)
            last_session = completed_sessions[-1]
            last_date = last_session.session_date  # This is the scheduled date, not completion time
            start_session = last_session.session_number + 1
        
        # Reschedule all future sessions
        future_sessions = self.session_payment_ids.filtered(
            lambda s: s.session_number >= start_session and s.session_status not in ['completed', 'cancelled']
        ).sorted('session_number')
        
        for i, session in enumerate(future_sessions):
            # Calculate new date based on last session's scheduled date + interval
            new_date = last_date + timedelta(days=self.session_interval_days * (i + 1))
            session.session_date = new_date
            if session.session_status not in ['completed', 'cancelled']:
                session.session_status = 'scheduled'
    
    def action_update_session_date(self):
        """Update session date manually"""
        # This can be called from the form view to update session date
        # The user can change the session_date field and call this to reschedule future sessions
        if self.session_status == 'completed':
            # If this session is completed, reschedule all future sessions based on this date
            booking = self.booking_id
            future_sessions = booking.session_payment_ids.filtered(
                lambda s: s.session_number > self.session_number and s.session_status not in ['completed', 'cancelled']
            ).sorted('session_number')
            
            for i, session in enumerate(future_sessions):
                new_date = self.session_date + timedelta(days=booking.session_interval_days * (i + 1))
                session.session_date = new_date
    
    def _update_session_payments_for_booking_fee(self):
        """Update first session payment when booking fee status changes"""
        if self.session_payment_ids:
            first_session = self.session_payment_ids.filtered(lambda s: s.session_number == 1)
            if first_session:
                if self.booking_fee_paid:
                    # Deduct booking fee from first session
                    new_final_price = max(0, self.price_per_session - self.booking_fee)
                else:
                    # Restore original price
                    new_final_price = self.price_per_session
                
                first_session.write({
                    'final_price': new_final_price
                })
    
    @api.onchange('booking_fee_paid')
    def _onchange_booking_fee_paid(self):
        """Update session payments when booking fee status changes"""
        if self.session_payment_ids:
            self._update_session_payments_for_booking_fee()
    
    def _update_session_payments_after_discount(self):
        """Update session payments after discount is applied - smart regeneration"""
        if not self.session_payment_ids:
            # No sessions exist, create them
            self.action_create_session_payments()
            return
        
        # Check if any sessions are already paid
        paid_sessions = self.session_payment_ids.filtered('paid_status')
        
        if paid_sessions:
            # Some sessions are paid - we need to be careful
            # Only regenerate unpaid sessions and adjust pricing
            unpaid_sessions = self.session_payment_ids.filtered(lambda s: not s.paid_status)
            
            if unpaid_sessions:
                # Calculate new pricing for unpaid sessions
                remaining_sessions_count = len(unpaid_sessions)
                paid_amount = sum(paid_sessions.mapped('final_price'))
                
                # Total amount remaining after discount
                total_remaining = self.final_price - paid_amount
                
                if remaining_sessions_count > 0:
                    # Update unpaid session prices proportionally
                    new_price_per_session = total_remaining / remaining_sessions_count
                    
                    for session in unpaid_sessions:
                        session.final_price = new_price_per_session
                        session.session_price = new_price_per_session
        else:
            # No sessions are paid yet - safe to regenerate all
            self.action_create_session_payments()
    
    def action_create_session_payments(self):
        """Create session payment lines for all sessions"""
        self.session_payment_ids.unlink()  # Clear existing
        
        # Calculate session dates based on interval
        from datetime import datetime, timedelta
        base_date = self.booking_date or datetime.now()
        
        # Use the final price (which includes discount) to calculate per-session pricing
        # This ensures discount is properly applied after regeneration
        if self.final_price > 0:
            # Use the final price which already has discount applied
            total_price_after_discount = self.final_price
        else:
            # Fallback to computed final price
            if self.service_package_id.selling_price:
                total_price_after_discount = self.service_package_id.selling_price - self.discount_amount
            else:
                total_price_after_discount = self.total_package_price - self.discount_amount
        
        # Calculate price per session from discounted total
        price_per_session_calculated = total_price_after_discount / self.sessions_included if self.sessions_included > 0 else 0
        
        for session_num in range(1, self.sessions_included + 1):
            # Calculate session date (first session on booking date, then add intervals)
            if session_num == 1:
                session_date = base_date
            else:
                days_to_add = (session_num - 1) * self.session_interval_days
                session_date = base_date + timedelta(days=days_to_add)
            
            # For first session, deduct booking fee if paid
            final_price = price_per_session_calculated
            if session_num == 1 and self.booking_fee_paid:
                final_price = max(0, price_per_session_calculated - self.booking_fee)
            
            self.env['hospital.service.session.payment'].create({
                'booking_id': self.id,
                'session_number': session_num,
                'session_date': session_date,
                'session_price': price_per_session_calculated,  # Use calculated price with discount
                'final_price': final_price,
                'paid_status': False,  # Individual sessions start as unpaid
                'provider_id': self.service_provider_id.id if self.service_provider_id else False,  # Inherit provider
            })
    
    def action_pay_full_package(self):
        """Pay for the entire package - mark all sessions as paid"""
        if not self.session_payment_ids:
            raise UserError("No session payments found. Please create session payments first.")
        
        # Use the full package payment method
        payment_method = self.full_package_payment_method or 'cash'
        
        # Mark all sessions as paid with current datetime
        from datetime import datetime
        current_time = datetime.now()
        
        # Use context to prevent duplicate reward distribution in write() method
        context = self.env.context.copy()
        context['full_package_payment'] = True
        
        for session in self.session_payment_ids.with_context(context):
            session.write({
                'paid_status': True,
                'payment_date': current_time,
                'payment_method': payment_method
            })
        
        # Auto-confirm booking when package is paid
        if self.manual_state == 'draft':
            self.manual_state = 'confirmed'
        
        # Process discount code usage if this is a discount booking
        if self.discount_code_id:
            self.discount_code_id.process_discount_payment(self, 'full_package')
        
        # Create booking payment tracking record for full package payment
        remaining_amount = self.final_price - (self.booking_fee if self.booking_fee_paid else 0)
        self._create_booking_payment_tracking('full', remaining_amount, payment_method, '', 'Full package payment')
        
        # Distribute referrer reward ONLY ONCE for full package payment
        self._distribute_referrer_reward_on_payment('full_package')
        
        # Return action to reload the form
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
        }
    
    def action_pay_booking_fee(self):
        """Pay the booking fee and enable receipt download"""
        if self.booking_fee <= 0:
            raise UserError("No booking fee to pay!")
        
        # Mark booking fee as paid
        self.booking_fee_paid = True
        
        # Auto-confirm booking when booking fee is paid
        if self.manual_state == 'draft':
            self.manual_state = 'confirmed'
        
        # Create booking payment tracking record
        self._create_booking_payment_tracking('booking_fee', self.booking_fee, self.booking_payment_method)
        
        # Auto-generate sessions when booking fee is paid
        self.action_create_session_payments()
        
        # Update session payments to reflect booking fee deduction
        if self.session_payment_ids:
            self._update_session_payments_for_booking_fee()
        
        # Return action to reload the form with success message
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'booking_fee_paid': True,
                'show_receipt_download': True
            }
        }
    
    def action_print_booking_receipt(self):
        """Print/Download booking receipt PDF showing booking amount and remaining amount"""
        if not self.booking_fee_paid:
            raise UserError("Booking fee must be paid before generating receipt!")

        # Dynamic template selection based on service category
        if self.is_hair_transplant_booking:
            # Use specialized hair transplant receipt template
            return self.env.ref('hospital_management_system.action_report_hair_transplant_booking_receipt').report_action(self)
        else:
            # Use standard booking receipt template
            return self.env.ref('hospital_management_system.action_report_booking_receipt').report_action(self)

    
    def action_view_booking_payments(self):
        """View booking payment records for this service booking"""
        action = self.env.ref('hospital_management_system.action_booking_payment').read()[0]
        action['domain'] = [('booking_id', '=', self.id)]
        action['context'] = {
            'default_booking_id': self.id,
            'search_default_booking_id': self.id,
        }
        action['target'] = 'current'
        return action
    
    def action_cancel_booking_fee(self):
        """Cancel booking fee payment - only if no session payments made"""
        # Check if any session payments have been made
        paid_sessions = self.session_payment_ids.filtered('paid_status')
        if paid_sessions:
            raise UserError(
                f"Cannot cancel booking fee payment! "
                f"{len(paid_sessions)} session payment(s) have already been made. "
                f"You must first refund the session payments before cancelling the booking fee."
            )
        
        # Mark booking fee as not paid
        self.booking_fee_paid = False
        
        # Reset booking to draft if it was confirmed
        if self.manual_state == 'confirmed':
            self.manual_state = 'draft'
        
        # Delete the booking payment record
        booking_payments = self.env['hospital.booking.payment'].search([
            ('booking_id', '=', self.id),
            ('payment_type', '=', 'booking_fee')
        ])
        booking_payments.unlink()
        
        # Delete all session payment records (they'll be regenerated if booking fee is paid again)
        self.session_payment_ids.unlink()
        
        # Return success message with form reload
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'res_id': self.id,
            'view_mode': 'form',
            'view_type': 'form',
            'target': 'current',
            'context': {
                'form_view_initial_mode': 'edit',
                'show_notification': {
                    'title': 'Booking Fee Cancelled',
                    'message': 'Booking fee payment has been cancelled and sessions have been removed.',
                    'type': 'success'
                }
            }
        }
    
    def create_service_provider(self, provider_name):
        """Create a new service provider contact with Provider tag"""
        # First, ensure the Provider category exists
        provider_category = self.env['res.partner.category'].search([('name', '=', 'Provider')], limit=1)
        if not provider_category:
            provider_category = self.env['res.partner.category'].create({
                'name': 'Provider',
                'color': 5,  # Blue color
            })
        
        # Create the service provider contact
        provider = self.env['res.partner'].create({
            'name': provider_name,
            'is_company': False,
            'category_id': [(6, 0, [provider_category.id])],
            'supplier_rank': 1,  # Mark as vendor
        })
        
        return provider

    def action_print_package_receipt(self):
        """Print package payment receipt - uses dynamic template selection"""
        if not self.session_payment_ids:
            raise UserError("No session payments found. Please create session payments first by clicking 'Regenerate Sessions'.")

        # Filter for paid sessions only, or all if none are paid
        paid_sessions = self.session_payment_ids.filtered('paid_status')
        sessions_to_print = paid_sessions if paid_sessions else self.session_payment_ids

        if not sessions_to_print:
            raise UserError("No sessions found to print receipt.")

        # Dynamic template selection based on service category
        if self.is_hair_transplant_booking:
            # Use specialized hair transplant service package receipt template
            return self.env.ref('hospital_management_system.action_report_hair_transplant_service_package_receipt').report_action(self)
        else:
            # Use standard service package receipt template
            return self.env.ref('hospital_management_system.action_report_service_package_receipt').report_action(self)
    
    def write(self, vals):
        """Override write to handle booking fee changes and auto-confirmation"""
        result = super().write(vals)
        
        # If booking fee paid status is changed to True
        if vals.get('booking_fee_paid'):
            for record in self:
                if record.booking_fee > 0:
                    # Auto-confirm booking when booking fee is paid via toggle
                    if record.manual_state == 'draft':
                        record.manual_state = 'confirmed'
                
                # Update session payments to reflect booking fee deduction
                record._update_session_payments_for_booking_fee()
        
        # If booking fee paid status is changed (any change), update session payments
        elif 'booking_fee_paid' in vals:
            for record in self:
                record._update_session_payments_for_booking_fee()
        
        return result
    
    def _create_booking_payment_tracking(self, payment_type, amount, payment_method='cash', reference_number='', notes=''):
        """Create booking payment tracking record for accounting"""
        self.env['hospital.booking.payment'].create({
            'booking_id': self.id,
            'payment_type': payment_type,
            'amount': amount,
            'payment_method': payment_method,
            'reference_number': reference_number,
            'notes': notes or f'Booking fee payment for {self.service_name}',
            'status': 'confirmed'
        })
    
    def _distribute_referrer_reward_on_payment(self, payment_type='session', session_payment=None):
        """Distribute reward to referrer when customer makes payment"""
        if not self.referral_code_id:
            return
        
        referral_code = self.referral_code_id
        
        # Simple reward calculation - use referrer_reward_value from referral code
        if payment_type == 'full_package':
            # Full package payment - give full reward
            if referral_code.referrer_reward_type == 'fixed':
                reward_amount = referral_code.referrer_reward_value
            else:  # percentage
                reward_amount = (self.final_price * referral_code.referrer_reward_value) / 100
            payment_description = f"Full package payment for booking {self.name}"
            booking_amount = self.final_price
        else:
            # Session payment - give proportional reward
            if not session_payment:
                return
            
            if referral_code.referrer_reward_type == 'fixed':
                # Divide fixed reward by number of sessions
                reward_amount = referral_code.referrer_reward_value / self.sessions_included
            else:  # percentage
                # Apply percentage to session payment
                reward_amount = (session_payment.final_price * referral_code.referrer_reward_value) / 100
            
            payment_description = f"Session {session_payment.session_number} payment for booking {self.name}"
            booking_amount = session_payment.final_price
        
        if reward_amount <= 0:
            return
        
        # Add reward to referrer's balance - use write() to ensure database update
        referral_code.write({
            'available_balance': referral_code.available_balance + reward_amount,
            'total_earned': referral_code.total_earned + reward_amount
        })
        
        # Commit the transaction to ensure the balance is saved
        self.env.cr.commit()
        
        # Create reward history record
        self.env['hospital.referral.reward.history'].create({
            'referral_id': referral_code.id,
            'booking_id': self.id,
            'booking_amount': booking_amount,
            'customer_discount': self.discount_amount,
            'referrer_reward': reward_amount,
            'status': 'paid',  # Set to paid since we're actually distributing the reward
            'payment_type': payment_type,
            'session_payment_id': session_payment.id if session_payment else False,
            'description': payment_description
        })
        
        # Send notification to referrer (optional)
        self._notify_referrer_reward(referral_code, reward_amount, payment_type)
    
    def _notify_referrer_reward(self, referral_code, reward_amount, payment_type):
        """Send notification to system about referrer reward"""
        payment_desc = "full package" if payment_type == 'full_package' else "session"
        
        # Log the reward distribution for admin tracking
        # You can implement email notification, SMS, or system notification here
        import logging
        _logger = logging.getLogger(__name__)
        _logger.info(f'Referrer reward distributed: ৳{reward_amount:.2f} to {referral_code.referrer_name} for {payment_desc} payment by {self.patient_name}')
    
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('hospital.service.booking') or 'AVNSRV-001'
        
        bookings = super().create(vals_list)
        
        for booking in bookings:
            # Auto-create session payment lines
            booking.action_create_session_payments()
            
            # Log service booking activity
            self.env['hospital.user.activity.log'].log_activity(
                user_id=self.env.user.id,
                activity_type='service_booking',
                patient_id=booking.patient_id.id,
                service_booking_id=booking.id,
                amount=booking.final_price or 0.0,
                description=f"Service booking created: {booking.service_name} for {booking.patient_name}"
            )
        
        return bookings


class ServiceSessionPayment(models.Model):
    _name = 'hospital.service.session.payment'
    _description = 'Service Session Payment'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'booking_id, session_number'

    # Basic Information
    name = fields.Char(string="Payment Reference", readonly=True, copy=False, default='New')
    booking_id = fields.Many2one('hospital.service.booking', string="Service Booking", required=True, ondelete='cascade', tracking=True)
    patient_id = fields.Many2one(related='booking_id.patient_id', string="Customer", readonly=True)
    patient_mobile = fields.Char(related='booking_id.patient_mobile', string="Mobile", readonly=True)
    service_name = fields.Char(related='booking_id.service_name', string="Service", readonly=True)
    
    # Session Information
    session_number = fields.Integer(string="Session Number", required=True, tracking=True)
    session_date = fields.Datetime(string="Session Date", tracking=True)
    completed_date = fields.Datetime(string="Completed Date", readonly=True, tracking=True)
    
    # Related booking amounts for display
    booking_total_amount = fields.Float(related='booking_id.final_price', string="Total Booking Amount", readonly=True)
    booking_paid_amount = fields.Float(related='booking_id.booking_amount', string="Booking Fee Paid", readonly=True)
    booking_remaining_amount = fields.Float(related='booking_id.remaining_amount', string="Remaining to Pay", readonly=True)
    
    # Service Provider & Sales Information
    provider_id = fields.Many2one(
        'res.partner', 
        string="Service Provider",
        domain="['&', ('is_company', '=', False), ('category_id.name', 'ilike', 'provider')]",
        help="Select the provider who will deliver this session",
        tracking=True
    )
    sales_representative_id = fields.Many2one(related='booking_id.sales_representative_id', 
                                            string="Sales Representative", readonly=True)
    
    # Pricing
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id)
    session_price = fields.Float(string="Base Session Price", required=True, tracking=True)
    discount_amount = fields.Float(string="Discount Amount", default=0.0, tracking=True)
    final_price = fields.Float(string="Final Price", required=True, tracking=True)
    
    # Payment Status
    paid_status = fields.Boolean(string="Paid", compute='_compute_paid_status', store=True, tracking=True)
    payment_date = fields.Datetime(string="Payment Date", tracking=True)
    payment_method = fields.Selection([
        ('cash', 'Cash'),
        ('bank', 'Bank Transfer'),
        ('card', 'Card Payment'),
        ('bkash', 'bKash'),
        ('nagad', 'Nagad'),
        ('upay', 'Upay'),
        ('rocket', 'Rocket'),
        ('online', 'Online Payment'),
        ('package_payment', 'Full Package Payment'),
        ('others', 'Others')
    ], string="Payment Method", tracking=True)
    
    # Session Status
    session_status = fields.Selection([
        ('scheduled', 'Scheduled'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
        ('no_show', 'No Show')
    ], string="Session Status", default='scheduled', tracking=True)
    
    # Session Details
    session_notes = fields.Text(string="Session Notes", tracking=True)
    next_session_date = fields.Datetime(string="Next Session Date", tracking=True)
    
    # SMS Tracking Fields - To prevent duplicate SMS sending
    reminder_sms_sent = fields.Boolean(string="Reminder SMS Sent", default=False, tracking=True)
    reminder_sms_sent_date = fields.Datetime(string="Reminder SMS Sent Date", readonly=True)
    missed_sms_sent = fields.Boolean(string="Missed Session SMS Sent", default=False, tracking=True)
    missed_sms_sent_date = fields.Datetime(string="Missed SMS Sent Date", readonly=True)
    
    
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                booking = self.env['hospital.service.booking'].browse(vals.get('booking_id'))
                session_num = vals.get('session_number', 1)
                vals['name'] = f"{booking.name}-S{session_num:02d}"
        
        session_payments = super().create(vals_list)
        
        for session_payment in session_payments:
            # Log session payment creation if it's a paid session
            if session_payment.final_price > 0:
                self.env['hospital.user.activity.log'].log_activity(
                    user_id=self.env.user.id,
                    activity_type='session_payment',
                    patient_id=session_payment.patient_id.id,
                    session_payment_id=session_payment.id,
                    amount=session_payment.final_price,
                    description=f"Session payment created: Session {session_payment.session_number} for {session_payment.patient_id.name}"
                )
        
        return session_payments
    
    def write(self, vals):
        """Override write to handle auto-confirmation when payment status changes"""
        # Store old values for comparison
        old_paid_status = {record.id: record.paid_status for record in self}
        
        result = super().write(vals)
        
        # Handle payment status changes
        if 'paid_status' in vals:
            # Check if this is part of a full package payment (to avoid duplicate rewards)
            is_full_package_payment = self.env.context.get('full_package_payment', False)
            # Check if this is payment cancellation (to avoid unnecessary operations)
            is_payment_cancellation = self.env.context.get('payment_cancellation', False)
            
            for record in self:
                old_status = old_paid_status.get(record.id, False)
                new_status = record.paid_status
                
                # If payment status is changed to True (payment made)
                if new_status and not old_status:
                    # Auto-confirm booking when any session payment is made
                    if record.booking_id.manual_state == 'draft':
                        record.booking_id.manual_state = 'confirmed'
                    
                    # Set payment date if not already set
                    if not record.payment_date:
                        record.payment_date = fields.Datetime.now()
                    
                    # Only distribute referrer reward for individual session payments, not full package payments
                    if not is_full_package_payment:
                        record.booking_id._distribute_referrer_reward_on_payment('session', record)
                    
                    # Send SMS notification for session payment - but NOT during full package payment
                    if not is_full_package_payment:
                        try:
                            record._send_session_payment_sms()
                        except Exception as e:
                            import logging
                            _logger = logging.getLogger(__name__)
                            _logger.error(f"Failed to send SMS for session payment {record.name}: {str(e)}")
                
                # If payment status is changed to False (payment cancelled/removed)
                elif not new_status and old_status:
                    # Clear payment date when payment is cancelled (unless it's explicit payment cancellation)
                    if not is_payment_cancellation:
                        record.payment_date = False
                        record.payment_method = False
                    # Force recalculation of booking totals
                    record.booking_id.invalidate_recordset(['total_paid_amount', 'remaining_amount', 'sessions_unpaid'])
        
        return result
    
    def _send_session_payment_sms(self):
        """Send SMS notification for session payment"""
        if not self.patient_mobile or self.patient_mobile in ['', '00000000000']:
            return
        
        # Get SMS service
        sms_service = self.env['hospital.mutho.sms'].search([('is_active', '=', True)], limit=1)
        if not sms_service:
            return
        
        # Get SMS template for session payment
        sms_template = self.env['hospital.sms.template'].search([
            ('template_type', '=', 'session_payment'),
            ('is_active', '=', True)
        ], limit=1)
        
        if not sms_template:
            return
        
        # Prepare message variables
        variables = self._get_session_sms_variables()
        
        # Replace variables in template
        message = sms_template.message_template
        for var, value in variables.items():
            message = message.replace(f'{{{var}}}', str(value))
        
        # Send SMS
        sms_service.send_sms(
            mobile_number=self.patient_mobile,
            message_body=message
        )
    
    def _get_session_sms_variables(self):
        """Get variables for session payment SMS template"""
        booking = self.booking_id
        
        # Format dates  
        payment_date = self.payment_date.strftime('%d %b %Y, %I:%M %p') if self.payment_date else ''
        
        # Calculate session payment amount (per session price)
        session_amount = booking.price_per_session if hasattr(booking, 'price_per_session') else booking.final_price / booking.sessions_included if booking.sessions_included else 0
        
        return {
            'patient_name': self.patient_id.name or '',
            'service_name': self.service_name or '',
            'booking_reference': booking.name or '',
            'payment_amount': f"{session_amount:,.0f}",
            'sessions_remaining': str(booking.sessions_unpaid),  # Use unpaid sessions for payment context
            'remaining_amount': f"{booking.remaining_amount:,.0f}",
            'payment_date': payment_date,
            'company_name': self.env.company.name or 'Hospital',
            'hospital_name': self.env.company.name or 'Hospital',
            'hospital_phone': self.env.company.phone or ''
        }
    
    def action_pay_session(self):
        """Open payment form to collect payment method and mark session as paid"""
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.session.payment',
            'res_id': self.id,
            'view_mode': 'form',
            'view_type': 'form',
            'target': 'new',
            'context': {
                'default_paid_status': True,
                'default_payment_date': fields.Datetime.now(),
                'form_view_initial_mode': 'edit',
                'payment_mode': True,
            },
            'flags': {'form': {'action_buttons': True, 'options': {'mode': 'edit'}}}
        }
    
    def confirm_payment(self):
        """Confirm payment after payment method is selected"""
        if not self.payment_method:
            raise UserError("Please select a payment method before confirming payment.")
        
        self.write({
            'paid_status': True,
            'payment_date': fields.Datetime.now()
        })
        
        # Auto-confirm booking when first payment is made
        if self.booking_id.manual_state == 'draft':
            self.booking_id.manual_state = 'confirmed'
        
        # Process discount code usage for session payment if applicable (only once per booking)
        if self.booking_id.discount_code_id and self.session_number == 1:
            # Process discount usage on first session payment
            self.booking_id.discount_code_id.process_discount_payment(self.booking_id, 'session')
        
        # Note: Reward distribution is handled by the write() method, no need to call it here again
        
        return {'type': 'ir.actions.act_window_close'}
    
    def action_complete_session(self, trigger_delivery=True):
        """Mark session as completed (only if paid)"""
        if not self.paid_status:
            raise UserError("Session must be paid before it can be completed.")

        # Attempt to validate related delivery (only if triggered explicitly, not from bulk flow)
        if trigger_delivery and self.booking_id.sale_order_id:
            pickings = self.booking_id.sale_order_id.picking_ids.filtered(
                lambda p: p.state not in ['done', 'cancel']
            )
            if pickings:
                picking = pickings[0]
                
                # Check availability if not assigned
                if picking.state not in ['assigned', 'done']:
                    try:
                        picking.action_assign()
                    except Exception:
                        pass # Continue to validation attempt which handles errors or open picking
                
                # If still not ready, or force validation
                if picking.state != 'done':
                    try:
                        # Attempt validation
                        # This might trigger wizards (e.g. Backorder, Immediate Transfer)
                        # We try to handle Immediate Transfer automatically if possible, 
                        # but safe fallback is opening the view.
                        
                        # Note: In Odoo 16+, button_validate returns action dict for wizards
                        res = picking.button_validate()
                        
                        if isinstance(res, dict):
                            # Wizard returned (e.g. Immediate Transfer or Backorder)
                            # User requested to "open WH/OUT..." if not possible to validate automatically
                            return self._open_picking(picking)
                            
                    except Exception as e:
                        # If any error occurs (e.g. Not enough stock), open the picking
                        return self._open_picking(picking)
                
                # Double check state
                if picking.state != 'done':
                     return self._open_picking(picking)

        # If we reach here, either no delivery, or delivery is done
        self._mark_as_completed()

    def _open_picking(self, picking):
        """Helper to open a picking form view"""
        # Link the session to the picking for auto-completion
        # We write to the picking directly so it persists even if wizards (backorders) are triggered
        picking.write({'hospital_session_auto_complete_id': self.id})
        
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'res_id': picking.id,
            'view_mode': 'form',
            'target': 'current',
        }
        
    def _mark_as_completed(self):
        """Internal method to mark session as completed"""
        from datetime import datetime, timedelta
        
        # Mark current session as completed
        self.session_status = 'completed'
        self.completed_date = fields.Datetime.now()  # Track actual completion time
        # Keep session_date as the original scheduled date
        
        # Update booking sessions completed if this is the next session
        booking = self.booking_id
        next_session = booking.sessions_completed + 1
        if self.session_number == next_session:
            booking.sessions_completed = next_session
            
            # Auto-schedule next session if there are more sessions
            if next_session < booking.sessions_included:
                next_session_number = next_session + 1
                next_session_record = booking.session_payment_ids.filtered(
                    lambda s: s.session_number == next_session_number
                )
                if next_session_record:
                    # Calculate next session date based on this session's scheduled date
                    next_date = self.session_date + timedelta(days=booking.session_interval_days)
                    next_session_record.session_date = next_date
                    next_session_record.session_status = 'scheduled'
    
    @api.depends('booking_id.sale_order_id.invoice_ids.payment_state', 'booking_id.sale_order_id.invoice_ids.amount_total', 'booking_id.booking_fee')
    def _compute_paid_status(self):
        """
        Automate paid status based on linked Sales Order Invoices.
        Logic:
        1. Calculate total paid amount from Invoices (posted & paid/in_payment).
        2. Deduct Booking Fee (as it's usually the first thing paid).
        3. Allocate remaining paid amount to sessions in order (Session 1, Session 2...).
        """
        # Process each booking group to minimize recomputations
        bookings = self.mapped('booking_id')
        for booking in bookings:
            # Get sessions for this booking, ordered by session number
            sessions = self.filtered(lambda s: s.booking_id == booking).sorted('session_number')
            
            if not booking.sale_order_id:
                # If no Sale Order, default to False (or keep existing if manual payment was possible)
                # Since manual buttons are hidden, we default to False unless previously set (but compute overwrites)
                # To support legacy/manual cases without SO, we might need a fallback, 
                # but user explicitly requested sync. We'll set False if no logic applies.
                for session in sessions:
                    session.paid_status = False
                continue

            # Calculate Total Paid Amount from Invoices
            # We look for invoices that are POSTED and (PAID or IN_PAYMENT)
            paid_invoices = booking.sale_order_id.invoice_ids.filtered(
                lambda inv: inv.state == 'posted' and inv.payment_state in ['paid', 'in_payment']
            )
            total_paid = sum(paid_invoices.mapped('amount_total'))

            # Deduct Booking Fee first
            # Assuming the first chunk of money goes to Booking Fee
            amount_remaining = total_paid - booking.booking_fee

            for session in sessions:
                if amount_remaining >= session.final_price - 0.01: # Small tolerance for float rounding
                    session.paid_status = True
                    amount_remaining -= session.final_price
                else:
                    session.paid_status = False

    def action_mark_no_show(self):
        """Mark session as no show and send notification"""
        self.session_status = 'no_show'
        self._send_no_show_notification()
    
    def action_mark_cancelled(self):
        """Mark session as cancelled"""
        self.session_status = 'cancelled'
    
    def _send_no_show_notification(self):
        """Send notification for no show"""
        # Send notification to current user
        self.env.user.notify_info(
            message=f"🚨 No Show Alert: {self.patient_id.name} missed Session {self.session_number} "
                   f"for {self.service_name}. Contact: {self.patient_mobile}",
            title="Customer No Show",
            sticky=True
        )
    
    def _send_payment_overdue_notification(self):
        """Send notification for overdue payment"""
        # Send notification to current user
        self.env.user.notify_warning(
            message=f"💰 Payment Overdue: {self.patient_id.name} owes ৳{self.final_price} "
                   f"for Session {self.session_number} ({self.service_name}). Contact: {self.patient_mobile}",
            title="Payment Overdue",
            sticky=True
        )

    @api.model
    def cron_check_missed_sessions(self):
        """Cron job to check for missed sessions and send notifications"""
        # Find sessions that are scheduled but past their date
        missed_sessions = self.search([
            ('session_status', '=', 'scheduled'),
            ('session_date', '<', fields.Datetime.now() - timedelta(hours=2)),  # 2 hours grace period
            ('paid_status', '=', True)  # Only check paid sessions
        ])
        
        for session in missed_sessions:
            # Mark as no show and send notification
            session.action_mark_no_show()
    
    @api.model
    def cron_check_overdue_payments(self):
        """Cron job to check for overdue payments and send notifications"""
        # Find sessions that are scheduled and past due for payment
        overdue_sessions = self.search([
            ('session_status', 'in', ['scheduled', 'in_progress']),
            ('session_date', '<', fields.Datetime.now()),  # Past session date
            ('paid_status', '=', False)  # Not paid
        ])
        
        for session in overdue_sessions:
            session._send_payment_overdue_notification()
    
    @api.model
    def cron_send_daily_reminders(self):
        """Cron job to send daily reminders for upcoming sessions"""
        tomorrow = fields.Date.today() + timedelta(days=1)
        
        # Find sessions scheduled for tomorrow
        upcoming_sessions = self.search([
            ('session_status', '=', 'scheduled'),
            ('session_date', '>=', datetime.combine(tomorrow, datetime.min.time())),
            ('session_date', '<', datetime.combine(tomorrow + timedelta(days=1), datetime.min.time())),
            ('paid_status', '=', True)
        ])
        
        for session in upcoming_sessions:
            # Send reminder notification
            self.env.user.notify_info(
                message=f"📅 Reminder: {session.patient_id.name} has Session {session.session_number} "
                       f"({session.service_name}) tomorrow at {session.session_date}. Contact: {session.patient_mobile}",
                title="Session Reminder - Tomorrow",
                sticky=True
            )

    def action_export_excel_report(self):
        """Export sessions data to Excel"""
        # This will be implemented with xlsxwriter or similar
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/session_payment/export_excel?ids={",".join(str(r.id) for r in self)}',
            'target': 'new'
        }
    
    def action_export_pdf_report(self):
        """Export sessions data to PDF"""
        return self.env.ref('hospital_management_system.action_report_sessions_pdf').report_action(self)
    
    def action_print_report(self):
        """Print sessions report"""
        return self.env.ref('hospital_management_system.action_report_sessions_print').report_action(self)

    def action_print_receipt(self):
        """Print session payment receipt with dynamic template selection"""
        # Dynamic template selection based on service category
        if self.booking_id.is_hair_transplant_booking:
            # Use specialized hair transplant session payment receipt template
            return self.env.ref('hospital_management_system.action_report_hair_transplant_session_payment').report_action(self)
        else:
            # Use standard session payment receipt template
            return self.env.ref('hospital_management_system.action_report_session_payment').report_action(self)
    
    def unlink(self):
        """Override unlink to handle proper deletion and recalculation"""
        bookings_to_update = set()
        
        for record in self:
            # If this was a paid session, we need to update booking totals
            if record.paid_status:
                bookings_to_update.add(record.booking_id.id)
            
            # Store booking info before deletion
            booking = record.booking_id
            session_number = record.session_number
            
        # Delete all records first
        result = super(ServiceSessionPayment, self).unlink()
        
        # Update booking calculations for affected bookings
        for booking_id in bookings_to_update:
            booking = self.env['hospital.service.booking'].browse(booking_id)
            # Force recalculation by invalidating computed fields
            booking.invalidate_recordset(['total_paid_amount', 'remaining_amount', 'sessions_unpaid'])
            
            # Renumber remaining sessions to maintain proper sequence
            remaining_sessions = booking.session_payment_ids.sorted('session_number')
            for i, session in enumerate(remaining_sessions, 1):
                if session.session_number != i:
                    session.write({'session_number': i})
        
        return result

    # ============================================================================
    # CRON JOB METHODS FOR SESSION REMINDERS & MISSED SESSION NOTIFICATIONS
    # ============================================================================
    
    @api.model
    def _cron_send_session_reminders(self):
        """
        Cron job method to send SMS reminders one day before session date.
        Runs daily at 9:00 AM to check for sessions scheduled for tomorrow.
        """
        from datetime import datetime, timedelta
        
        # Calculate tomorrow's date range
        tomorrow_start = (datetime.now() + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        tomorrow_end = tomorrow_start.replace(hour=23, minute=59, second=59, microsecond=999999)
        
        # Find all sessions scheduled for tomorrow (excluding completed and cancelled)
        # IMPORTANT: Only sessions that haven't received reminder SMS yet
        sessions_tomorrow = self.search([
            ('session_date', '>=', tomorrow_start),
            ('session_date', '<=', tomorrow_end),
            ('session_status', 'in', ['scheduled', 'in_progress']),
            ('patient_mobile', '!=', False),  # Only patients with mobile numbers
            ('reminder_sms_sent', '=', False),  # Only sessions without reminder SMS
        ])
        
        _logger.info(f"Session Reminder Cron: Found {len(sessions_tomorrow)} sessions for tomorrow")
        
        sent_count = 0
        error_count = 0
        
        for session in sessions_tomorrow:
            try:
                success = session._send_session_reminder_sms()
                if success:
                    sent_count += 1
                else:
                    error_count += 1
            except Exception as e:
                _logger.error(f"Error sending reminder for session {session.name}: {str(e)}")
                error_count += 1
        
        _logger.info(f"Session Reminder Cron: Sent {sent_count} reminders, {error_count} errors")
        return True

    @api.model 
    def _cron_send_missed_session_notifications(self):
        """
        Cron job method to send SMS notifications for missed sessions.
        Runs every 2 hours to check for sessions that were missed (no-show).
        """
        from datetime import datetime, timedelta
        
        # Find sessions from today that are still scheduled but past their time (missed)
        now = datetime.now()
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        
        # Sessions that were scheduled for today but are now past their time and still marked as 'scheduled'
        # IMPORTANT: Only sessions that haven't received missed session SMS yet
        missed_sessions = self.search([
            ('session_date', '>=', today_start),
            ('session_date', '<=', now - timedelta(hours=1)),  # At least 1 hour past
            ('session_status', '=', 'scheduled'),  # Still marked as scheduled (not updated to no_show)
            ('patient_mobile', '!=', False),
            ('missed_sms_sent', '=', False),  # Only sessions without missed SMS
        ])
        
        _logger.info(f"Missed Session Cron: Found {len(missed_sessions)} missed sessions")
        
        sent_count = 0
        error_count = 0
        
        for session in missed_sessions:
            try:
                # Mark session as no_show
                session.session_status = 'no_show'
                
                # Send missed session SMS
                success = session._send_missed_session_sms()
                if success:
                    sent_count += 1
                else:
                    error_count += 1
                    
            except Exception as e:
                _logger.error(f"Error sending missed session SMS for {session.name}: {str(e)}")
                error_count += 1
        
        _logger.info(f"Missed Session Cron: Sent {sent_count} notifications, {error_count} errors")
        return True

    def _send_session_reminder_sms(self):
        """Send SMS reminder for session (1 day before)"""
        try:
            # Determine template based on payment status
            if self.paid_status:
                template_type = 'session_reminder_paid'
            else:
                template_type = 'session_reminder_unpaid'
            
            # Get the SMS template
            sms_template = self.env['hospital.sms.template'].search([
                ('template_type', '=', template_type),
                ('is_active', '=', True)
            ], limit=1)
            
            if not sms_template:
                _logger.warning(f"No SMS template found for type: {template_type}")
                return False
            
            # Prepare template variables
            variables = self._get_session_sms_variables()
            
            # Send SMS via MuthoSMS
            sms_service = self.env['hospital.mutho.sms'].search([('name', '=', 'Mutho SMS Service')], limit=1)
            if not sms_service:
                _logger.error("MuthoSMS service not configured")
                return False
            
            # Replace variables in template
            message = sms_template.message_template
            for var, value in variables.items():
                message = message.replace(f'{{{var}}}', str(value))
            
            result = sms_service.send_sms(
                mobile_number=self.patient_mobile,
                message_body=message
            )
            
            if result.get('success'):
                # Mark as sent to prevent duplicate SMS
                self.write({
                    'reminder_sms_sent': True,
                    'reminder_sms_sent_date': fields.Datetime.now()
                })
                
                _logger.info(f"Session reminder SMS sent to {self.patient_id.name} for session {self.name}")
                # Log activity
                self.env['hospital.user.activity.log'].log_activity(
                    user_id=self.env.user.id,
                    activity_type='sms_sent',
                    patient_id=self.patient_id.id,
                    description=f"Session reminder SMS sent for {self.name}"
                )
                return True
            else:
                _logger.error(f"Failed to send session reminder SMS: {result.get('message')}")
                return False
                
        except Exception as e:
            _logger.error(f"Error in _send_session_reminder_sms: {str(e)}")
            return False

    def _send_missed_session_sms(self):
        """Send SMS notification for missed session"""
        try:
            # Determine template based on payment status
            if self.paid_status:
                template_type = 'missed_session_paid'
            else:
                template_type = 'missed_session_unpaid'
            
            # Get the SMS template
            sms_template = self.env['hospital.sms.template'].search([
                ('template_type', '=', template_type),
                ('is_active', '=', True)
            ], limit=1)
            
            if not sms_template:
                _logger.warning(f"No SMS template found for type: {template_type}")
                return False
            
            # Prepare template variables
            variables = self._get_session_sms_variables()
            
            # Send SMS via MuthoSMS
            sms_service = self.env['hospital.mutho.sms'].search([('name', '=', 'Mutho SMS Service')], limit=1)
            if not sms_service:
                _logger.error("MuthoSMS service not configured")
                return False
            
            # Replace variables in template
            message = sms_template.message_template
            for var, value in variables.items():
                message = message.replace(f'{{{var}}}', str(value))
            
            result = sms_service.send_sms(
                mobile_number=self.patient_mobile,
                message_body=message
            )
            
            if result.get('success'):
                # Mark as sent to prevent duplicate SMS
                self.write({
                    'missed_sms_sent': True,
                    'missed_sms_sent_date': fields.Datetime.now()
                })
                
                _logger.info(f"Missed session SMS sent to {self.patient_id.name} for session {self.name}")
                # Log activity
                self.env['hospital.user.activity.log'].log_activity(
                    user_id=self.env.user.id,
                    activity_type='sms_sent',
                    patient_id=self.patient_id.id,
                    description=f"Missed session SMS sent for {self.name}"
                )
                return True
            else:
                _logger.error(f"Failed to send missed session SMS: {result.get('message')}")
                return False
                
        except Exception as e:
            _logger.error(f"Error in _send_missed_session_sms: {str(e)}")
            return False

    def _get_session_sms_variables(self):
        """Get variables for session SMS templates"""
        session_date_str = ''
        session_time_str = ''
        
        if self.session_date:
            session_date_str = self.session_date.strftime('%d %b %Y')
            session_time_str = self.session_date.strftime('%I:%M %p')
        
        return {
            'patient_name': self.patient_id.name or '',
            'session_date': session_date_str,
            'session_time': session_time_str,
            'session_number': str(self.session_number),
            'service_name': self.service_name or '',
            'provider_name': self.provider_id.name if self.provider_id else 'Staff',
            'session_price': f"{self.final_price:,.0f}",
            'company_name': self.env.company.name or 'Hospital',
            'hospital_name': self.env.company.name or 'Hospital',
            'hospital_address': self.env.company.partner_id.street or '',
            'hospital_phone': self.env.company.phone or ''
        }

    def action_send_manual_sms(self):
        """Manual SMS sending button - only for non-completed sessions"""
        if self.session_status == 'completed':
            raise UserError("Cannot send SMS for completed sessions.")
            
        # Determine template based on payment status
        if self.paid_status:
            template_type = 'session_reminder_paid'
            template_name = 'Session Reminder - Paid'
        else:
            template_type = 'session_reminder_unpaid' 
            template_name = 'Session Reminder - Unpaid'
            
        return {
            'type': 'ir.actions.act_window',
            'name': f'Send SMS - {template_name}',
            'res_model': 'hospital.sms.send.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_recipient_mobile': self.patient_mobile,
                'default_patient_id': self.patient_id.id,
                'default_template_type': template_type,
                'default_session_id': self.id,
                'default_message_variables': self._get_session_sms_variables(),
            }
        }

    def action_reset_sms_tracking(self):
        """Reset SMS tracking flags - Admin use only"""
        if not self.env.user.has_group('base.group_system'):
            raise UserError("Only system administrators can reset SMS tracking.")
        
        self.write({
            'reminder_sms_sent': False,
            'reminder_sms_sent_date': False,
            'missed_sms_sent': False,
            'missed_sms_sent_date': False,
        })
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'SMS Tracking Reset',
                'message': f'SMS tracking has been reset for session {self.name}',
                'type': 'success',
                'sticky': False,
            }
        }


class BookingPaymentTracking(models.Model):
    _name = 'hospital.booking.payment'
    _description = 'Booking Payment Tracking'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'payment_date desc, id desc'
    _rec_name = 'display_name'

    # Basic Information
    name = fields.Char(string="Payment Reference", required=True, copy=False, readonly=True, default='New')
    display_name = fields.Char(string="Display Name", compute='_compute_display_name', store=True)
    booking_id = fields.Many2one('hospital.service.booking', string="Service Booking", required=True, ondelete='cascade', tracking=True)
    
    # Related Customer Information
    patient_id = fields.Many2one(related='booking_id.patient_id', string="Customer", readonly=True, store=True)
    patient_name = fields.Char(related='booking_id.patient_name', string="Customer Name", readonly=True, store=True)
    patient_mobile = fields.Char(related='booking_id.patient_mobile', string="Mobile", readonly=True, store=True)
    service_name = fields.Char(related='booking_id.service_name', string="Service", readonly=True, store=False)
    
    # Payment Information
    payment_type = fields.Selection([
        ('booking_fee', 'Booking Fee'),
        ('advance', 'Advance Payment'),
        ('partial', 'Partial Payment'),
        ('full', 'Full Package Payment')
    ], string="Payment Type", required=True, default='booking_fee', tracking=True)
    
    payment_date = fields.Datetime(string="Payment Date", default=fields.Datetime.now, required=True, tracking=True)
    amount = fields.Float(string="Payment Amount", required=True, tracking=True)
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id)
    
    # Payment Method
    payment_method = fields.Selection([
        ('cash', 'Cash'),
        ('bank', 'Bank Transfer'),
        ('card', 'Card Payment'),
        ('bkash', 'bKash'),
        ('nagad', 'Nagad'),
        ('upay', 'Upay'),
        ('rocket', 'Rocket'),
        ('online', 'Online Payment'),
        ('others', 'Others')
    ], string="Payment Method", required=True, default='cash', tracking=True)
    
    # Additional Details
    reference_number = fields.Char(string="Transaction/Reference Number", help="Bank reference, transaction ID, cheque number, etc.", tracking=True)
    received_by = fields.Many2one('res.users', string="Received By", default=lambda self: self.env.user, required=True, tracking=True)
    notes = fields.Text(string="Payment Notes", tracking=True)
    
    # Status
    status = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed')
    ], string="Status", default='confirmed', required=True, tracking=True)
    
    # Related Booking Information for Analysis
    booking_total_amount = fields.Float(related='booking_id.final_price', string="Total Booking Amount", readonly=True, store=True)
    booking_remaining_amount = fields.Float(related='booking_id.remaining_amount', string="Remaining Amount", readonly=True, store=True)
    
    @api.depends('name', 'patient_name', 'amount', 'payment_type')
    def _compute_display_name(self):
        for record in self:
            if record.name and record.name != 'New':
                record.display_name = f"{record.name} - {record.patient_name} - ৳{record.amount}"
            else:
                record.display_name = f"Booking Payment - {record.patient_name} - ৳{record.amount}"
    
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('hospital.booking.payment') or 'AVNBP-001'
        
        # Create the payment records
        payments = super().create(vals_list)
        
        for payment in payments:
            # Send SMS notification after payment creation
            try:
                import logging
                _logger = logging.getLogger(__name__)
                _logger.info(f"🔍 SMS Debug - Payment created: {payment.name}, calling SMS notification...")
                payment._send_payment_sms_notification()
            except Exception as e:
                # Log error but don't block payment creation
                import logging
                _logger = logging.getLogger(__name__)
                _logger.error(f"Failed to send SMS for booking payment {payment.name}: {str(e)}")
        
        return payments
    
    def _send_payment_sms_notification(self):
        """Send SMS notification based on payment type"""
        import logging
        _logger = logging.getLogger(__name__)
        
        _logger.info(f"🔍 SMS Debug - Starting SMS for payment: {self.name}, Type: {self.payment_type}, Mobile: {self.patient_mobile}")
        
        if not self.patient_mobile or self.patient_mobile in ['', '00000000000']:
            _logger.warning(f"🔍 SMS Debug - No valid mobile number: {self.patient_mobile}")
            return
        
        # Get SMS service
        sms_service = self.env['hospital.mutho.sms'].search([('is_active', '=', True)], limit=1)
        if not sms_service:
            _logger.info("SMS service is not active, skipping SMS notification")
            return
        
        _logger.info(f"🔍 SMS Debug - SMS service found: {sms_service.name}")
        
        # Determine template based on payment type
        template_mapping = {
            'booking_fee': 'booking_fee_payment',
            'advance': 'advance_payment',
            'partial': 'advance_payment',  # Use same template for partial
            'full': 'full_package_payment'
        }
        
        template_type = template_mapping.get(self.payment_type)
        _logger.info(f"🔍 SMS Debug - Payment type '{self.payment_type}' mapped to template type: {template_type}")
        
        if not template_type:
            _logger.warning(f"🔍 SMS Debug - No template mapping for payment type: {self.payment_type}")
            return
        
        # Get SMS template
        sms_template = self.env['hospital.sms.template'].search([
            ('template_type', '=', template_type),
            ('is_active', '=', True)
        ], limit=1)
        
        if not sms_template:
            _logger.warning(f"🔍 SMS Debug - No SMS template found for type: {template_type}")
            return
        
        _logger.info(f"🔍 SMS Debug - SMS template found: {sms_template.name}")
        
        # Prepare message variables
        variables = self._get_sms_variables()
        _logger.info(f"🔍 SMS Debug - SMS variables: {variables}")
        
        # Replace variables in template
        message = sms_template.message_template
        for var, value in variables.items():
            message = message.replace(f'{{{var}}}', str(value))
        
        _logger.info(f"🔍 SMS Debug - Final message: {message[:100]}...")
        
        # Send SMS
        try:
            result = sms_service.send_sms(
                mobile_number=self.patient_mobile,
                message_body=message
            )
            _logger.info(f"🔍 SMS Debug - SMS sent successfully: {result}")
        except Exception as sms_error:
            _logger.error(f"🔍 SMS Debug - SMS sending failed: {str(sms_error)}")
            raise
    
    def _get_sms_variables(self):
        """Get variables for SMS template replacement"""
        booking = self.booking_id
        
        # Format dates
        payment_date = self.payment_date.strftime('%d %b %Y, %I:%M %p') if self.payment_date else ''
        
        return {
            'patient_name': self.patient_name or '',
            'service_name': self.service_name or '',
            'booking_reference': self.booking_id.name or '',
            'payment_amount': f"{self.amount:,.0f}",
            'booking_fee': f"{booking.booking_fee_amount_paid:,.0f}" if self.payment_type == 'booking_fee' else f"{self.amount:,.0f}",
            'total_paid': f"{booking.total_paid_amount:,.0f}",
            'remaining_amount': f"{booking.remaining_amount:,.0f}",
            'total_sessions': str(booking.sessions_included),
            'sessions_remaining': str(booking.sessions_unpaid),  # Use unpaid sessions for payment context
            'payment_date': payment_date,
            'company_name': self.env.company.name or 'Hospital',
            'hospital_name': self.env.company.name or 'Hospital',
            'hospital_phone': self.env.company.phone or ''
        }
    
    def action_send_sms_notification(self):
        """Manual action to send SMS notification"""
        try:
            self._send_payment_sms_notification()
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '📱 SMS Sent!',
                    'message': f'Payment notification SMS sent to {self.patient_mobile}',
                    'type': 'success',
                    'sticky': False
                }
            }
        except Exception as e:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '❌ SMS Failed!',
                    'message': f'Failed to send SMS: {str(e)}',
                    'type': 'danger',
                    'sticky': False
                }
            }
    
    def action_confirm(self):
        """Confirm the payment"""
        self.status = 'confirmed'
    
    def action_print_receipt(self):
        """Print booking payment receipt"""
        return self.env.ref('hospital_management_system.action_report_booking_payment_receipt').report_action(self)
    
    def action_view_service_booking(self):
        """Navigate to the related service booking"""
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'res_id': self.booking_id.id,
            'view_mode': 'form',
            'target': 'current',
            'context': {'from_booking_payment': True}
        }


    
    def action_cancel_payment(self):
        """Cancel/reverse this payment and revert booking status"""
        # Check if payment can be cancelled
        if not self.exists():
            raise UserError("Payment record no longer exists.")
        
        # Confirm cancellation with user
        wizard = self.env['hospital.cancel.payment.wizard'].create({
            'payment_id': self.id,
            'payment_name': self.name,
            'payment_amount': self.amount,
            'payment_type': self.payment_type,
            'booking_id': self.booking_id.id
        })
        
        return {
            'type': 'ir.actions.act_window',
            'name': 'Cancel Payment',
            'res_model': 'hospital.cancel.payment.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }
    
    def cancel_payment_confirmed(self, reason=''):
        """Actually cancel the payment after confirmation"""
        booking = self.booking_id
        sessions_affected = 0
        booking_reverted = False
        
        # Handle different payment types
        if self.payment_type == 'booking_fee':
            # Revert booking fee payment
            booking.write({
                'booking_fee_paid': False,
                'manual_state': 'draft'  # Revert to draft if only booking fee was paid
            })
            booking_reverted = True
            
        elif self.payment_type == 'full':
            # Revert full package payment - mark all sessions as unpaid
            # Use context to prevent SMS notifications during reversal
            context = self.env.context.copy()
            context['payment_cancellation'] = True
            
            # Count affected sessions
            sessions_affected = len(booking.session_payment_ids.filtered('paid_status'))
            
            for session in booking.session_payment_ids.with_context(context):
                session.write({
                    'paid_status': False,
                    'payment_date': False,
                    'payment_method': False
                })
            
            # Revert booking status if appropriate
            if booking.manual_state == 'confirmed' and not booking.booking_fee_paid:
                booking.manual_state = 'draft'
                booking_reverted = True
        
        # Create cancellation tracking record BEFORE deleting payment
        cancellation_record = self.env['hospital.payment.cancellation'].create_cancellation_record(
            payment_record=self,
            reason=reason,
            sessions_affected=sessions_affected,
            booking_reverted=booking_reverted
        )
        
        # Log cancellation with tracking reference
        import logging
        _logger = logging.getLogger(__name__)
        _logger.info(f"💰 Payment Cancelled: {self.name} (৳{self.amount:,.0f}) - Tracking: {cancellation_record.name} - Reason: {reason}")
        
        # Force recalculation of booking totals
        booking.invalidate_recordset(['total_paid_amount', 'remaining_amount', 'sessions_unpaid'])
        
        # Store values before deletion
        payment_name = self.name
        payment_amount = self.amount
        
        # Delete this payment record
        self.unlink()
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': '✅ Payment Cancelled & Tracked!',
                'message': f'Payment {payment_name} of ৳{payment_amount:,.0f} cancelled successfully. Tracking: {cancellation_record.name}',
                'type': 'success',
                'sticky': False
            }
        }


class ProductProduct(models.Model):
    _inherit = 'product.product'

    def action_view_bookings(self):
        return self.product_tmpl_id.action_view_bookings()

    def action_view_revenue(self):
        return self.product_tmpl_id.action_view_revenue()

    def action_view_profit_margin(self):
        return self.product_tmpl_id.action_view_profit_margin()

    def action_view_total_sales(self):
        return self.product_tmpl_id.action_view_total_sales()


    
