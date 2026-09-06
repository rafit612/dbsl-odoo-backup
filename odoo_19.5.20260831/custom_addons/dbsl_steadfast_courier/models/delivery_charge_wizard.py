# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class DeliveryChargeWizard(models.TransientModel):
    _name = 'delivery.charge.wizard'
    _description = 'Universal Delivery Charge Calculator'

    # Order Information
    order_id = fields.Many2one('sale.order', string='Sale Order', required=True)
    partner_id = fields.Many2one('res.partner', string='Customer', related='order_id.partner_id')

    # Location Selection
    location_type = fields.Selection([
        ('inside_dhaka', 'Inside Dhaka'),
        ('outside_dhaka', 'Outside Dhaka'),
        ('suburban', 'Suburban (Gazipur, Keranigong, Narayangong, Savar)'),
    ], string='Delivery Location', required=True)

    # Weight Information
    total_weight = fields.Float(string='Total Weight (KG)', compute='_compute_total_weight', store=True)
    manual_weight = fields.Float(string='Manual Weight Override (KG)',
                                help="Override calculated weight if needed")
    final_weight = fields.Float(string='Final Weight (KG)', compute='_compute_final_weight', store=True)

    # Order Information
    total_qty = fields.Float(string='Total Quantity', compute='_compute_order_info', store=True)

    # COD Information
    calculated_cod = fields.Float(string='Calculated COD Amount', compute='_compute_calculated_cod', store=True)
    manual_cod = fields.Float(string='Manual COD Override',
                             help="Override calculated COD amount if needed")
    final_cod = fields.Float(string='Final COD Amount', compute='_compute_final_cod', store=True)

    # Pricing Information
    base_price = fields.Float(string='Base Price (BDT)', readonly=True)
    weight_charge = fields.Float(string='Weight Charge (BDT)', readonly=True)
    cod_charge = fields.Float(string='COD Charge (BDT)', readonly=True)
    total_delivery_charge = fields.Float(string='Total Delivery Charge (BDT)', readonly=True)

    @api.depends('order_id.order_line.product_id.weight', 'order_id.order_line.product_uom_qty')
    def _compute_total_weight(self):
        for record in self:
            if record.order_id:
                # Calculate weight from products
                product_weight = sum(
                    line.product_id.weight * line.product_uom_qty
                    for line in record.order_id.order_line
                    if line.product_id and line.product_id.weight > 0
                )
                record.total_weight = product_weight or 0.5  # Minimum 0.5 KG
            else:
                record.total_weight = 0.5

    @api.depends('total_weight', 'manual_weight')
    def _compute_final_weight(self):
        for record in self:
            record.final_weight = record.manual_weight if record.manual_weight > 0 else record.total_weight

    @api.depends('order_id.order_line.product_uom_qty')
    def _compute_order_info(self):
        for record in self:
            if record.order_id:
                record.total_qty = sum(
                    line.product_uom_qty for line in record.order_id.order_line
                    if line.product_id
                )
            else:
                record.total_qty = 0

    @api.depends('order_id.amount_total', 'order_id.cod_amount')
    def _compute_calculated_cod(self):
        for record in self:
            if record.order_id:
                record.calculated_cod = record.order_id.cod_amount or record.order_id.amount_total
            else:
                record.calculated_cod = 0

    @api.depends('calculated_cod', 'manual_cod')
    def _compute_final_cod(self):
        for record in self:
            record.final_cod = record.manual_cod if record.manual_cod > 0 else record.calculated_cod

    @api.onchange('location_type', 'final_weight', 'final_cod', 'manual_weight', 'manual_cod')
    def _onchange_calculate_pricing(self):
        """Calculate pricing when location, weight, or COD changes"""
        if self.location_type and self.final_weight > 0:
            self._calculate_delivery_charges()

    @api.model
    def create(self, vals):
        """Calculate pricing when wizard is created"""
        wizard = super().create(vals)
        if wizard.location_type and wizard.final_weight > 0:
            wizard._calculate_delivery_charges()
        return wizard

    def _calculate_delivery_charges(self):
        """Calculate delivery charges based on location and weight"""
        if not self.location_type or not self.final_weight:
            return

        # Get pricing from pathao pricing model (universal pricing)
        pricing_model = self.env['courier.pricing']

        try:
            pricing_result = pricing_model.calculate_courier_delivery_price(
                location_type=self.location_type,
                weight=self.final_weight,
                cod_amount=self.final_cod
            )

            if pricing_result.get('rule_found'):
                breakdown = pricing_result.get('breakdown', {})
                self.base_price = breakdown.get('base_price', 0)
                self.weight_charge = breakdown.get('weight_charge', 0)
                self.cod_charge = breakdown.get('cod_charge', 0)
                # Total delivery charge = base + weight (COD charge tracked separately)
                self.total_delivery_charge = self.base_price + self.weight_charge
            else:
                # No pricing rule found, use default calculation
                base_price = 60 if self.location_type == 'inside_dhaka' else 100 if self.location_type == 'outside_dhaka' else 80
                weight_charge = max(0, (self.final_weight - 2.0)) * (15 if self.location_type == 'inside_dhaka' else 25 if self.location_type == 'outside_dhaka' else 20)
                cod_charge = self.final_cod * 0.01

                self.base_price = base_price
                self.weight_charge = weight_charge
                self.cod_charge = cod_charge
                # Total delivery charge = base + weight (COD charge tracked separately)
                self.total_delivery_charge = base_price + weight_charge

        except Exception as e:
            import logging
            _logger = logging.getLogger(__name__)
            _logger.error(f"Error calculating delivery charges: {e}")
            # Fallback calculation
            self.base_price = 60
            self.weight_charge = 0
            self.cod_charge = 0
            self.total_delivery_charge = 60

    def action_apply_delivery_charge(self):
        """Apply calculated delivery charge to sale order"""
        # Force calculation if not done
        if not self.total_delivery_charge:
            if self.location_type and self.final_weight > 0:
                self._calculate_delivery_charges()

            # Still no charge? Show error
            if not self.total_delivery_charge:
                raise ValidationError(_("Unable to calculate delivery charges. Please check location type, weight, and pricing rules."))

        # Find or create delivery product
        delivery_product = self.env['product.product'].search([
            ('name', '=', 'Delivery Charge'),
            ('type', '=', 'service')
        ], limit=1)

        if not delivery_product:
            delivery_product = self.env['product.product'].create({
                'name': 'Delivery Charge',
                'type': 'service',
                'categ_id': self.env.ref('delivery.product_category_deliveries', raise_if_not_found=False).id or 1,
                'list_price': 0,
                'purchase_ok': False,
                'sale_ok': True,
            })

        # Remove existing delivery lines
        existing_delivery = self.order_id.order_line.filtered(lambda line: line.is_delivery)
        if existing_delivery:
            existing_delivery.unlink()

        # Add new delivery line
        self.order_id.order_line.create({
            'order_id': self.order_id.id,
            'product_id': delivery_product.id,
            'name': f'Delivery Charge - {dict(self._fields["location_type"].selection)[self.location_type]}',
            'product_uom_qty': 1,
            'price_unit': self.total_delivery_charge,
            'is_delivery': True,
        })

        # Log COD charges separately for tracking
        if self.cod_charge > 0:
            self.env['delivery.cod.log'].create({
                'order_id': self.order_id.id,
                'cod_amount': self.final_cod,
                'cod_charge': self.cod_charge,
                'cod_percentage': self.cod_charge / self.final_cod * 100 if self.final_cod > 0 else 0,
                'location_type': self.location_type,
                'notes': f'COD charge calculated for {dict(self._fields["location_type"].selection)[self.location_type]} delivery'
            })

        # Post message to chatter
        message = f"""
🚚 Delivery Charge Applied

📍 Location: {dict(self._fields['location_type'].selection)[self.location_type]}
⚖️ Weight: {self.final_weight:.2f} KG
📦 Quantity: {self.total_qty:.0f} items
💰 COD Amount: ৳{self.final_cod:.2f}

💵 Delivery Charges:
• Base Price: ৳{self.base_price:.2f}
• Weight Charge: ৳{self.weight_charge:.2f}

💳 Total Delivery Charge: ৳{self.total_delivery_charge:.2f}

📊 COD Tracking (Separate):
• COD Charge: ৳{self.cod_charge:.2f} (tracked for future reference)
        """

        self.order_id.message_post(
            body=message,
            subject="Delivery Charge Applied",
            message_type='comment'
        )

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Delivery Charge Applied'),
                'message': _('Delivery charge of ৳%.2f has been added to the order.') % self.total_delivery_charge,
                'type': 'success',
            }
        }

    def action_calculate_charges(self):
        """Manual action to calculate delivery charges"""
        # Ensure we have pricing data
        pricing_rules = self.env['courier.pricing'].search([('location_type', '=', self.location_type)], limit=1)
        if not pricing_rules:
            # Load default pricing if none exists
            self.env['courier.pricing'].load_default_courier_pricing_data()

        self._calculate_delivery_charges()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Charges Calculated'),
                'message': _('Delivery charges calculated: ৳%.2f') % self.total_delivery_charge,
                'type': 'success',
            }
        }

    @api.model
    def default_get(self, fields_list):
        """Set default values from context"""
        defaults = super().default_get(fields_list)

        if self.env.context.get('active_model') == 'sale.order':
            order_id = self.env.context.get('active_id')
            if order_id:
                defaults['order_id'] = order_id

                # Auto-detect location from order address
                order = self.env['sale.order'].browse(order_id)
                if order.partner_shipping_id or order.partner_id:
                    partner = order.partner_shipping_id or order.partner_id
                    address = (partner.street or '') + ' ' + (partner.city or '')

                    location_type = self._detect_location_from_address(address.lower())
                    defaults['location_type'] = location_type

        return defaults

    def _detect_location_from_address(self, address):
        """Detect location type from address"""
        # Suburban areas
        suburban_areas = ['gazipur', 'keraniganj', 'keranigong', 'narayangong', 'narayanganj', 'savar']
        if any(area in address for area in suburban_areas):
            return 'suburban'

        # Dhaka detection
        dhaka_keywords = ['dhaka', 'ঢাকা', 'dhanmondi', 'gulshan', 'uttara', 'motijheel', 'wari', 'banani', 'bashundhara']
        if any(word in address for word in dhaka_keywords):
            return 'inside_dhaka'

        # Default to outside dhaka
        return 'outside_dhaka'