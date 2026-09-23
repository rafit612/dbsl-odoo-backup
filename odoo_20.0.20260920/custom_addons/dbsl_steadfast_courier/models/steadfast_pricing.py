from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class SteadfastPricing(models.Model):
    _name = 'steadfast.pricing'
    _description = 'Steadfast Delivery Pricing Structure'
    _order = 'zone_from, zone_to, category, service_type, weight_min'

    name = fields.Char(string='Name', compute='_compute_name', store=True)

    # Zone Configuration
    zone_from = fields.Selection([
        ('dhaka_city', 'Dhaka City'),
        ('chittagong_city', 'Chittagong City'),
        ('sylhet_city', 'Sylhet City'),
        ('rajshahi_city', 'Rajshahi City'),
        ('khulna_city', 'Khulna City'),
        ('barisal_city', 'Barisal City'),
        ('rangpur_city', 'Rangpur City'),
        ('mymensingh_city', 'Mymensingh City'),
        ('other_city', 'Other City'),
    ], string='From Zone', required=True)

    zone_to = fields.Selection([
        ('same_city', 'Same City'),
        ('dhaka_city', 'Dhaka City'),
        ('dhaka_sub_urban', 'Dhaka Sub Urban'),
        ('outside_dhaka', 'Outside Dhaka'),
        ('chittagong_city', 'Chittagong City'),
        ('chittagong_sub_urban', 'Chittagong Sub Urban'),
        ('outside_chittagong', 'Outside Chittagong'),
        ('sylhet_city', 'Sylhet City'),
        ('sylhet_sub_urban', 'Sylhet Sub Urban'),
        ('outside_sylhet', 'Outside Sylhet'),
        ('other_major_city', 'Other Major City'),
        ('other_sub_urban', 'Other Sub Urban'),
        ('outside_major_city', 'Outside Major City'),
    ], string='To Zone', required=True)

    # Item and Service Configuration
    category = fields.Selection([
        ('regular_document', 'Regular/Document'),
        ('book', 'Book'),
        ('fragile', 'Fragile'),
        ('liquid', 'Liquid'),
        ('other', 'Other'),
    ], string='Item Category', required=True, default='regular_document')

    service_type = fields.Selection([
        ('regular', 'Regular'),
        ('same_day', 'Same Day'),
        ('express', 'Express'),
        ('pickup_drop', 'Pick & Drop'),
    ], string='Service Type', required=True, default='regular')

    # Weight and Pricing
    weight_min = fields.Float(string='Min Weight (KG)', required=True, default=0.0)
    weight_max = fields.Float(string='Max Weight (KG)', required=True, default=999.0)
    base_price = fields.Float(string='Base Price (BDT)', required=True)

    # Additional Charges
    cod_charge_percent = fields.Float(string='COD Charge (%)', default=1.0,
                                      help="Cash on Delivery charge percentage")
    min_cod_charge = fields.Float(string='Min COD Charge (BDT)', default=10.0)
    pickup_charge = fields.Float(string='Pickup Charge (BDT)', default=80.0,
                                help="Minimum pickup and drop service charge")

    # System Configuration
    active = fields.Boolean(string='Active', default=True)
    company_id = fields.Many2one('res.company', string='Company',
                                default=lambda self: self.env.company)
    config_id = fields.Many2one('steadfast.configuration', string='Steadfast Configuration',
                               help="Link to specific Steadfast configuration")

    @api.depends('zone_from', 'zone_to', 'category', 'service_type', 'weight_min', 'weight_max')
    def _compute_name(self):
        for record in self:
            try:
                zone_from_dict = dict(record._fields['zone_from'].selection)
                zone_to_dict = dict(record._fields['zone_to'].selection)
                category_dict = dict(record._fields['category'].selection)
                service_type_dict = dict(record._fields['service_type'].selection)

                zone_from_name = zone_from_dict.get(record.zone_from, record.zone_from or 'Not Set')
                zone_to_name = zone_to_dict.get(record.zone_to, record.zone_to or 'Not Set')
                category_name = category_dict.get(record.category, record.category or 'Not Set')
                service_type_name = service_type_dict.get(record.service_type, record.service_type or 'Not Set')

                record.name = f"{zone_from_name} → {zone_to_name} | {category_name} | {service_type_name} | {record.weight_min or 0}-{record.weight_max or 0}kg"
            except Exception:
                record.name = "New Pricing Rule"

    @api.constrains('weight_min', 'weight_max')
    def _check_weight_range(self):
        for record in self:
            if record.weight_min >= record.weight_max:
                raise ValidationError(_("Minimum weight must be less than maximum weight."))
            if record.weight_min < 0:
                raise ValidationError(_("Weight cannot be negative."))

    @api.model
    def calculate_delivery_price(self, from_zone, to_zone, category, service_type, weight, cod_amount=0):
        """Calculate delivery price based on parameters"""

        # Find matching pricing rule
        domain = [
            ('zone_from', '=', from_zone),
            ('zone_to', '=', to_zone),
            ('category', '=', category),
            ('service_type', '=', service_type),
            ('weight_min', '<=', weight),
            ('weight_max', '>=', weight),
            ('active', '=', True),
        ]

        pricing_rule = self.search(domain, limit=1)

        if not pricing_rule:
            # Fallback: try same city delivery if zones don't match exactly
            fallback_domain = [
                ('zone_from', '=', from_zone),
                ('zone_to', '=', 'same_city'),
                ('category', '=', category),
                ('service_type', '=', service_type),
                ('weight_min', '<=', weight),
                ('weight_max', '>=', weight),
                ('active', '=', True),
            ]
            pricing_rule = self.search(fallback_domain, limit=1)

        if not pricing_rule:
            # Ultimate fallback: default pricing
            return {
                'base_price': 100.0,
                'cod_charge': max(cod_amount * 0.01, 10.0) if cod_amount > 0 else 0.0,
                'pickup_charge': 80.0,
                'total_price': 100.0 + max(cod_amount * 0.01, 10.0) if cod_amount > 0 else 100.0,
                'rule_found': False,
                'message': _('No pricing rule found. Using default pricing.')
            }

        # Calculate charges
        base_price = pricing_rule.base_price
        cod_charge = 0.0
        if cod_amount > 0:
            cod_charge = max(cod_amount * (pricing_rule.cod_charge_percent / 100), pricing_rule.min_cod_charge)

        pickup_charge = pricing_rule.pickup_charge if service_type == 'pickup_drop' else 0.0
        total_price = base_price + cod_charge + pickup_charge

        return {
            'base_price': base_price,
            'cod_charge': cod_charge,
            'pickup_charge': pickup_charge,
            'total_price': total_price,
            'rule_found': True,
            'pricing_rule_id': pricing_rule.id,
            'message': _('Price calculated using pricing rule: %s') % pricing_rule.name
        }

    @api.model
    def calculate_dynamic_pricing(self, weight, base_rule):
        """Calculate pricing for weights beyond defined ranges using progression formula"""
        if weight <= base_rule.weight_max:
            return base_rule.base_price

        # Calculate price progression for higher weights
        weight_diff = weight - base_rule.weight_max
        weight_bands = weight_diff // 5  # Every 5kg band
        price_increase = weight_bands * 20  # 20 BDT increase per 5kg band

        return base_rule.base_price + price_increase

    @api.model
    def detect_zone_from_address(self, address, city=None):
        """Detect delivery zone from address"""
        if not address and not city:
            return 'other_city'

        text = (address or '').lower() + ' ' + (city or '').lower()

        # Dhaka sub-urban areas detection first (specific check)
        dhaka_suburban_areas = [
            'savar', 'keraniganj', 'damrai', 'dohar', 'nobabganj', 'ashulia',
            'birulia', 'hasnabad', 'jinjira', 'tegharia', 'jhilmil', 'tongi',
            'gazipur', 'fatullah', 'siddhirganj', 'narayanganj'
        ]

        if any(area in text for area in dhaka_suburban_areas):
            return 'dhaka_sub_urban'

        # Major cities detection
        if any(word in text for word in ['dhaka', 'ঢাকা']):
            return 'dhaka_city'
        elif any(word in text for word in ['chittagong', 'chattogram', 'চট্টগ্রাম']):
            return 'chittagong_city'
        elif any(word in text for word in ['sylhet', 'সিলেট']):
            return 'sylhet_city'
        elif any(word in text for word in ['rajshahi', 'রাজশাহী']):
            return 'rajshahi_city'
        elif any(word in text for word in ['khulna', 'খুলনা']):
            return 'khulna_city'
        elif any(word in text for word in ['barisal', 'barishal', 'বরিশাল']):
            return 'barisal_city'
        elif any(word in text for word in ['rangpur', 'রংপুর']):
            return 'rangpur_city'
        elif any(word in text for word in ['mymensingh', 'ময়মনসিংহ']):
            return 'mymensingh_city'
        else:
            return 'other_city'

    @api.model
    def get_zone_mapping(self, from_zone, to_zone):
        """Map zones for pricing calculation"""
        # If same city, return same_city for to_zone
        if from_zone == to_zone:
            return from_zone, 'same_city'

        # If from Dhaka to other zones
        if from_zone == 'dhaka_city':
            if to_zone in ['chittagong_city', 'sylhet_city', 'rajshahi_city', 'khulna_city', 'barisal_city', 'rangpur_city', 'mymensingh_city']:
                return from_zone, 'outside_dhaka'
            elif to_zone == 'dhaka_sub_urban':
                return from_zone, 'dhaka_sub_urban'

        # Default mapping
        return from_zone, to_zone

    @api.model
    def load_default_pricing_data(self):
        """Load comprehensive pricing structure based on Steadfast official rates"""

        # Base cities that follow same-city pricing patterns
        base_cities = [
            'dhaka_city', 'chittagong_city', 'sylhet_city', 'rajshahi_city',
            'khulna_city', 'barisal_city', 'rangpur_city', 'mymensingh_city'
        ]

        default_pricing = []

        # Generate pricing for all cities with same-city delivery (like Dhaka → Dhaka pattern)
        for city in base_cities:
            # Same City - Regular/Document - Regular Service
            default_pricing.extend([
                (city, 'same_city', 'regular_document', 'regular', 0.1, 0.15, 50),
                (city, 'same_city', 'regular_document', 'regular', 0.16, 0.5, 60),
                (city, 'same_city', 'regular_document', 'regular', 0.51, 1.0, 70),
                (city, 'same_city', 'regular_document', 'regular', 1.1, 2.0, 90),
                (city, 'same_city', 'regular_document', 'regular', 2.1, 3.0, 110),
                (city, 'same_city', 'regular_document', 'regular', 3.1, 4.0, 130),
                (city, 'same_city', 'regular_document', 'regular', 4.1, 5.0, 150),
            ])

            # Same City - Regular/Document - Same Day Service
            default_pricing.extend([
                (city, 'same_city', 'regular_document', 'same_day', 0.15, 1.0, 100),
                (city, 'same_city', 'regular_document', 'same_day', 1.1, 2.0, 120),
                (city, 'same_city', 'regular_document', 'same_day', 2.1, 3.0, 140),
                (city, 'same_city', 'regular_document', 'same_day', 3.1, 4.0, 160),
                (city, 'same_city', 'regular_document', 'same_day', 4.1, 5.0, 180),
                (city, 'same_city', 'regular_document', 'same_day', 5.1, 6.0, 200),
            ])

            # Same City - Book Category
            default_pricing.extend([
                (city, 'same_city', 'book', 'regular', 0.15, 1.0, 50),
                (city, 'same_city', 'book', 'same_day', 0.15, 1.0, 50),
                (city, 'same_city', 'book', 'regular', 1.1, 2.0, 70),
                (city, 'same_city', 'book', 'regular', 2.1, 3.0, 90),
            ])

        # Dhaka City to Outside Dhaka - Regular/Document
        default_pricing.extend([
            ('dhaka_city', 'outside_dhaka', 'regular_document', 'regular', 0.15, 0.50, 110),
            ('dhaka_city', 'outside_dhaka', 'regular_document', 'regular', 0.51, 1.0, 130),
            ('dhaka_city', 'outside_dhaka', 'regular_document', 'regular', 1.1, 2.0, 150),
            ('dhaka_city', 'outside_dhaka', 'regular_document', 'regular', 2.1, 3.0, 170),
            ('dhaka_city', 'outside_dhaka', 'regular_document', 'regular', 3.1, 4.0, 190),
            ('dhaka_city', 'outside_dhaka', 'regular_document', 'regular', 4.1, 5.0, 210),
        ])

        # Dhaka City to Dhaka Sub Urban - Regular/Document
        default_pricing.extend([
            ('dhaka_city', 'dhaka_sub_urban', 'regular_document', 'regular', 0.15, 1.0, 100),
            ('dhaka_city', 'dhaka_sub_urban', 'regular_document', 'regular', 1.1, 2.0, 120),
            ('dhaka_city', 'dhaka_sub_urban', 'regular_document', 'regular', 2.1, 3.0, 140),
            ('dhaka_city', 'dhaka_sub_urban', 'regular_document', 'regular', 3.1, 4.0, 160),
            ('dhaka_city', 'dhaka_sub_urban', 'regular_document', 'regular', 4.1, 5.0, 180),
        ])

        # Outside Dhaka Book Category
        default_pricing.extend([
            ('dhaka_city', 'outside_dhaka', 'book', 'regular', 0.15, 0.50, 90),
            ('dhaka_city', 'outside_dhaka', 'book', 'regular', 0.51, 1.0, 90),
            ('dhaka_city', 'outside_dhaka', 'book', 'regular', 1.1, 2.0, 110),
            ('dhaka_city', 'outside_dhaka', 'book', 'regular', 2.1, 3.0, 130),
        ])

        # Weight ranges for higher weights (dynamic calculation base)
        weight_ranges = [
            (5.1, 10.0), (10.1, 15.0), (15.1, 20.0), (20.1, 25.0),
            (25.1, 30.0), (30.1, 40.0), (40.1, 50.0), (50.1, 75.0),
            (75.1, 100.0), (100.1, 150.0), (150.1, 200.0), (200.1, 300.0)
        ]

        # Generate higher weight pricing for same city delivery
        for city in base_cities:
            base_price = 150  # Starting price for higher weights
            for i, (min_weight, max_weight) in enumerate(weight_ranges):
                # Regular service - increase by 20 BDT per range
                price_regular = base_price + (i * 20)
                # Same day service - 50% more than regular
                price_same_day = price_regular + 50

                default_pricing.extend([
                    (city, 'same_city', 'regular_document', 'regular', min_weight, max_weight, price_regular),
                    (city, 'same_city', 'regular_document', 'same_day', min_weight, max_weight, price_same_day),
                    (city, 'same_city', 'book', 'regular', min_weight, max_weight, price_regular - 20),
                ])

        # Generate higher weight pricing for outside delivery
        base_price_outside = 230  # Starting price for outside delivery higher weights
        for i, (min_weight, max_weight) in enumerate(weight_ranges):
            price_outside = base_price_outside + (i * 30)  # Increase by 30 BDT per range
            default_pricing.extend([
                ('dhaka_city', 'outside_dhaka', 'regular_document', 'regular', min_weight, max_weight, price_outside),
                ('dhaka_city', 'outside_dhaka', 'book', 'regular', min_weight, max_weight, price_outside - 30),
            ])

        for pricing_data in default_pricing:
            zone_from, zone_to, category, service_type, weight_min, weight_max, base_price = pricing_data

            existing = self.search([
                ('zone_from', '=', zone_from),
                ('zone_to', '=', zone_to),
                ('category', '=', category),
                ('service_type', '=', service_type),
                ('weight_min', '=', weight_min),
                ('weight_max', '=', weight_max),
            ])

            if not existing:
                self.create({
                    'zone_from': zone_from,
                    'zone_to': zone_to,
                    'category': category,
                    'service_type': service_type,
                    'weight_min': weight_min,
                    'weight_max': weight_max,
                    'base_price': base_price,
                })