# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class CourierPricing(models.Model):
    _name = 'courier.pricing'
    _description = 'Universal Courier Delivery Pricing Structure'
    _order = 'location_type, weight_min'

    name = fields.Char(string='Name', compute='_compute_name', store=True)

    # Location Configuration (Simplified)
    location_type = fields.Selection([
        ('inside_dhaka', 'Inside Dhaka'),
        ('outside_dhaka', 'Outside Dhaka'),
        ('suburban', 'Suburban (Gazipur, Keranigong, Narayangong, Savar)'),
    ], string='Location Type', required=True)

    # Weight Configuration
    weight_min = fields.Float(string='Min Weight (KG)', required=True, default=0.0)
    weight_max = fields.Float(string='Max Weight (KG)', required=True, default=999.0)

    # Pricing
    base_price = fields.Float(string='Base Price (BDT)', required=True)
    price_per_kg = fields.Float(string='Price per KG after 2KG (BDT)', default=0.0,
                               help="Additional charge per KG after 2KG weight")

    # Additional Charges
    cod_charge_percent = fields.Float(string='COD Charge (%)', default=1.0,
                                     help="1% Cash on Delivery Fee May Apply")
    return_fee_percent = fields.Float(string='Return Fee (%)', default=50.0,
                                     help="Return fee (50% of delivery fee) may apply")

    # System Configuration
    active = fields.Boolean(string='Active', default=True)
    company_id = fields.Many2one('res.company', string='Company',
                                default=lambda self: self.env.company)
    config_id = fields.Many2one('pathao.configuration', string='Configuration',
                               help="Link to specific courier configuration (optional)")

    @api.depends('location_type', 'weight_min', 'weight_max', 'base_price')
    def _compute_name(self):
        for record in self:
            try:
                location_dict = dict(record._fields['location_type'].selection)
                location_name = location_dict.get(record.location_type, record.location_type or 'Not Set')

                record.name = f"{location_name} | {record.weight_min or 0}-{record.weight_max or 0}kg | {record.base_price or 0} BDT"
            except Exception:
                record.name = "New Courier Pricing Rule"

    @api.constrains('weight_min', 'weight_max')
    def _check_weight_range(self):
        for record in self:
            if record.weight_min >= record.weight_max:
                raise ValidationError(_("Minimum weight must be less than maximum weight."))
            if record.weight_min < 0:
                raise ValidationError(_("Weight cannot be negative."))

    @api.model
    def calculate_courier_delivery_price(self, location_type, weight, cod_amount=0):
        """Calculate courier delivery price based on simplified parameters"""

        # Find matching pricing rule
        domain = [
            ('location_type', '=', location_type),
            ('weight_min', '<=', weight),
            ('weight_max', '>=', weight),
            ('active', '=', True),
        ]

        pricing_rule = self.search(domain, limit=1)

        if not pricing_rule:
            # Default pricing if no rule found
            return {
                'base_price': 60.0,
                'weight_charge': 0.0,
                'cod_charge': max(cod_amount * 0.01, 10.0) if cod_amount > 0 else 0.0,
                'total_price': 60.0 + (max(cod_amount * 0.01, 10.0) if cod_amount > 0 else 0.0),
                'rule_found': False,
                'message': _('No pricing rule found. Using default pricing.')
            }

        # Calculate base price
        base_price = pricing_rule.base_price
        weight_charge = 0.0

        # Calculate additional weight charge (after 2KG)
        if weight > 2.0 and pricing_rule.price_per_kg > 0:
            extra_weight = weight - 2.0
            weight_charge = extra_weight * pricing_rule.price_per_kg

        # Calculate COD charge (1% Cash On Delivery Fee May Apply)
        cod_charge = 0.0
        if cod_amount > 0:
            cod_charge = cod_amount * (pricing_rule.cod_charge_percent / 100)

        total_price = base_price + weight_charge + cod_charge

        return {
            'base_price': base_price,
            'weight_charge': weight_charge,
            'cod_charge': cod_charge,
            'total_price': total_price,
            'rule_found': True,
            'pricing_rule_id': pricing_rule.id,
            'message': _('Price calculated using pricing rule: %s') % pricing_rule.name,
            'breakdown': {
                'base_price': base_price,
                'weight_charge': weight_charge,
                'cod_charge': cod_charge,
                'return_fee_info': f"Return fee: {pricing_rule.return_fee_percent}% of delivery fee may apply"
            }
        }

    @api.model
    def detect_location_type_from_address(self, address, city=None):
        """Detect location type from address"""
        if not address and not city:
            return 'outside_dhaka'

        text = (address or '').lower() + ' ' + (city or '').lower()

        # Suburban areas detection (Gazipur, Keranigong, Narayangong, Savar)
        suburban_areas = ['gazipur', 'keraniganj', 'keranigong', 'narayangong', 'narayanganj', 'savar']

        if any(area in text for area in suburban_areas):
            return 'suburban'

        # Dhaka detection
        if any(word in text for word in ['dhaka', 'ঢাকা', 'dhanmondi', 'gulshan', 'uttara', 'motijheel', 'wari']):
            return 'inside_dhaka'

        # Default to outside dhaka
        return 'outside_dhaka'

    @api.model
    def load_default_courier_pricing_data(self):
        """Load simplified courier pricing structure"""

        default_pricing = [
            # Inside Dhaka
            ('inside_dhaka', 0.1, 2.0, 60, 15),  # Base 60 BDT, 15 BDT per kg after 2kg
            ('inside_dhaka', 2.1, 5.0, 60, 15),
            ('inside_dhaka', 5.1, 10.0, 60, 15),
            ('inside_dhaka', 10.1, 20.0, 60, 15),
            ('inside_dhaka', 20.1, 50.0, 60, 15),

            # Outside Dhaka
            ('outside_dhaka', 0.1, 2.0, 100, 25),  # Base 100 BDT, 25 BDT per kg after 2kg
            ('outside_dhaka', 2.1, 5.0, 100, 25),
            ('outside_dhaka', 5.1, 10.0, 100, 25),
            ('outside_dhaka', 10.1, 20.0, 100, 25),
            ('outside_dhaka', 20.1, 50.0, 100, 25),

            # Suburban (Gazipur, Keranigong, Narayangong, Savar)
            ('suburban', 0.1, 2.0, 80, 20),  # Base 80 BDT, 20 BDT per kg after 2kg
            ('suburban', 2.1, 5.0, 80, 20),
            ('suburban', 5.1, 10.0, 80, 20),
            ('suburban', 10.1, 20.0, 80, 20),
            ('suburban', 20.1, 50.0, 80, 20),

            # Same Day Delivery
            ('same_day', 0.1, 2.0, 120, 15),  # Base 120 BDT, 15 BDT per kg after 2kg
            ('same_day', 2.1, 5.0, 120, 15),
            ('same_day', 5.1, 10.0, 120, 15),
            ('same_day', 10.1, 20.0, 120, 15),
            ('same_day', 20.1, 50.0, 120, 15),
        ]

        for pricing_data in default_pricing:
            location_type, weight_min, weight_max, base_price, price_per_kg = pricing_data

            existing = self.search([
                ('location_type', '=', location_type),
                ('weight_min', '=', weight_min),
                ('weight_max', '=', weight_max),
            ])

            if not existing:
                self.create({
                    'location_type': location_type,
                    'weight_min': weight_min,
                    'weight_max': weight_max,
                    'base_price': base_price,
                    'price_per_kg': price_per_kg,
                    'cod_charge_percent': 1.0,  # 1% COD charge
                    'return_fee_percent': 50.0,  # 50% return fee
                })

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'message': _('Universal delivery pricing data loaded successfully!'),
                'type': 'success',
                'sticky': False,
            }
        }

    def action_quick_price_adjustment(self):
        """Quick adjustment for all pricing rules"""
        return {
            'type': 'ir.actions.act_window',
            'name': _('Quick Price Adjustment'),
            'res_model': 'delivery.price.adjustment.wizard',
            'view_mode': 'form',
            'target': 'new',
        }