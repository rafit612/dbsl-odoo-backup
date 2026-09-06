from odoo import models, fields, api, _


class ResPartner(models.Model):
    _inherit = 'res.partner'

    # Steadfast delivery preferences
    steadfast_preferred_delivery = fields.Boolean(string='Prefer Steadfast Delivery', default=False,
                                                 help="Automatically use Steadfast for this customer's orders")
    steadfast_delivery_type_preference = fields.Selection([
        ('0', 'Home Delivery'),
        ('1', 'Point Delivery/Hub Pickup')
    ], string='Preferred Delivery Type', default='0')

    # Delivery history and stats
    steadfast_consignment_ids = fields.One2many('steadfast.consignment', 'partner_id',
                                               string='Steadfast Consignments')
    steadfast_consignment_count = fields.Integer(string='Total Consignments',
                                                compute='_compute_steadfast_stats')
    steadfast_delivery_success_rate = fields.Float(string='Delivery Success Rate (%)',
                                                   compute='_compute_steadfast_stats')
    steadfast_total_cod_amount = fields.Float(string='Total COD Amount',
                                             compute='_compute_steadfast_stats')

    # Address validation for Steadfast
    steadfast_address_validated = fields.Boolean(string='Address Validated for Steadfast', default=False)
    steadfast_address_notes = fields.Text(string='Address Notes for Delivery')

    @api.depends('steadfast_consignment_ids')
    def _compute_steadfast_stats(self):
        for partner in self:
            consignments = partner.steadfast_consignment_ids
            partner.steadfast_consignment_count = len(consignments)

            if consignments:
                # Calculate delivery success rate
                delivered = consignments.filtered(lambda c: c.delivery_status in ['delivered', 'partial_delivered'])
                partner.steadfast_delivery_success_rate = (len(delivered) / len(consignments)) * 100

                # Calculate total COD amount
                partner.steadfast_total_cod_amount = sum(consignments.mapped('cod_amount'))
            else:
                partner.steadfast_delivery_success_rate = 0.0
                partner.steadfast_total_cod_amount = 0.0

    def action_view_steadfast_consignments(self):
        """View all Steadfast consignments for this customer"""
        self.ensure_one()

        action = self.env.ref('dbsl_steadfast_courier.action_steadfast_consignment').read()[0]

        if len(self.steadfast_consignment_ids) > 1:
            action['domain'] = [('id', 'in', self.steadfast_consignment_ids.ids)]
        elif len(self.steadfast_consignment_ids) == 1:
            action['views'] = [(self.env.ref('dbsl_steadfast_courier.view_steadfast_consignment_form').id, 'form')]
            action['res_id'] = self.steadfast_consignment_ids.id
        else:
            action = {'type': 'ir.actions.act_window_close'}

        return action

    def validate_steadfast_address(self):
        """Validate address for Steadfast delivery"""
        self.ensure_one()

        required_fields = []
        if not self.street:
            required_fields.append('Street')
        if not self.city:
            required_fields.append('City')
        if not self.phone:
            required_fields.append('Phone/Mobile')

        if required_fields:
            return {
                'valid': False,
                'missing_fields': required_fields,
                'message': _("Missing required fields for Steadfast delivery: %s") % ', '.join(required_fields)
            }

        # Check phone format (should be 11 digits for Bangladesh)
        phone = self.phone
        clean_phone = phone.replace('-', '').replace(' ', '').replace('+', '')
        if len(clean_phone) != 11:
            return {
                'valid': False,
                'message': _("Phone number must be 11 digits for Steadfast delivery")
            }

        self.steadfast_address_validated = True
        return {
            'valid': True,
            'message': _("Address is valid for Steadfast delivery")
        }

    @api.model
    def create(self, vals_list):
        """Auto-validate address for new partners"""
        if not isinstance(vals_list, list):
            vals_list = [vals_list]

        partners = super(ResPartner, self).create(vals_list)

        # Auto-validate address if sufficient information is provided
        for partner in partners:
            if partner.street and partner.city and partner.phone:
                validation_result = partner.validate_steadfast_address()
                if validation_result['valid']:
                    partner.steadfast_address_validated = True

        return partners

    def write(self, vals):
        """Re-validate address when address fields change"""
        address_fields = ['street', 'street2', 'city', 'state_id', 'zip', 'phone']

        result = super(ResPartner, self).write(vals)

        # Re-validate if address fields changed
        if any(field in vals for field in address_fields):
            for partner in self:
                if partner.street and partner.city and partner.phone:
                    validation_result = partner.validate_steadfast_address()
                    partner.steadfast_address_validated = validation_result['valid']
                else:
                    partner.steadfast_address_validated = False

        return result

    @api.model
    def get_steadfast_delivery_areas(self):
        """Get list of areas where Steadfast delivers"""
        # This could be enhanced to fetch from API or configuration
        return [
            'Dhaka', 'Chittagong', 'Sylhet', 'Rajshahi', 'Barisal', 'Rangpur', 'Khulna', 'Mymensingh',
            'Gazipur', 'Narayanganj', 'Comilla', 'Bogura', 'Jessore', 'Dinajpur', 'Kushtia', 'Pabna'
        ]

    @api.model
    def get_bangladesh_cities_by_division(self):
        """Get Bangladesh cities organized by division for auto-suggestion"""
        return {
            'Dhaka': [
                'Dhaka', 'Gazipur', 'Narayanganj', 'Savar', 'Dhamrai', 'Keraniganj', 'Dohar',
                'Tangail', 'Manikganj', 'Munshiganj', 'Faridpur', 'Madaripur', 'Shariatpur',
                'Rajbari', 'Gopalganj', 'Kishoreganj'
            ],
            'Chittagong': [
                'Chittagong', 'Cox\'s Bazar', 'Comilla', 'Feni', 'Brahmanbaria', 'Rangamati',
                'Bandarban', 'Khagrachhari', 'Noakhali', 'Lakshmipur', 'Chandpur'
            ],
            'Rajshahi': [
                'Rajshahi', 'Bogura', 'Pabna', 'Sirajganj', 'Natore', 'Joypurhat', 'Chapainawabganj',
                'Naogaon'
            ],
            'Khulna': [
                'Khulna', 'Jessore', 'Narail', 'Magura', 'Jhenaidah', 'Bagerhat', 'Chuadanga',
                'Kushtia', 'Meherpur', 'Satkhira'
            ],
            'Sylhet': [
                'Sylhet', 'Moulvibazar', 'Habiganj', 'Sunamganj'
            ],
            'Barisal': [
                'Barisal', 'Patuakhali', 'Bhola', 'Pirojpur', 'Jhalokati', 'Barguna'
            ],
            'Rangpur': [
                'Rangpur', 'Dinajpur', 'Gaibandha', 'Kurigram', 'Lalmonirhat', 'Nilphamari',
                'Panchagarh', 'Thakurgaon'
            ],
            'Mymensingh': [
                'Mymensingh', 'Jamalpur', 'Netrakona', 'Sherpur'
            ]
        }

    @api.model
    def get_cities_by_division(self, division_name):
        """Get cities for a specific division"""
        cities_data = self.get_bangladesh_cities_by_division()
        return cities_data.get(division_name, [])

    def check_steadfast_service_availability(self):
        """Check if Steadfast delivers to this customer's area"""
        self.ensure_one()

        if not self.city:
            return {
                'available': False,
                'message': _("City not specified")
            }

        delivery_areas = self.get_steadfast_delivery_areas()
        city_lower = self.city.lower()

        # Check if city is in delivery areas (case-insensitive)
        available = any(area.lower() in city_lower or city_lower in area.lower() for area in delivery_areas)

        if available:
            return {
                'available': True,
                'message': _("Steadfast delivers to %s") % self.city
            }
        else:
            return {
                'available': False,
                'message': _("Steadfast may not deliver to %s. Please contact support.") % self.city
            }