# -*- coding: utf-8 -*-

from odoo import models, fields, api
from odoo.exceptions import ValidationError, UserError
import logging

_logger = logging.getLogger(__name__)


class CommissionProductSale(models.Model):
    _name = 'hospital.commission.product.sale'
    _description = 'Commission Product Sales'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'sale_date desc, id desc'
    _rec_name = 'display_name'

    # Basic Information
    display_name = fields.Char(string="Sale Reference", compute='_compute_display_name', store=True)
    sale_date = fields.Datetime(string="Sale Date", default=fields.Datetime.now, required=True, tracking=True)
    
    # Customer Information
    customer_type = fields.Selection([
        ('registered', 'Registered Patient'),
        ('non_registered', 'Non-Registered Customer')
    ], string="Customer Type", default='registered', required=True, tracking=True)
    
    # For registered patients
    patient_id = fields.Many2one('hospital.patient', string="Patient", tracking=True)
    
    # For non-registered customers
    customer_name = fields.Char(string="Customer Name", tracking=True)
    customer_phone = fields.Char(string="Phone Number", tracking=True)
    customer_address = fields.Text(string="Address")
    
    # Computed customer info
    final_customer_name = fields.Char(string="Customer", compute='_compute_customer_info', store=True)
    final_customer_phone = fields.Char(string="Contact", compute='_compute_customer_info', store=True)
    
    # Sale Lines
    sale_line_ids = fields.One2many('hospital.commission.product.sale.line', 'sale_id', string="Products", copy=True)

    # Totals
    total_amount = fields.Monetary(string="Total Sale Amount", currency_field='currency_id', compute='_compute_totals', store=True, tracking=True)
    total_commission = fields.Monetary(string="Total Commission", currency_field='currency_id', compute='_compute_totals', store=True, tracking=True)
    
    # Payment and Status
    payment_status = fields.Selection([
        ('pending', 'Payment Pending'),
        ('partial', 'Partially Paid'),
        ('paid', 'Fully Paid'),
        ('cancelled', 'Cancelled'),
        ('refunded', 'Refunded')
    ], string="Payment Status", default='pending', tracking=True)
    
    delivery_status = fields.Selection([
        ('pending', 'Delivery Pending'),
        ('partial', 'Partially Delivered'),
        ('delivered', 'Fully Delivered')
    ], string="Delivery Status", default='pending', tracking=True)
    
    # Amounts
    paid_amount = fields.Float(string="Paid Amount", default=0.0, tracking=True)
    balance_amount = fields.Float(string="Balance Amount", compute='_compute_balance', store=True)
    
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
    ], string="Payment Method", default='cash', tracking=True)
    
    # Additional Info
    notes = fields.Text(string="Notes")
    sale_person = fields.Many2one('res.users', string="Salesperson", default=lambda self: self.env.user, tracking=True)
    
    
    # Currency
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id)
    
    # State Management
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('delivered', 'Delivered'),
        ('cancelled', 'Cancelled'),
        ('partial_return', 'Partially Returned'),
        ('refunded', 'Fully Refunded')
    ], string="Status", default='draft', tracking=True)
    
    # Refund Information
    refund_amount = fields.Float(string="Refund Amount", default=0.0, tracking=True)
    refund_date = fields.Datetime(string="Refund Date", tracking=True)
    refund_reason = fields.Text(string="Refund Reason")
    refund_by = fields.Many2one('res.users', string="Refunded By", tracking=True)
    
    # Inventory Integration
    stock_move_ids = fields.One2many('stock.move', 'commission_sale_id', string="Stock Moves", readonly=True)
    refund_method = fields.Selection([
        ('cash', 'Cash'),
        ('bank', 'Bank Transfer'),
        ('card', 'Card Payment'),
        ('bkash', 'bKash'),
        ('nagad', 'Nagad'),
        ('upay', 'Upay'),
        ('rocket', 'Rocket'),
        ('online', 'Online Payment'),
        ('others', 'Others')
    ], string="Refund Method", tracking=True)
    
    @api.depends('customer_type', 'patient_id', 'customer_name', 'customer_phone')
    def _compute_customer_info(self):
        for sale in self:
            if sale.customer_type == 'registered' and sale.patient_id:
                sale.final_customer_name = sale.patient_id.name
                sale.final_customer_phone = sale.patient_id.contact_number or ''
            else:
                sale.final_customer_name = sale.customer_name or 'Unknown Customer'
                sale.final_customer_phone = sale.customer_phone or ''
    
    @api.depends('sale_date', 'final_customer_name')
    def _compute_display_name(self):
        for sale in self:
            date_str = sale.sale_date.strftime('%Y%m%d') if sale.sale_date else 'NEW'
            customer = sale.final_customer_name or 'Customer'
            sale.display_name = f"CPS-{date_str}-{customer[:10]}"
    
    @api.depends('sale_line_ids.subtotal', 'sale_line_ids.commission_amount')
    def _compute_totals(self):
        for sale in self:
            sale.total_amount = sum(line.subtotal for line in sale.sale_line_ids)
            sale.total_commission = sum(line.commission_amount for line in sale.sale_line_ids)
    
    @api.depends('total_amount', 'paid_amount')
    def _compute_balance(self):
        for sale in self:
            sale.balance_amount = sale.total_amount - sale.paid_amount
    
    @api.onchange('customer_type')
    def _onchange_customer_type(self):
        if self.customer_type == 'registered':
            self.customer_name = ''
            self.customer_phone = ''
            self.customer_address = ''
        else:
            self.patient_id = False
    
    @api.constrains('customer_type', 'patient_id', 'customer_name')
    def _check_customer_info(self):
        for sale in self:
            if sale.customer_type == 'registered' and not sale.patient_id:
                raise ValidationError("Patient is required for registered customer sales!")
            if sale.customer_type == 'non_registered' and not sale.customer_name:
                raise ValidationError("Customer name is required for non-registered customer sales!")
    
    @api.constrains('paid_amount')
    def _check_paid_amount(self):
        for sale in self:
            if sale.paid_amount < 0:
                raise ValidationError("Paid amount cannot be negative!")
            if sale.paid_amount > sale.total_amount:
                raise ValidationError("Paid amount cannot exceed total sale amount!")
    
    def action_confirm_sale(self):
        """Confirm the commission product sale and auto-deliver"""
        if not self.sale_line_ids:
            raise UserError("Cannot confirm sale without products!")
        
        # Check inventory availability and create stock moves
        for line in self.sale_line_ids:
            product = line.product_id
            if product.type == 'product':  # Only for stockable products
                # Check if product has sufficient quantity
                available_qty = product.qty_available
                if available_qty < line.quantity:
                    raise UserError(f"Insufficient inventory for {product.name}! Available: {available_qty}, Required: {line.quantity}")
                
                # Create outgoing stock move
                self._create_stock_move(line)
        
        # Confirm the sale
        self.state = 'confirmed'
        
        # Auto-deliver all products
        for line in self.sale_line_ids:
            if not line.is_delivered:
                line.is_delivered = True
                line.delivery_date = fields.Datetime.now()
        
        # Update delivery status and state
        self.delivery_status = 'delivered'
        self.state = 'delivered'
        
        # Set payment status to paid and update paid amount to total
        self.paid_amount = self.total_amount
        self.payment_status = 'paid'
        
        # Show receipt and reload form
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_show_receipt': True,
                'sale_confirmed': True,
            }
        }
    
    def action_mark_delivered(self):
        """Mark all products as delivered"""
        if self.state != 'confirmed':
            raise UserError("Can only mark confirmed sales as delivered!")
        
        # Mark all lines as delivered
        for line in self.sale_line_ids:
            if not line.is_delivered:
                line.is_delivered = True
                line.delivery_date = fields.Datetime.now()
        
        self.delivery_status = 'delivered'
        self.state = 'delivered'
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': '📦 Products Delivered',
                'message': f'All products delivered to {self.final_customer_name}. Commission earned: {self.currency_id.symbol}{self.total_commission:.2f}',
                'type': 'success'
            }
        }
    
    def action_cancel_sale(self):
        """Cancel the commission product sale"""
        if self.state == 'delivered':
            raise UserError("Cannot cancel a delivered sale!")
        
        self.state = 'cancelled'
        self.payment_status = 'cancelled'
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': '❌ Sale Cancelled',
                'message': f'Commission product sale cancelled for {self.final_customer_name}',
                'type': 'warning'
            }
        }
    
    def action_process_refund(self):
        """Process refund for the commission product sale"""
        if self.state in ('draft', 'cancelled', 'refunded'):
            raise UserError("Cannot refund a sale that is not confirmed or delivered!")
        
        if self.refund_amount <= 0:
            raise UserError("Please enter a valid refund amount!")
        
        if self.refund_amount > self.paid_amount:
            raise UserError("Refund amount cannot exceed the paid amount!")
        
        # Process the refund
        self.state = 'refunded'
        self.payment_status = 'cancelled'
        self.refund_date = fields.Datetime.now()
        self.refund_by = self.env.user
        
        # Deduct refund amount from paid amount
        self.paid_amount -= self.refund_amount
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': '💰 Refund Processed',
                'message': f'Refund of {self.currency_id.symbol}{self.refund_amount:.2f} processed for {self.final_customer_name}',
                'type': 'info'
            }
        }
        
    def action_show_refund_wizard(self):
        """Show refund wizard"""
        return {
            'type': 'ir.actions.act_window',
            'name': 'Process Refund',
            'res_model': 'commission.refund.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_sale_id': self.id,
                'default_max_refund_amount': self.paid_amount,
            }
        }
    
    def action_show_partial_return_wizard(self):
        """Show partial return wizard"""
        return {
            'type': 'ir.actions.act_window',
            'name': 'Process Partial Return',
            'res_model': 'commission.partial.return.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_sale_id': self.id,
                'default_max_return_amount': self.paid_amount,
            }
        }
    
    def _create_stock_move(self, sale_line):
        """Create stock move for commission product sale line"""
        try:
            # Get stock locations
            warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
            if not warehouse:
                raise UserError("No warehouse found for this company!")
                
            location_src = warehouse.lot_stock_id  # Internal stock location
            location_dest = self.env.ref('stock.stock_location_customers')  # Customer location
            
            # Create stock move
            move_vals = {
                'name': f'Commission Sale: {sale_line.product_id.name}',
                'product_id': sale_line.product_id.id,
                'product_uom_qty': sale_line.quantity,
                'product_uom': sale_line.product_id.uom_id.id,
                'location_id': location_src.id,
                'location_dest_id': location_dest.id,
                'commission_sale_id': self.id,
                'commission_sale_line_id': sale_line.id,
                'origin': self.display_name,
                'state': 'draft',
                'date': fields.Datetime.now(),
                'date_deadline': fields.Datetime.now(),
            }
            
            stock_move = self.env['stock.move'].create(move_vals)
            stock_move._action_confirm()
            
            # Assign quantities if needed
            if stock_move.state == 'confirmed':
                stock_move._action_assign()
                
            # Mark as done
            if stock_move.state in ('confirmed', 'assigned'):
                stock_move.quantity_done = sale_line.quantity
                stock_move._action_done()
            
            return stock_move
            
        except Exception as e:
            # If stock move fails, just log the error and continue
            _logger.warning(f"Failed to create stock move for commission sale line {sale_line.id}: {str(e)}")
            return False
    


class StockMove(models.Model):
    _inherit = 'stock.move'
    
    # Commission Sale Integration
    commission_sale_id = fields.Many2one('hospital.commission.product.sale', string="Commission Sale", readonly=True)
    commission_sale_line_id = fields.Many2one('hospital.commission.product.sale.line', string="Commission Sale Line", readonly=True)


class CommissionProductSaleLine(models.Model):
    _name = 'hospital.commission.product.sale.line'
    _description = 'Commission Product Sale Line'
    _order = 'sequence, id'
    
    # Basic Information
    sequence = fields.Integer(string="Sequence", default=10)
    sale_id = fields.Many2one('hospital.commission.product.sale', string="Sale", required=True, ondelete='cascade')
    
    # Product Information  
    product_id = fields.Many2one('product.product', string="Product", required=True, domain=[('sale_ok', '=', True)])
    product_name = fields.Char(related='product_id.name', string="Product Name", readonly=True)
    product_code = fields.Char(related='product_id.default_code', string="Product Code", readonly=True)
    product_category_id = fields.Many2one(related='product_id.categ_id', string="Product Category", readonly=True)
    
    # Quantity and Pricing
    quantity = fields.Float(string="Quantity", default=1.0, required=True)
    unit_price = fields.Monetary(string="Unit Price", currency_field='currency_id', required=True, help="Selling price per unit")
    subtotal = fields.Monetary(string="Subtotal", currency_field='currency_id', compute='_compute_amounts', store=True)

    # Commission Information
    commission_type = fields.Selection([
        ('fixed', 'Fixed Amount'),
        ('percentage', 'Percentage of Sale')
    ], string="Commission Type", default='percentage', required=True)
    commission_rate = fields.Float(string="Commission Rate", required=True, help="Commission percentage or fixed amount per unit")
    commission_amount = fields.Monetary(string="Commission Amount", currency_field='currency_id', compute='_compute_amounts', store=True)
    vendor_name = fields.Char(string="Vendor/Supplier", help="Who provides the commission")
    
    # Currency
    currency_id = fields.Many2one(related='sale_id.currency_id', string='Currency')
    
    # Delivery Status
    is_delivered = fields.Boolean(string="Delivered", default=False, help="Mark as delivered")
    delivery_date = fields.Datetime(string="Delivery Date", help="When the product was delivered")
    delivery_notes = fields.Text(string="Delivery Notes")
    
    # Return Information
    returned_quantity = fields.Float(string="Returned Quantity", default=0.0, help="Quantity returned by customer")
    available_quantity = fields.Float(string="Available Quantity", compute='_compute_available_quantity', help="Quantity available for return")
    return_status = fields.Selection([
        ('none', 'Not Returned'),
        ('partial', 'Partially Returned'), 
        ('full', 'Fully Returned')
    ], string="Return Status", compute='_compute_return_status', store=True)
    
    # Inventory Integration
    stock_move_ids = fields.One2many('stock.move', 'commission_sale_line_id', string="Stock Moves", readonly=True)
    
    @api.depends('quantity', 'unit_price', 'commission_type', 'commission_rate')
    def _compute_amounts(self):
        for line in self:
            # Calculate subtotal
            line.subtotal = line.quantity * line.unit_price
            
            # Calculate commission
            if line.commission_type == 'fixed':
                line.commission_amount = line.commission_rate * line.quantity
            else:  # percentage
                line.commission_amount = (line.subtotal * line.commission_rate) / 100
    
    @api.depends('quantity', 'returned_quantity')
    def _compute_available_quantity(self):
        for line in self:
            line.available_quantity = line.quantity - (line.returned_quantity or 0)
    
    @api.depends('quantity', 'returned_quantity')
    def _compute_return_status(self):
        for line in self:
            returned_qty = line.returned_quantity or 0
            if returned_qty == 0:
                line.return_status = 'none'
            elif returned_qty >= line.quantity:
                line.return_status = 'full'
            else:
                line.return_status = 'partial'
    
    @api.onchange('product_id')
    def _onchange_product_id(self):
        """Update unit price and commission info from product when product is selected"""
        if self.product_id:
            self.unit_price = self.product_id.list_price
            
            # Auto-detect commission if product is a commission product
            if self.product_id.is_product_commission:
                self.commission_type = 'percentage'
                self.commission_rate = self.product_id.commission_rate
                
                # Auto calculate cost based on commission
                if self.commission_rate > 0:
                    commission_amount = (self.unit_price * self.commission_rate) / 100
                    vendor_cost = self.unit_price - commission_amount
                    
                    return {
                        'warning': {
                            'title': 'Auto Cost Calculation',
                            'message': f'Price: {self.sale_id.currency_id.symbol}{self.unit_price} | Your Commission ({self.commission_rate}%): {self.sale_id.currency_id.symbol}{commission_amount:.2f} | Vendor Cost: {self.sale_id.currency_id.symbol}{vendor_cost:.2f} | Available: {self.product_id.qty_available if self.product_id.type == "product" else "Service"}'
                        }
                    }
            else:
                # Reset commission fields if not a commission product
                self.commission_type = 'percentage'
                self.commission_rate = 0.0
            
            # Show inventory info for stockable products
            if self.product_id.type == 'product':
                return {
                    'warning': {
                        'title': 'Inventory Status',
                        'message': f'Available quantity: {self.product_id.qty_available} {self.product_id.uom_id.name}'
                    }
                }
    
    @api.constrains('quantity', 'unit_price', 'commission_rate')
    def _check_values(self):
        for line in self:
            if line.quantity <= 0:
                raise ValidationError("Quantity must be greater than 0!")
            if line.unit_price < 0:
                raise ValidationError("Unit price cannot be negative!")
            if line.commission_rate < 0:
                raise ValidationError("Commission rate cannot be negative!")
    
    def action_mark_delivered(self):
        """Mark this product line as delivered"""
        if not self.is_delivered:
            self.is_delivered = True
            self.delivery_date = fields.Datetime.now()
            
            # Update parent sale delivery status
            self._update_parent_delivery_status()
            
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '📦 Product Delivered',
                    'message': f'{self.quantity} x {self.product_name} marked as delivered. Commission: {self.currency_id.symbol}{self.commission_amount:.2f}',
                    'type': 'success'
                }
            }
    
    def _update_parent_delivery_status(self):
        """Update delivery status on parent sale"""
        sale = self.sale_id
        if sale:
            delivered_lines = sale.sale_line_ids.filtered('is_delivered')
            total_lines = len(sale.sale_line_ids)
            
            if len(delivered_lines) == 0:
                sale.delivery_status = 'pending'
            elif len(delivered_lines) == total_lines:
                sale.delivery_status = 'delivered'
                if sale.state == 'confirmed':
                    sale.state = 'delivered'
            else:
                sale.delivery_status = 'partial'
    
    def toggle_edit_mode(self):
        """Open product return form in edit mode"""
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.commission.product.sale',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'form_view_initial_mode': 'edit',
            }
        }
    
    def action_process_simple_return(self):
        """Process simple product return"""
        if not self.return_product_id or self.return_quantity <= 0:
            raise UserError("Please select a product and enter return quantity!")
        
        # Find the sale line for this product
        sale_line = self.sale_line_ids.filtered(lambda l: l.product_id.id == self.return_product_id.id)
        if not sale_line:
            raise UserError("Selected product not found in this sale!")
        
        sale_line = sale_line[0]  # Take first match
        
        # Check available quantity
        returned_qty = sale_line.returned_quantity or 0
        available_qty = sale_line.quantity - returned_qty
        
        if self.return_quantity > available_qty:
            raise UserError(f"Cannot return {self.return_quantity}. Only {available_qty} available for return!")
        
        # Calculate refund amount
        refund_amount = self.return_quantity * sale_line.unit_price
        commission_refund = (sale_line.commission_amount / sale_line.quantity) * self.return_quantity
        
        # Update sale line
        sale_line.write({
            'returned_quantity': returned_qty + self.return_quantity,
        })
        
        # Update sale record
        self.write({
            'refund_amount': (self.refund_amount or 0) + refund_amount,
            'refund_reason': self.return_reason,
            'refund_date': fields.Datetime.now(),
            'refund_by': self.env.user.id,
            'paid_amount': self.paid_amount - refund_amount,
            # Clear return fields for next use
            'return_product_id': False,
            'return_quantity': 1.0,
            'return_reason': False,
        })
        
        # Check if fully or partially returned
        all_returned = all((line.returned_quantity or 0) >= line.quantity for line in self.sale_line_ids)
        any_returned = any((line.returned_quantity or 0) > 0 for line in self.sale_line_ids)
        
        if all_returned:
            self.state = 'refunded'
            self.payment_status = 'cancelled'
        elif any_returned:
            self.state = 'partial_return'
            self.payment_status = 'partial'
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'message': f'Successfully returned {self.return_quantity} {self.return_product_id.name}. Refund: {self.currency_id.symbol}{refund_amount}',
                'type': 'success',
                'sticky': False,
            }
        }