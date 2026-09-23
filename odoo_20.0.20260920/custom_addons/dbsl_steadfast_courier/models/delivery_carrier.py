from odoo import models, fields, api, _
from odoo.exceptions import UserError


class DeliveryCarrier(models.Model):
    _inherit = 'delivery.carrier'

    # Add courier types to delivery types
    delivery_type = fields.Selection(selection_add=[
        ('universal_bd', 'Universal Bangladesh Delivery')
    ], ondelete={'universal_bd': 'set default'})

    # Steadfast specific fields
    steadfast_config_id = fields.Many2one(
        'steadfast.configuration',
        string='Steadfast Configuration',
        help="Steadfast API configuration to use for this delivery method"
    )
    steadfast_base_price = fields.Float(
        string='Base Price',
        default=60.0,
        help="Fixed delivery charge for all orders"
    )
    steadfast_per_kg_price = fields.Float(
        string='Per KG Price',
        default=10.0,
        help="Additional charge per kilogram of total weight"
    )
    steadfast_cod_charge = fields.Float(
        string='COD Charge (%)',
        default=1.0,
        help="Percentage charge for Cash on Delivery orders"
    )
    steadfast_min_cod_charge = fields.Float(
        string='Min COD Charge',
        default=10.0,
        help="Minimum COD charge amount"
    )
    steadfast_delivery_type = fields.Selection([
        ('0', 'Home Delivery'),
        ('1', 'Point Delivery/Hub Pickup')
    ], string='Delivery Type', default='0')
    steadfast_service_areas = fields.Text(
        string='Service Areas',
        default='Dhaka, Chittagong, Sylhet, Rajshahi, Khulna, Barisal, Rangpur, Mymensingh',
        help="Comma-separated list of areas where this delivery method is available"
    )

    # Pathao specific fields
    pathao_config_id = fields.Many2one(
        'pathao.configuration',
        string='Pathao Configuration',
        help="Pathao API configuration to use for this delivery method"
    )
    pathao_store_id = fields.Many2one(
        'pathao.store',
        string='Pathao Store',
        help="Default Pathao store for pickups"
    )
    pathao_item_type = fields.Selection([
        ('1', 'Document'),
        ('2', 'Parcel')
    ], string='Item Type', default='2', help="Type of items being shipped")
    pathao_delivery_type = fields.Selection([
        ('48', 'Normal Delivery'),
        ('12', 'On Demand Delivery')
    ], string='Delivery Type', default='48', help="Delivery service level")
    pathao_service_areas = fields.Text(
        string='Service Areas',
        default='Dhaka, Chittagong, Sylhet, Rajshahi, Khulna, Barisal, Rangpur, Mymensingh',
        help="Comma-separated list of areas where this delivery method is available"
    )

    # Pathao pricing configuration
    pathao_base_price = fields.Float(string='Base Delivery Price', default=60.0,
                                    help="Base delivery price for Pathao")
    pathao_per_kg_price = fields.Float(string='Price per KG', default=10.0,
                                      help="Additional price per kilogram")
    pathao_cod_charge = fields.Float(string='COD Charge (%)', default=1.0,
                                    help="COD charge percentage")
    pathao_min_cod_charge = fields.Float(string='Minimum COD Charge', default=10.0,
                                        help="Minimum COD charge amount")

    # RedX specific fields
    redx_config_id = fields.Many2one(
        'redx.configuration',
        string='RedX Configuration',
        help="RedX API configuration to use for this delivery method"
    )
    redx_pickup_store_id = fields.Many2one(
        'redx.pickup.store',
        string='Default Pickup Store',
        help="Default pickup store for RedX deliveries"
    )
    redx_service_areas = fields.Text(
        string='Service Areas',
        default='Dhaka, Chittagong, Sylhet, Rajshahi, Khulna, Barisal, Rangpur, Mymensingh',
        help="Comma-separated list of areas where this delivery method is available"
    )

    # RedX pricing configuration
    redx_base_price = fields.Float(string='Base Delivery Price (1kg)', default=65.0,
                                  help="Base delivery price for RedX (1kg) - Inside Dhaka")
    redx_per_kg_price = fields.Float(string='Price per Additional KG', default=15.0,
                                    help="Additional price per kilogram (2kg: +15, 3kg: +30)")
    redx_cod_charge = fields.Float(string='COD Charge (%)', default=0.0,
                                  help="COD charge percentage")
    redx_min_cod_charge = fields.Float(string='Minimum COD Charge', default=0.0,
                                      help="Minimum COD charge amount")
    redx_outside_dhaka_charge = fields.Float(string='Outside Dhaka Additional Charge', default=35.0,
                                            help="Additional charge for outside Dhaka deliveries")
    redx_suburban_charge = fields.Float(string='Suburban Additional Charge', default=15.0,
                                       help="Additional charge for suburban deliveries")

    # Store-based pricing configuration
    use_store_based_pricing = fields.Boolean(
        string='Use Store-Based Pricing',
        default=True,
        help="Use store location to determine inside/outside city pricing"
    )
    store_based_inside_city_price = fields.Float(
        string='Inside City Price',
        help="Base price when customer and store are in same city"
    )
    store_based_outside_city_price = fields.Float(
        string='Outside City Price',
        help="Base price when customer is outside store city"
    )
    store_based_suburban_price = fields.Float(
        string='Suburban Price',
        help="Base price for suburban areas"
    )
    store_based_per_kg_price = fields.Float(
        string='Per KG Price',
        default=10.0,
        help="Additional charge per kilogram above 1kg"
    )

    def _compute_can_generate_return(self):
        super(DeliveryCarrier, self)._compute_can_generate_return()
        for carrier in self:
            if carrier.delivery_type in ['steadfast', 'pathao', 'redx']:
                carrier.can_generate_return = True

    @api.onchange('delivery_type')
    def _onchange_delivery_type_courier(self):
        """Set default values when courier services are selected"""
        if self.delivery_type == 'steadfast':
            if not self.name or self.name == 'Delivery':
                self.name = 'Steadfast Courier'
            # Set default store-based prices for Steadfast
            if self.use_store_based_pricing and not self.store_based_inside_city_price:
                self.store_based_inside_city_price = 60.0
                self.store_based_outside_city_price = 100.0
                self.store_based_suburban_price = 80.0
        elif self.delivery_type == 'pathao':
            if not self.name or self.name == 'Delivery':
                self.name = 'Pathao Courier'
            # Set default store-based prices for Pathao
            if self.use_store_based_pricing and not self.store_based_inside_city_price:
                self.store_based_inside_city_price = 60.0
                self.store_based_outside_city_price = 100.0
                self.store_based_suburban_price = 80.0
        elif self.delivery_type == 'redx':
            if not self.name or self.name == 'Delivery':
                self.name = 'RedX Courier'
            # Set default store-based prices for RedX
            if self.use_store_based_pricing and not self.store_based_inside_city_price:
                self.store_based_inside_city_price = 70.0
                self.store_based_outside_city_price = 110.0
                self.store_based_suburban_price = 90.0

    @api.onchange('pathao_config_id')
    def _onchange_pathao_config(self):
        """Update default store when configuration changes"""
        if self.pathao_config_id:
            self.pathao_store_id = self.pathao_config_id.default_store_id

    @api.onchange('redx_config_id')
    def _onchange_redx_config(self):
        """Update default pickup store when configuration changes"""
        if self.redx_config_id:
            # Find first available pickup store for this config
            default_pickup_store = self.env['redx.pickup.store'].search([
                ('config_id', '=', self.redx_config_id.id)
            ], limit=1)
            if default_pickup_store:
                self.redx_pickup_store_id = default_pickup_store

    def _normalize_city_name(self, city_name):
        """
        Normalize city name to handle Bangla, English, and phonetic variations
        Returns standardized English city name or original if not found
        """
        if not city_name:
            return ''

        city_lower = city_name.lower().strip()

        # Bangladesh city name mappings (English, Bangla, phonetic variations)
        city_mappings = {
            'dhaka': ['dhaka', 'daka', 'ঢাকা', 'dhakā', 'dháka'],
            'chittagong': ['chittagong', 'chattogram', 'চট্টগ্রাম', 'chittagang', 'chattagam'],
            'sylhet': ['sylhet', 'silet', 'সিলেট', 'sylet', 'silhet'],
            'rajshahi': ['rajshahi', 'রাজশাহী', 'rajsahi', 'razshahi'],
            'khulna': ['khulna', 'খুলনা', 'kulna', 'khulnā'],
            'barisal': ['barisal', 'barishal', 'বরিশাল', 'borishal', 'barishāl'],
            'rangpur': ['rangpur', 'রংপুর', 'rongpur', 'rangpūr'],
            'mymensingh': ['mymensingh', 'ময়মনসিংহ', 'moymonsingh', 'maimansingh'],
            'comilla': ['comilla', 'কুমিল্লা', 'kumilla', 'cumilla'],
            'gazipur': ['gazipur', 'গাজীপুর', 'gajipur', 'gazipūr'],
            'narayanganj': ['narayanganj', 'নারায়ণগঞ্জ', 'narayangonj', 'nārāyanganj'],
            'savar': ['savar', 'সাভার', 'sabhar', 'sāvār'],
            'jessore': ['jessore', 'jashore', 'যশোর', 'jessor', 'jashōre'],
            'bogura': ['bogura', 'bogra', 'বগুড়া', 'boguŗā'],
            'dinajpur': ['dinajpur', 'দিনাজপুর', 'dinājpūr'],
            'pabna': ['pabna', 'পাবনা', 'pabnā'],
            'sirajganj': ['sirajganj', 'sirajgonj', 'সিরাজগঞ্জ', 'sirājganj'],
            'tangail': ['tangail', 'টাঙ্গাইল', 'tangāil'],
            'manikganj': ['manikganj', 'মানিকগঞ্জ', 'manikgonj', 'mānikganj'],
            'faridpur': ['faridpur', 'ফরিদপুর', 'foridpur', 'farīdpūr'],
            'kushtia': ['kushtia', 'কুষ্টিয়া', 'kushtiā'],
            'coxsbazar': ['coxsbazar', "cox's bazar", 'কক্সবাজার', 'coxs bazar', 'koksbājār'],
            'feni': ['feni', 'ফেনী', 'fenī'],
            'brahmanbaria': ['brahmanbaria', 'ব্রাহ্মণবাড়িয়া', 'brammanbaria', 'brāhmaṇbāŗiyā'],
            'noakhali': ['noakhali', 'নোয়াখালী', 'noyakhali', 'nōyākhālī'],
            'lakshmipur': ['lakshmipur', 'লক্ষ্মীপুর', 'laxmipur', 'lakśmīpūr'],
            'chandpur': ['chandpur', 'চাঁদপুর', 'chadpur', 'cāndpūr'],
            'habiganj': ['habiganj', 'হবিগঞ্জ', 'hobigonj', 'habiganj'],
            'moulvibazar': ['moulvibazar', 'মৌলভীবাজার', 'moulvibajaar', 'maulvībājār'],
            'sunamganj': ['sunamganj', 'সুনামগঞ্জ', 'sunamgonj', 'sunāmganj'],
            'patuakhali': ['patuakhali', 'পটুয়াখালী', 'potuakhali', 'paṭuyākhālī'],
            'bhola': ['bhola', 'ভোলা', 'bholā'],
            'pirojpur': ['pirojpur', 'পিরোজপুর', 'pirojpūr'],
            'jhalokati': ['jhalokati', 'ঝালকাঠি', 'jhalokathi', 'jhālakaṭhi'],
            'barguna': ['barguna', 'বরগুনা', 'borgunā'],
            'gaibandha': ['gaibandha', 'গাইবান্ধা', 'gaibandā'],
            'kurigram': ['kurigram', 'কুড়িগ্রাম', 'kuŗigrām'],
            'lalmonirhat': ['lalmonirhat', 'লালমনিরহাট', 'lalmanirhat', 'lālmanīrhāṭ'],
            'nilphamari': ['nilphamari', 'নীলফামারী', 'nilphamārī'],
            'panchagarh': ['panchagarh', 'পঞ্চগড়', 'ponchogorh', 'pañcagaŗh'],
            'thakurgaon': ['thakurgaon', 'ঠাকুরগাঁও', 'thakurgão', 'ṭhākurgã̄o'],
            'jamalpur': ['jamalpur', 'জামালপুর', 'jamaalpūr'],
            'netrakona': ['netrakona', 'নেত্রকোনা', 'netrokonā'],
            'sherpur': ['sherpur', 'শেরপুর', 'sherpūr'],
            # Add suburban area mappings
            'keraniganj': ['keraniganj', 'কেরানীগঞ্জ', 'keranigonj'],
            'ashulia': ['ashulia', 'আশুলিয়া', 'ashuliā'],
            'tongi': ['tongi', 'টঙ্গী', 'tongī'],
            'fatullah': ['fatullah', 'ফতুল্লাহ', 'fatullāh'],
            'siddhirganj': ['siddhirganj', 'সিদ্ধিরগঞ্জ', 'siddhirgonj'],
            'jinjira': ['jinjira', 'জিঞ্জিরা', 'jinjirā']
        }

        # Search for matching city
        for standard_name, variations in city_mappings.items():
            if city_lower in variations:
                return standard_name

        # If no match found, return original (lowercased)
        return city_lower

    def _get_store_based_pricing_location_type(self, order):
        """Determine location type based on store and customer location for pricing"""
        if not self.use_store_based_pricing:
            return None

        # Get active store
        active_store = self.env['store.information'].search([
            ('is_active', '=', True),
            ('company_id', '=', order.company_id.id)
        ], limit=1)

        if not active_store:
            return None

        # Get customer address
        partner = order.partner_shipping_id or order.partner_id
        if not partner:
            return None

        # Get store city and normalize for Bangla support
        store_city_raw = (active_store.city or '').strip()
        store_city = self._normalize_city_name(store_city_raw)

        # Get customer city/address and normalize for Bangla support
        customer_city_raw = (partner.city or '').strip()
        customer_city = self._normalize_city_name(customer_city_raw)
        customer_address = f"{partner.street or ''} {partner.street2 or ''} {customer_city_raw}".lower()

        # For debugging - import logging
        import logging
        _logger = logging.getLogger(__name__)

        # Check if same city (Inside City) - More precise matching
        if store_city and customer_city:
            # Exact city match
            if store_city == customer_city:
                _logger.info(f"Store-based pricing: Store city='{store_city}', Customer city='{customer_city}' -> inside_city (exact match)")
                return 'inside_city'

            # For Dhaka, check for specific Dhaka city match only
            if store_city == 'dhaka' and customer_city == 'dhaka':
                _logger.info(f"Store-based pricing: Store city='{store_city}', Customer city='{customer_city}' -> inside_city (dhaka match)")
                return 'inside_city'

            # Check if customer city is actually a part of store city (e.g., "New Dhaka" in "Dhaka")
            # But be careful not to match different cities that contain similar words
            if len(customer_city) > len(store_city) and store_city in customer_city:
                # Additional validation to ensure it's really the same city
                city_parts = customer_city.split()
                if store_city in city_parts:
                    _logger.info(f"Store-based pricing: Store city='{store_city}', Customer city='{customer_city}' -> inside_city (partial match)")
                    return 'inside_city'

        # Check for suburban areas (only if store city is Dhaka)
        if store_city == 'dhaka':
            # Suburban areas with Bangla name support
            suburban_areas = ['savar', 'keraniganj', 'ashulia', 'tongi', 'gazipur', 'narayanganj', 'fatullah', 'siddhirganj', 'jinjira']

            # Check if customer city itself is a suburban area
            if customer_city in suburban_areas:
                _logger.info(f"Store-based pricing: Store city='{store_city}', Customer city='{customer_city}' -> suburban (normalized match)")
                return 'suburban'

            # Also check full address for suburban keywords (both original and normalized)
            full_address_normalized = self._normalize_city_name(customer_address)
            if (any(keyword in customer_address for keyword in suburban_areas) or
                any(keyword in full_address_normalized for keyword in suburban_areas)):
                _logger.info(f"Store-based pricing: Store city='{store_city}', Customer address contains suburban area -> suburban")
                return 'suburban'

        # For debugging - log the final determination
        _logger.info(f"Store-based pricing: Store city='{store_city}', Customer city='{customer_city}' -> outside_city")

        # Default to outside city
        return 'outside_city'


    def _calculate_store_based_price(self, location_type, weight, cod_amount=0):
        """Calculate price based on store location and courier pricing rules"""

        # Map store location types to courier pricing location types
        location_mapping = {
            'inside_city': 'inside_dhaka',
            'suburban': 'suburban',
            'outside_city': 'outside_dhaka'
        }

        courier_location_type = location_mapping.get(location_type, 'outside_dhaka')

        # Try to get price from courier pricing rules first
        courier_pricing = self.env['courier.pricing']
        pricing_result = courier_pricing.calculate_courier_delivery_price(
            courier_location_type, weight, cod_amount
        )

        if pricing_result.get('rule_found'):
            return {
                'base_price': pricing_result['total_price'],
                'weight_charge': pricing_result.get('weight_charge', 0),
                'total_price': pricing_result['total_price'],
                'location_type': location_type,
                'rule_source': 'courier_pricing',
                'breakdown': pricing_result.get('breakdown', {}),
                'message': pricing_result.get('message', '')
            }

        # Fallback to manual store-based pricing if no courier pricing rule found
        if location_type == 'inside_city':
            base_price = self.store_based_inside_city_price
        elif location_type == 'suburban':
            base_price = self.store_based_suburban_price
        else:  # outside_city
            base_price = self.store_based_outside_city_price

        # Add weight charge (after 1kg)
        if weight > 1:
            base_price += (weight - 1) * self.store_based_per_kg_price

        return {
            'base_price': base_price,
            'weight_charge': (weight - 1) * self.store_based_per_kg_price if weight > 1 else 0,
            'total_price': base_price,
            'location_type': location_type,
            'rule_source': 'manual_pricing',
            'breakdown': {
                'base_price': self.store_based_inside_city_price if location_type == 'inside_city' else (
                    self.store_based_suburban_price if location_type == 'suburban' else self.store_based_outside_city_price
                ),
                'weight_charge': (weight - 1) * self.store_based_per_kg_price if weight > 1 else 0,
                'cod_charge': 0,  # COD handled separately
            },
            'message': 'Using manual store-based pricing (no courier pricing rule found)'
        }

    def steadfast_rate_shipment(self, order):
        """Calculate shipping rate for Steadfast using store-based or advanced pricing"""
        if not self.steadfast_config_id:
            raise UserError(_("Please configure Steadfast API settings first"))

        try:
            # Get order details
            shipping_partner = order.partner_shipping_id or order.partner_id
            weight = getattr(order, 'total_weight', 0) or sum(
                line.product_id.weight * line.product_uom_qty for line in order.order_line
            )

            # Ensure minimum weight
            if weight <= 0:
                weight = 0.5  # Minimum 0.5kg

            # Try store-based pricing first
            if self.use_store_based_pricing:
                location_type = self._get_store_based_pricing_location_type(order)
                if location_type:
                    pricing_result = self._calculate_store_based_price(location_type, weight)
                    return {
                        'success': True,
                        'price': pricing_result['total_price'],
                        'error_message': False,
                        'warning_message': _('Store-based pricing: %s, Weight: %skg') % (location_type.replace('_', ' ').title(), weight)
                    }

            # Fallback to advanced pricing structure
            try:
                # Detect zones
                from_zone = self.env['steadfast.pricing'].detect_zone_from_address(
                    self.env.company.street, self.env.company.city
                )
                to_zone = self.env['steadfast.pricing'].detect_zone_from_address(
                    shipping_partner.street, shipping_partner.city
                )

                # Map zones for pricing
                from_zone, to_zone = self.env['steadfast.pricing'].get_zone_mapping(from_zone, to_zone)

                # Determine category (default to regular_document)
                category = 'regular_document'
                # Check if any product is a book
                if any('book' in (line.product_id.name or '').lower() for line in order.order_line):
                    category = 'book'

                # Determine service type
                service_type = self.steadfast_delivery_type == '1' and 'pickup_drop' or 'regular'

                # Calculate COD amount
                cod_amount = getattr(order, 'cod_amount', 0) or 0

                # Use pricing structure
                pricing_result = self.env['steadfast.pricing'].calculate_delivery_price(
                    from_zone=from_zone,
                    to_zone=to_zone,
                    category=category,
                    service_type=service_type,
                    weight=weight,
                    cod_amount=cod_amount
                )

                if pricing_result['rule_found']:
                    return {
                        'success': True,
                        'price': pricing_result['total_price'],
                        'error_message': False,
                        'warning_message': pricing_result.get('message', '')
                    }

            except Exception:
                pass  # Continue to fallback pricing

            # Final fallback to manual pricing if configured
            if self.steadfast_base_price > 0:
                price = self.steadfast_base_price
                if weight > 1:
                    price += (weight - 1) * self.steadfast_per_kg_price
                cod_amount = getattr(order, 'cod_amount', 0) or 0
                if cod_amount > 0:
                    price += max(cod_amount * (self.steadfast_cod_charge / 100), self.steadfast_min_cod_charge)

                return {
                    'success': True,
                    'price': price,
                    'error_message': False,
                    'warning_message': _('Using manual pricing. Weight: %skg') % weight
                }

            # No pricing available
            return {
                'success': False,
                'price': 0,
                'error_message': _('No pricing configuration available'),
                'warning_message': False
            }

        except Exception as e:
            return {
                'success': False,
                'price': 0,
                'error_message': str(e),
                'warning_message': False
            }

    def steadfast_send_shipping(self, pickings):
        """Send shipment to Steadfast"""
        results = []

        for picking in pickings:
            try:
                # Get sale order
                sale_order = picking.sale_id
                if not sale_order:
                    raise UserError(_("No sale order found for picking %s") % picking.name)

                # Create Steadfast consignment
                consignment_vals = self._prepare_steadfast_consignment_vals(picking, sale_order)
                consignment = self.env['steadfast.consignment'].create(consignment_vals)

                # Send to Steadfast
                consignment.send_to_steadfast()

                results.append({
                    'exact_price': consignment.cod_amount or 0,
                    'tracking_number': consignment.tracking_code,
                })

            except Exception as e:
                raise UserError(_("Failed to create Steadfast shipment: %s") % str(e))

        return results

    def _prepare_steadfast_consignment_vals(self, picking, sale_order):
        """Prepare values for Steadfast consignment creation"""
        partner = sale_order.partner_shipping_id or sale_order.partner_id

        return {
            'sale_order_id': sale_order.id,
            'partner_id': partner.id,
            'config_id': self.steadfast_config_id.id,
            'invoice_reference': sale_order.name,
            'recipient_name': partner.name,
            'recipient_phone': partner.phone or '',
            'recipient_address': f"{partner.street or ''} {partner.street2 or ''} {partner.city or ''}".strip(),
            'cod_amount': sale_order.amount_total if sale_order.payment_method == 'cod' else 0,
            'delivery_type': self.steadfast_delivery_type,
            'item_description': ', '.join(picking.move_ids.mapped('product_id.name')[:3]),
            'note': sale_order.note or '',
        }

    def steadfast_get_tracking_link(self, picking):
        """Get tracking link for Steadfast shipment"""
        if not picking.carrier_tracking_ref:
            return False

        base_url = self.env['ir.config_parameter'].sudo().get_str('web.base.url', False)
        return f"{base_url}/track/{picking.carrier_tracking_ref}"

    def steadfast_cancel_shipment(self, picking):
        """Cancel Steadfast shipment"""
        if not picking.carrier_tracking_ref:
            return False

        # Find consignment
        consignment = self.env['steadfast.consignment'].search([
            ('tracking_code', '=', picking.carrier_tracking_ref)
        ], limit=1)

        if consignment:
            try:
                # Create return request (Steadfast uses return requests for cancellation)
                return_request = self.env['steadfast.return.request'].create({
                    'consignment_id': consignment.id,
                    'steadfast_consignment_id': consignment.consignment_id,
                    'tracking_code': consignment.tracking_code,
                    'invoice_reference': consignment.invoice_reference,
                    'reason': f'Cancellation request for picking {picking.name}',
                    'type': 'cancel',
                    'config_id': consignment.config_id.id,
                })

                return_request.send_to_steadfast()
                return True
            except Exception:
                return False

        return False

    def steadfast_get_return_label(self, picking):
        """Generate return label for Steadfast (creates return request)"""
        if not picking.carrier_tracking_ref:
            return False

        # Find consignment
        consignment = self.env['steadfast.consignment'].search([
            ('tracking_code', '=', picking.carrier_tracking_ref)
        ], limit=1)

        if not consignment:
            return False

        # Create return request
        return_request = self.env['steadfast.return.request'].create({
            'consignment_id': consignment.id,
            'steadfast_consignment_id': consignment.consignment_id,
            'tracking_code': consignment.tracking_code,
            'invoice_reference': consignment.invoice_reference,
            'reason': f'Return request for picking {picking.name}',
            'type': 'return',
            'config_id': consignment.config_id.id,
        })

        try:
            return_request.send_to_steadfast()
            return {
                'return_label': return_request.steadfast_request_id,
                'file_type': 'text',
                'name': f'Return Request {return_request.name}'
            }
        except Exception:
            return False

    # Pathao Delivery Methods
    def pathao_rate_shipment(self, order):
        """Calculate shipping rate for Pathao using store-based or API pricing"""
        try:
            # Get weight
            weight = getattr(order, 'total_weight', 0) or sum(
                line.product_id.weight * line.product_uom_qty for line in order.order_line
            )
            if weight <= 0:
                weight = 0.5  # Minimum 0.5kg

            # Try store-based pricing first
            if self.use_store_based_pricing:
                location_type = self._get_store_based_pricing_location_type(order)
                if location_type:
                    pricing_result = self._calculate_store_based_price(location_type, weight)
                    return {
                        'success': True,
                        'price': pricing_result['total_price'],
                        'error_message': False,
                        'warning_message': _('Store-based pricing: %s, Weight: %skg') % (location_type.replace('_', ' ').title(), weight)
                    }

            # Fallback to API pricing if configured
            if self.pathao_config_id and self.pathao_store_id:
                try:
                    # Get delivery address from smart address or fallback
                    recipient_city = None
                    recipient_zone = None

                    # Try to get from order's smart address fields
                    if hasattr(order, 'pathao_city_id') and order.pathao_city_id:
                        recipient_city = int(order.pathao_city_id)
                    if hasattr(order, 'pathao_zone_id') and order.pathao_zone_id:
                        recipient_zone = int(order.pathao_zone_id)

                    # If smart address available, use API
                    if recipient_city and recipient_zone:
                        price_data = self.pathao_config_id.calculate_price(
                            store_id=self.pathao_store_id.pathao_store_id,
                            item_type=int(self.pathao_item_type),
                            delivery_type=int(self.pathao_delivery_type),
                            item_weight=weight,
                            recipient_city=recipient_city,
                            recipient_zone=recipient_zone
                        )

                        return {
                            'success': True,
                            'price': price_data.get('final_price', 80.0),
                            'error_message': False,
                            'warning_message': _('API pricing: Weight %skg') % weight
                        }
                except Exception:
                    pass  # Continue to fallback

            # Manual fallback pricing using store-based location detection
            # First try to detect location using store-based system like Steadfast/RedX
            store_location_type = self._get_store_based_pricing_location_type(order)

            if store_location_type:
                # Use store-based pricing calculation (same as Steadfast/RedX)
                pricing_result = self._calculate_store_based_price(store_location_type, weight)
                return {
                    'success': True,
                    'price': pricing_result['total_price'],
                    'error_message': False,
                    'warning_message': _('Store-based pricing: %s, Weight: %skg') % (store_location_type.replace('_', ' ').title(), weight)
                }

            # If store-based fails, use manual pricing with improved fallback
            base_price = self.pathao_base_price or 60.0

            # Calculate weight-based pricing
            if weight <= 1:
                total_price = base_price
            else:
                additional_weight = weight - 1
                total_price = base_price + (additional_weight * (self.pathao_per_kg_price or 0))

            # Add location-based adjustments using simplified detection
            shipping_partner = order.partner_shipping_id or order.partner_id
            customer_city = (shipping_partner.city or '').lower().strip()
            customer_address = (shipping_partner.street or '').lower().strip()
            store_city = (self.env.company.city or '').lower().strip()

            # Check if customer is in Chittagong and store is in Dhaka (outside city)
            location_adjustment = 0
            location_info = "Inside City"

            # Detect outside city (different cities)
            if store_city and customer_city and store_city != customer_city:
                # Also check address for city names if city field is empty
                if not customer_city and customer_address:
                    bangladesh_cities = ['chittagong', 'chattogram', 'sylhet', 'rajshahi', 'khulna', 'barisal', 'rangpur', 'mymensingh']
                    for city in bangladesh_cities:
                        if city in customer_address and city != store_city:
                            location_adjustment = 35.0  # Outside city charge
                            location_info = "Outside City"
                            break
                else:
                    location_adjustment = 35.0  # Outside city charge
                    location_info = "Outside City"

            # Check for suburban areas (only if store is Dhaka)
            elif store_city == 'dhaka':
                suburban_keywords = ['savar', 'keraniganj', 'ashulia', 'tongi', 'gazipur', 'narayanganj']
                full_address = f"{customer_address} {customer_city}".lower()
                if any(keyword in full_address for keyword in suburban_keywords):
                    location_adjustment = 15.0  # Suburban charge
                    location_info = "Suburban Area"

            total_price += location_adjustment

            # Calculate COD charges if applicable
            cod_amount = 0
            if order.payment_term_id and 'cod' in (order.payment_term_id.name or '').lower():
                cod_amount = order.amount_total * ((self.pathao_cod_charge or 1.0) / 100)
                if cod_amount < (self.pathao_min_cod_charge or 10):
                    cod_amount = self.pathao_min_cod_charge or 10

            final_price = total_price + cod_amount

            return {
                'success': True,
                'price': final_price,
                'error_message': False,
                'warning_message': _('Fallback pricing: %s, Weight: %skg%s') % (
                    location_info,
                    weight,
                    f', COD: {cod_amount} BDT' if cod_amount > 0 else ''
                )
            }

        except Exception as e:
            return {
                'success': False,
                'price': 0,
                'error_message': str(e),
                'warning_message': False
            }

    # RedX Delivery Methods
    def redx_rate_shipment(self, order):
        """Calculate shipping rate for RedX using pricing configuration"""
        try:
            # Get weight
            weight = getattr(order, 'total_weight', 0) or sum(
                line.product_id.weight * line.product_uom_qty for line in order.order_line
            )
            if weight <= 0:
                weight = 1.0  # Minimum 1kg for RedX

            # Try store-based pricing first
            if self.use_store_based_pricing:
                location_type = self._get_store_based_pricing_location_type(order)
                if location_type:
                    pricing_result = self._calculate_store_based_price(location_type, weight)
                    return {
                        'success': True,
                        'price': pricing_result['total_price'],
                        'error_message': False,
                        'warning_message': _('Store-based pricing: %s, Weight: %skg') % (location_type.replace('_', ' ').title(), weight)
                    }

            # Fallback to RedX pricing configuration
            base_price = self.redx_base_price or 65.0

            # Calculate weight-based pricing
            if weight <= 1:
                weight_price = base_price
            elif weight <= 2:
                weight_price = base_price + self.redx_per_kg_price
            elif weight <= 3:
                weight_price = base_price + (self.redx_per_kg_price * 2)
            else:
                # For weights above 3kg, calculate based on kg increments
                additional_weight = weight - 1
                weight_price = base_price + (additional_weight * self.redx_per_kg_price)

            # Determine location type for additional charges
            location_type = self._get_redx_location_type(order)
            if location_type == 'outside_dhaka':
                weight_price += self.redx_outside_dhaka_charge
            elif location_type == 'suburban':
                weight_price += self.redx_suburban_charge

            # Calculate COD charges if applicable
            cod_amount = 0
            if order.payment_term_id and 'cod' in (order.payment_term_id.name or '').lower():
                cod_amount = order.amount_total * (self.redx_cod_charge / 100)
                if cod_amount < self.redx_min_cod_charge:
                    cod_amount = self.redx_min_cod_charge

            total_price = weight_price + cod_amount

            return {
                'success': True,
                'price': total_price,
                'error_message': False,
                'warning_message': _('RedX pricing - %s: Weight %skg, COD: %s') % (
                    location_type.replace('_', ' ').title() if location_type else 'Inside Dhaka',
                    weight,
                    f'৳{cod_amount}' if cod_amount else 'No'
                )
            }

        except Exception as e:
            return {
                'success': False,
                'price': 0,
                'error_message': str(e),
                'warning_message': False
            }

    def _get_redx_location_type(self, order):
        """Determine RedX location type for pricing"""
        partner = order.partner_shipping_id or order.partner_id
        if not partner:
            return 'inside_dhaka'

        # Get customer address
        customer_address = f"{partner.street or ''} {partner.street2 or ''} {partner.city or ''}".lower()

        # Check for outside Dhaka
        outside_dhaka_keywords = [
            'chittagong', 'sylhet', 'rajshahi', 'khulna', 'barisal', 'rangpur', 'mymensingh',
            'cumilla', 'feni', 'noakhali', 'cox', 'bogra', 'pabna', 'sirajganj', 'tangail'
        ]

        if any(keyword in customer_address for keyword in outside_dhaka_keywords):
            return 'outside_dhaka'

        # Check for suburban areas (around Dhaka)
        suburban_keywords = [
            'savar', 'keraniganj', 'ashulia', 'tongi', 'gazipur',
            'narayanganj', 'fatullah', 'siddhirganj', 'jinjira', 'munshiganj'
        ]

        if any(keyword in customer_address for keyword in suburban_keywords):
            return 'suburban'

        # Default to inside Dhaka
        return 'inside_dhaka'

    def redx_send_shipping(self, pickings):
        """Send shipment to RedX"""
        results = []
        for picking in pickings:
            try:
                if not self.redx_config_id:
                    raise UserError(_("RedX configuration not found for this delivery method."))

                # Get sale order
                sale_order = picking.sale_id
                if not sale_order:
                    raise UserError(_("No sale order found for this picking."))

                # Create RedX consignment
                consignment_vals = self._prepare_redx_consignment_vals(picking, sale_order)
                consignment = self.env['redx.consignment'].create(consignment_vals)

                # Send to RedX API
                consignment.send_to_redx()

                # Update picking with tracking info
                if consignment.tracking_id:
                    picking.write({
                        'carrier_tracking_ref': consignment.tracking_id,
                        'carrier_price': consignment.delivery_charge or 0.0
                    })

                results.append({
                    'exact_price': consignment.delivery_charge or 0.0,
                    'tracking_number': consignment.tracking_id
                })

            except Exception as e:
                results.append({
                    'exact_price': 0.0,
                    'tracking_number': False,
                    'error_message': str(e)
                })

        return results

    def _prepare_redx_consignment_vals(self, picking, sale_order):
        """Prepare values for RedX consignment creation"""
        partner = sale_order.partner_shipping_id or sale_order.partner_id

        # Build address
        address_parts = []
        if partner.street:
            address_parts.append(partner.street)
        if partner.street2:
            address_parts.append(partner.street2)
        if partner.city:
            address_parts.append(partner.city)
        customer_address = ', '.join(filter(None, address_parts))

        # Calculate item weight and description
        item_weight = sum(move.product_id.weight * move.product_qty for move in picking.move_ids if move.product_id.weight)
        if not item_weight:
            item_weight = 1.0  # Default weight

        # Build item description
        items = []
        for move in picking.move_ids:
            if move.product_id:
                items.append(f"{move.product_id.name} (Qty: {move.product_qty})")
        item_description = '; '.join(items) if items else 'General items'

        # Calculate COD amount
        cod_amount = 0
        if sale_order.payment_term_id and 'cod' in (sale_order.payment_term_id.name or '').lower():
            cod_amount = sale_order.amount_total

        return {
            'sale_order_id': sale_order.id,
            'config_id': self.redx_config_id.id,
            'pickup_store_id': self.redx_pickup_store_id.id if self.redx_pickup_store_id else None,
            'merchant_invoice_id': sale_order.name,
            'customer_name': partner.name,
            'customer_phone': partner.phone or '',
            'customer_address': customer_address,
            'customer_email': partner.email or '',
            'parcel_weight': item_weight,
            'parcel_details': item_description,
            'collection_amount': cod_amount,
            'instruction': sale_order.note or '',
        }

    def redx_get_tracking_link(self, picking):
        """Get tracking link for RedX shipment"""
        if not picking.carrier_tracking_ref:
            return False
        # Find consignment
        consignment = self.env['redx.consignment'].search([
            ('tracking_id', '=', picking.carrier_tracking_ref)
        ], limit=1)
        if consignment:
            return f'https://redx.com.bd/track-parcel/?trackingId={consignment.tracking_id}'
        return False

    def redx_cancel_shipment(self, picking):
        """Cancel RedX shipment"""
        if not picking.carrier_tracking_ref:
            return False
        # Find consignment
        consignment = self.env['redx.consignment'].search([
            ('tracking_id', '=', picking.carrier_tracking_ref)
        ], limit=1)
        if consignment:
            try:
                consignment.action_cancel()
                return True
            except Exception:
                return False
        return False

    def pathao_send_shipping(self, pickings):
        """Send shipment to Pathao"""
        results = []

        for picking in pickings:
            try:
                sale_order = picking.sale_id
                if not sale_order:
                    raise UserError(_("No sale order found for picking %s") % picking.name)

                # Create Pathao consignment
                consignment_vals = self._prepare_pathao_consignment_vals(picking, sale_order)
                consignment = self.env['pathao.consignment'].create(consignment_vals)

                # Send to Pathao API
                consignment.create_order()

                # Update picking with tracking info
                picking.write({
                    'carrier_tracking_ref': consignment.consignment_id,
                    'carrier_tracking_url': consignment.tracking_url or False,
                })

                results.append({
                    'exact_price': consignment.amount_to_collect or 0,
                    'tracking_number': consignment.consignment_id,
                })

            except Exception as e:
                raise UserError(_("Failed to create Pathao shipment: %s") % str(e))

        return results

    def _prepare_pathao_consignment_vals(self, picking, sale_order):
        """Prepare values for Pathao consignment creation"""
        partner = sale_order.partner_shipping_id or sale_order.partner_id

        # Build address
        address_parts = []
        if partner.street:
            address_parts.append(partner.street)
        if partner.street2:
            address_parts.append(partner.street2)
        if partner.city:
            address_parts.append(partner.city)
        recipient_address = ', '.join(address_parts)

        # Calculate COD amount
        cod_amount = 0.0
        unpaid_amount = 0.0
        for invoice in sale_order.invoice_ids.filtered(lambda inv: inv.state == 'posted'):
            if invoice.payment_state in ['not_paid', 'partial']:
                unpaid_amount += invoice.amount_residual

        if not sale_order.invoice_ids or unpaid_amount == 0:
            cod_amount = sale_order.amount_total
        else:
            cod_amount = unpaid_amount

        # Calculate weight
        total_weight = sum(picking.move_ids.mapped(lambda m: m.product_id.weight * m.product_uom_qty))
        item_weight = max(total_weight, 0.5)

        # Prepare item description
        items = picking.move_ids.mapped(lambda m: f"{m.product_id.name} (x{int(m.product_uom_qty)})")
        item_description = ', '.join(items[:3])
        if len(items) > 3:
            item_description += f' and {len(items) - 3} more items'

        return {
            'order_id': sale_order.id,
            'store_id': self.pathao_store_id.id,
            'config_id': self.pathao_config_id.id,
            'merchant_order_id': sale_order.name,
            'recipient_name': partner.name,
            'recipient_phone': partner.phone or '',
            'recipient_address': recipient_address,
            'recipient_city_id': int(sale_order.pathao_city_id) if hasattr(sale_order, 'pathao_city_id') and sale_order.pathao_city_id else 1,
            'recipient_zone_id': int(sale_order.pathao_zone_id) if hasattr(sale_order, 'pathao_zone_id') and sale_order.pathao_zone_id else 298,
            'recipient_area_id': int(sale_order.pathao_area_id) if hasattr(sale_order, 'pathao_area_id') and sale_order.pathao_area_id else 37,
            'delivery_type': self.pathao_delivery_type,
            'item_type': self.pathao_item_type,
            'special_instruction': sale_order.note or '',
            'item_quantity': len(picking.move_ids),
            'item_weight': item_weight,
            'item_description': item_description,
            'amount_to_collect': cod_amount,
        }

    def pathao_get_tracking_link(self, picking):
        """Get tracking link for Pathao shipment"""
        if not picking.carrier_tracking_ref:
            return False

        # Find consignment
        consignment = self.env['pathao.consignment'].search([
            ('consignment_id', '=', picking.carrier_tracking_ref)
        ], limit=1)

        return consignment.tracking_url if consignment else False

    def pathao_cancel_shipment(self, picking):
        """Cancel Pathao shipment"""
        if not picking.carrier_tracking_ref:
            return False

        # Find consignment
        consignment = self.env['pathao.consignment'].search([
            ('consignment_id', '=', picking.carrier_tracking_ref)
        ], limit=1)

        if consignment:
            try:
                consignment.cancel_order()
                return True
            except Exception:
                return False

        return False

    # RedX Delivery Methods
    def redx_rate_shipment(self, order):
        """Calculate shipping rate for RedX using store-based pricing"""
        try:
            # Get weight
            weight = getattr(order, 'total_weight', 0) or sum(
                line.product_id.weight * line.product_uom_qty for line in order.order_line
            )
            if weight <= 0:
                weight = 0.5  # Minimum 0.5kg

            # Try store-based pricing first
            if self.use_store_based_pricing:
                location_type = self._get_store_based_pricing_location_type(order)
                if location_type:
                    pricing_result = self._calculate_store_based_price(location_type, weight)
                    return {
                        'success': True,
                        'price': pricing_result['total_price'],
                        'error_message': False,
                        'warning_message': _('Store-based pricing: %s, Weight: %skg') % (location_type.replace('_', ' ').title(), weight)
                    }

            # Fallback to estimated pricing based on RedX typical rates
            return {
                'success': True,
                'price': 70.0,  # Default estimated price for RedX
                'error_message': False,
                'warning_message': _('Using estimated price. Configure store-based pricing for accurate pricing.')
            }

        except Exception as e:
            return {
                'success': False,
                'price': 0,
                'error_message': str(e),
                'warning_message': False
            }

    def redx_send_shipping(self, pickings):
        """Send shipment to RedX"""
        results = []

        for picking in pickings:
            try:
                sale_order = picking.sale_id
                if not sale_order:
                    raise UserError(_("No sale order found for picking %s") % picking.name)

                # Create RedX consignment
                consignment_vals = self._prepare_redx_consignment_vals(picking, sale_order)
                consignment = self.env['redx.consignment'].create(consignment_vals)

                # Send to RedX API
                consignment.send_to_redx()

                # Update picking with tracking info
                picking.write({
                    'carrier_tracking_ref': consignment.tracking_id,
                    'carrier_tracking_url': f"https://redx.com.bd/track-parcel/{consignment.tracking_id}" if consignment.tracking_id else False,
                })

                results.append({
                    'exact_price': consignment.collection_amount or 0,
                    'tracking_number': consignment.tracking_id,
                })

            except Exception as e:
                raise UserError(_("Failed to create RedX shipment: %s") % str(e))

        return results

    def _prepare_redx_consignment_vals(self, picking, sale_order):
        """Prepare values for RedX consignment creation"""
        partner = sale_order.partner_shipping_id or sale_order.partner_id

        # Build address
        address_parts = []
        if partner.street:
            address_parts.append(partner.street)
        if partner.street2:
            address_parts.append(partner.street2)
        if partner.city:
            address_parts.append(partner.city)
        customer_address = ', '.join(address_parts)

        # Calculate COD amount
        cod_amount = 0.0
        unpaid_amount = 0.0
        for invoice in sale_order.invoice_ids.filtered(lambda inv: inv.state == 'posted'):
            if invoice.payment_state in ['not_paid', 'partial']:
                unpaid_amount += invoice.amount_residual

        if not sale_order.invoice_ids or unpaid_amount == 0:
            cod_amount = sale_order.amount_total
        else:
            cod_amount = unpaid_amount

        # Calculate weight
        total_weight = sum(picking.move_ids.mapped(lambda m: m.product_id.weight * m.product_uom_qty))
        parcel_weight = max(total_weight, 0.5)

        # Prepare parcel description
        items = picking.move_ids.mapped(lambda m: f"{m.product_id.name} (x{int(m.product_uom_qty)})")
        parcel_details = ', '.join(items[:3])
        if len(items) > 3:
            parcel_details += f' and {len(items) - 3} more items'

        return {
            'sale_order_id': sale_order.id,
            'partner_id': partner.id,
            'merchant_invoice_id': sale_order.name,  # Use sale order number as merchant invoice ID
            'config_id': self.redx_config_id.id if self.redx_config_id else False,
            'customer_name': partner.name,
            'customer_phone': partner.phone or '',
            'customer_address': customer_address,
            'pickup_area_id': self.redx_pickup_area_id.id if self.redx_pickup_area_id else False,
            'collection_amount': cod_amount,
            'parcel_weight': parcel_weight,
            'parcel_details': parcel_details,
            'instruction': sale_order.note or '',
        }

    def redx_get_tracking_link(self, picking):
        """Get tracking link for RedX shipment"""
        if not picking.carrier_tracking_ref:
            return False

        return f"https://redx.com.bd/track-parcel/{picking.carrier_tracking_ref}"

    def redx_cancel_shipment(self, picking):
        """Cancel RedX shipment"""
        if not picking.carrier_tracking_ref:
            return False

        # Find consignment
        consignment = self.env['redx.consignment'].search([
            ('tracking_id', '=', picking.carrier_tracking_ref)
        ], limit=1)

        if consignment:
            try:
                consignment.action_cancel()
                return True
            except Exception:
                return False

        return False

    def action_open_store_info(self):
        """Open Store Information management"""
        return {
            "type": "ir.actions.act_window",
            "name": _("Store Information"),
            "res_model": "store.information",
            "view_mode": "list,form",
            "target": "current",
            "context": {
                "default_company_id": self.company_id.id,
            }
        }

    def universal_bd_rate_shipment(self, order):
        """Universal Bangladesh delivery pricing - simple store-based pricing only"""
        try:
            # Get weight
            weight = getattr(order, 'total_weight', 0) or sum(
                line.product_id.weight * line.product_uom_qty for line in order.order_line
            )
            if weight <= 0:
                weight = 0.5  # Minimum 0.5kg

            # Use store-based pricing only (same as Steadfast/Pathao/RedX)
            if self.use_store_based_pricing:
                location_type = self._get_store_based_pricing_location_type(order)
                if location_type:
                    pricing_result = self._calculate_store_based_price(location_type, weight)
                    return {
                        'success': True,
                        'price': pricing_result['total_price'],
                        'error_message': False,
                        'warning_message': _('Universal BD: %s, Weight: %skg') % (location_type.replace('_', ' ').title(), weight)
                    }

            # Simple fallback pricing if store-based not configured
            base_price = 70.0  # Standard base price

            # Calculate weight-based pricing
            if weight <= 1:
                total_price = base_price
            else:
                additional_weight = weight - 1
                total_price = base_price + (additional_weight * 15.0)  # 15 BDT per additional kg

            # Simple location adjustment
            shipping_partner = order.partner_shipping_id or order.partner_id
            customer_city = (shipping_partner.city or '').lower().strip()
            store_city = (self.env.company.city or '').lower().strip()

            # Add outside city charge if different cities
            if store_city and customer_city and store_city != customer_city:
                total_price += 35.0  # Outside city charge

            return {
                'success': True,
                'price': total_price,
                'error_message': False,
                'warning_message': _('Universal BD: Simple pricing, Weight: %skg') % weight
            }

        except Exception as e:
            return {
                'success': False,
                'price': 0,
                'error_message': str(e),
                'warning_message': False
            }

    def universal_bd_send_shipping(self, pickings):
        """Universal BD - No automatic consignment creation, just return success"""
        results = []
        for picking in pickings:
            # Just mark as successful without creating any consignment
            # User will manually create consignment later with preferred courier
            results.append({
                'exact_price': picking.sale_id.carrier_id.rate_shipment(picking.sale_id)['price'] if picking.sale_id else 0,
                'tracking_number': False,  # No automatic tracking
                'error_message': False,
            })
        return results
