from odoo import models, fields, api, _
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    # Steadfast Integration Fields
    steadfast_consignment_ids = fields.One2many('steadfast.consignment', 'sale_order_id',
                                               string='Steadfast Consignments')
    steadfast_consignment_count = fields.Integer(string='Consignments Count',
                                                compute='_compute_steadfast_consignment_count')

    # Delivery preferences
    preferred_delivery_type = fields.Selection([
        ('0', 'Home Delivery'),
        ('1', 'Point Delivery/Steadfast Hub Pick Up')
    ], string='Preferred Delivery Type', default='0')

    delivery_instructions = fields.Text(string='Delivery Instructions')

    # Weight management
    manual_weight = fields.Float(string='Manual Weight (KG)',
                                 help="Manual weight override for delivery calculation")
    total_weight = fields.Float(string='Total Weight (KG)',
                               compute='_compute_total_weight',
                               help="Total weight including products and manual weight")

    # COD management
    cod_amount = fields.Float(string='COD Amount',
                             compute='_compute_cod_amount',
                             help="Cash on Delivery amount based on unpaid invoices")

    # Store Information
    active_store_id = fields.Many2one('store.information', string='Active Store',
                                     compute='_compute_active_store', store=True,
                                     help="Currently active store for this order")
    store_name = fields.Char(string='Store Name', related='active_store_id.name', store=True)
    store_address = fields.Text(string='Store Address', related='active_store_id.address', store=True)

    # Tracking fields
    steadfast_consignment_id = fields.Char(string='Consignment ID',
                                          compute='_compute_tracking_fields',
                                          help="Steadfast consignment ID for tracking")
    steadfast_tracking_code = fields.Char(string='Tracking Code',
                                         compute='_compute_tracking_fields',
                                         help="Tracking code for this order")
    steadfast_tracking_link = fields.Char(string='Tracking Link',
                                         compute='_compute_tracking_fields',
                                         help="Direct link to track the package")

    @api.depends('company_id')
    def _compute_active_store(self):
        """Get the currently active store"""
        for order in self:
            active_store = self.env['store.information'].search([
                ('is_active', '=', True),
                ('company_id', '=', order.company_id.id)
            ], limit=1)
            order.active_store_id = active_store.id if active_store else False

    @api.depends('steadfast_consignment_ids')
    def _compute_steadfast_consignment_count(self):
        for order in self:
            order.steadfast_consignment_count = len(order.steadfast_consignment_ids)

    @api.depends('steadfast_consignment_ids.consignment_id', 'steadfast_consignment_ids.tracking_code')
    def _compute_tracking_fields(self):
        for order in self:
            # Get the latest active consignment
            consignment = order.steadfast_consignment_ids.filtered(
                lambda c: c.state != 'cancelled' and c.consignment_id
            )[:1]

            if consignment:
                order.steadfast_consignment_id = consignment.consignment_id
                order.steadfast_tracking_code = consignment.tracking_code
                if consignment.tracking_code:
                    order.steadfast_tracking_link = f"https://steadfast.com.bd/track/{consignment.tracking_code}"
                else:
                    order.steadfast_tracking_link = False
            else:
                order.steadfast_consignment_id = False
                order.steadfast_tracking_code = False
                order.steadfast_tracking_link = False

    @api.depends('order_line.product_id.weight', 'order_line.product_uom_qty', 'manual_weight')
    def _compute_total_weight(self):
        for order in self:
            # Calculate automatic weight from products
            product_weight = sum(
                line.product_id.weight * line.product_uom_qty
                for line in order.order_line
                if line.product_id and line.product_id.weight > 0
            )

            # Use manual weight if specified, otherwise use product weight
            if order.manual_weight > 0:
                order.total_weight = order.manual_weight
            else:
                order.total_weight = product_weight

    @api.depends('invoice_ids.payment_state', 'invoice_ids.amount_residual', 'order_line.price_total')
    def _compute_cod_amount(self):
        for order in self:
            # Calculate COD amount based on unpaid invoices
            unpaid_amount = 0.0

            for invoice in order.invoice_ids.filtered(lambda inv: inv.state == 'posted'):
                if invoice.payment_state in ['not_paid', 'partial']:
                    unpaid_amount += invoice.amount_residual

            # If no invoices or all paid, use order total for new orders
            if not order.invoice_ids or unpaid_amount == 0:
                unpaid_amount = order.amount_total
                # amount_total already includes delivery cost, so no need to add again

            # If there are invoices but unpaid amount doesn't include delivery
            # we need to add delivery cost to COD (default behavior - delivery not paid separately)
            elif unpaid_amount > 0:
                delivery_cost = sum([l.price_total for l in order.order_line if l.is_delivery])
                if delivery_cost > 0:
                    unpaid_amount += delivery_cost

            order.cod_amount = unpaid_amount

    def action_view_steadfast_consignments(self):
        """View Steadfast consignments for this order"""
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

    def create_steadfast_consignment(self):
        """Create Steadfast consignment for this order"""
        self.ensure_one()

        if not self.partner_shipping_id and not self.partner_id.street:
            raise UserError(_("Please set a delivery address for this order."))

        # Check if any active consignment already exists
        if self.has_active_consignment:
            raise UserError(_("This order already has an active %s consignment. Please cancel or complete the existing consignment before creating a new one.") % self.active_consignment_type.title())

        # Check if consignment already exists
        existing = self.steadfast_consignment_ids.filtered(lambda c: c.state != 'cancelled')
        if existing:
            raise UserError(_("A consignment already exists for this order."))

        # Get Steadfast delivery carrier if used
        steadfast_carrier = None
        if self.carrier_id and self.carrier_id.delivery_type == 'steadfast':
            steadfast_carrier = self.carrier_id

        # Prepare consignment data
        partner = self.partner_shipping_id or self.partner_id

        # Use computed COD amount (based on unpaid invoices)
        cod_amount = self.cod_amount

        # Prepare address
        address_parts = []
        if partner.street:
            address_parts.append(partner.street)
        if partner.street2:
            address_parts.append(partner.street2)
        if partner.city:
            address_parts.append(partner.city)
        if partner.state_id:
            address_parts.append(partner.state_id.name)
        if partner.zip:
            address_parts.append(partner.zip)

        address = ', '.join(filter(None, address_parts))

        # Prepare item description
        items = []
        for line in self.order_line:
            if line.product_id:
                items.append(f"{line.product_id.name} (Qty: {line.product_uom_qty})")

        item_description = '; '.join(items)

        # Determine delivery type
        delivery_type = self.preferred_delivery_type
        if steadfast_carrier:
            delivery_type = steadfast_carrier.steadfast_delivery_type

        # Smart delivery zone detection (can be overridden manually)
        delivery_zone = 'inside_city'  # Default
        address_lower = address.lower()

        # Check for sub-urban areas
        dhaka_suburban_areas = [
            'savar', 'keraniganj', 'damrai', 'dohar', 'nobabganj', 'ashulia',
            'birulia', 'hasnabad', 'jinjira', 'tegharia', 'jhilmil', 'tongi',
            'gazipur', 'fatullah', 'siddhirganj', 'narayanganj'
        ]
        if any(area in address_lower for area in dhaka_suburban_areas):
            delivery_zone = 'sub_urban'

        # Check for outside cities
        outside_cities = [
            'chittagong', 'chattogram', 'sylhet', 'rajshahi', 'khulna',
            'barisal', 'barishal', 'rangpur', 'mymensingh', 'comilla'
        ]
        if any(city in address_lower for city in outside_cities):
            delivery_zone = 'outside_city'

        # Create consignment
        consignment_vals = {
            'invoice_reference': self.name,
            'sale_order_id': self.id,
            'partner_id': partner.id,
            'recipient_name': partner.name,
            'recipient_phone': partner.phone or '',
            'recipient_email': partner.email,
            'recipient_address': address,
            'delivery_type': delivery_type,
            'delivery_zone': delivery_zone,  # Smart detection with manual override
            'cod_amount': cod_amount,
            'weight': self.total_weight,
            'item_description': item_description,
            'note': self.delivery_instructions or self.note or '',
            'total_lot': len(self.order_line.filtered('product_id')),
        }

        # Add alternative phone if available
        if partner.phone:
            consignment_vals['alternative_phone'] = partner.phone

        # Set configuration
        if steadfast_carrier and steadfast_carrier.steadfast_config_id:
            consignment_vals['config_id'] = steadfast_carrier.steadfast_config_id.id

        consignment = self.env['steadfast.consignment'].create(consignment_vals)

        # Post tracking information to chatter
        self._post_tracking_to_chatter('steadfast', consignment)

        # Open consignment form
        return {
            'type': 'ir.actions.act_window',
            'name': _('Steadfast Consignment'),
            'res_model': 'steadfast.consignment',
            'res_id': consignment.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_send_all_to_steadfast(self):
        """Send all draft consignments to Steadfast"""
        self.ensure_one()

        draft_consignments = self.steadfast_consignment_ids.filtered(lambda c: c.state == 'draft')

        if not draft_consignments:
            raise UserError(_("No draft consignments found to send."))

        success_count = 0
        error_messages = []

        for consignment in draft_consignments:
            try:
                consignment.send_to_steadfast()
                success_count += 1
            except Exception as e:
                error_messages.append(f"Consignment {consignment.display_name}: {str(e)}")

        if success_count > 0:
            self.message_post(
                body=_("%d consignment(s) sent successfully to Steadfast.") % success_count,
                subject=_("Steadfast Shipment")
            )

        if error_messages:
            error_msg = "\n".join(error_messages)
            self.message_post(
                body=_("Errors occurred while sending consignments:\n%s") % error_msg,
                subject=_("Steadfast Errors")
            )

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Partial Success'),
                    'message': _('%d sent successfully, %d failed. Check order messages for details.') % (
                        success_count, len(error_messages)
                    ),
                    'type': 'warning'
                }
            }

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Success'),
                'message': _('All consignments sent successfully to Steadfast.'),
                'type': 'success'
            }
        }

    # Smart Address and Pathao Integration
    pathao_consignment_ids = fields.One2many('pathao.consignment', 'order_id', string='Pathao Consignments')
    pathao_consignment_count = fields.Integer(compute='_compute_pathao_consignment_count')

    # RedX Fields
    redx_consignment_ids = fields.One2many('redx.consignment', 'sale_order_id', string='RedX Consignments')
    redx_consignment_count = fields.Integer(compute='_compute_redx_consignment_count')

    # Pathao Tracking Fields
    pathao_consignment_id = fields.Char(string='Pathao Consignment ID',
                                       compute='_compute_pathao_tracking_fields',
                                       help="Pathao consignment ID for tracking")
    pathao_tracking_code = fields.Char(string='Pathao Tracking Code',
                                      compute='_compute_pathao_tracking_fields',
                                      help="Tracking code for this order")
    pathao_tracking_link = fields.Char(string='Pathao Tracking Link',
                                      compute='_compute_pathao_tracking_fields',
                                      help="Direct link to track the package")

    # Consignment Management
    has_active_consignment = fields.Boolean(string='Has Active Consignment',
                                           compute='_compute_active_consignment_status',
                                           help="True if order has any active consignment")
    active_consignment_type = fields.Selection([
        ('steadfast', 'Steadfast'),
        ('pathao', 'Pathao'),
        ('redx', 'RedX'),
    ], string='Active Consignment Type', compute='_compute_active_consignment_status',
        help="Type of currently active consignment")
    active_consignment_info = fields.Char(string='Active Consignment',
                                         compute='_compute_active_consignment_status',
                                         help="Information about active consignment")


    # Legacy fields for backward compatibility
    pathao_city_id = fields.Selection(selection='_get_pathao_cities', string='Delivery City (Pathao)')
    pathao_zone_id = fields.Selection(selection='_get_pathao_zones', string='Delivery Zone (Pathao)')
    pathao_area_id = fields.Selection(selection='_get_pathao_areas', string='Delivery Area (Pathao)')
    pathao_api_available = fields.Boolean(string='Pathao API Available', compute='_compute_pathao_api_status')

    @api.depends('pathao_consignment_ids')
    def _compute_pathao_consignment_count(self):
        for order in self:
            order.pathao_consignment_count = len(order.pathao_consignment_ids)

    def _compute_redx_consignment_count(self):
        for order in self:
            order.redx_consignment_count = len(order.redx_consignment_ids)

    @api.depends('pathao_consignment_ids.consignment_id', 'pathao_consignment_ids.order_status')
    def _compute_pathao_tracking_fields(self):
        for order in self:
            # Get the latest active consignment
            consignment = order.pathao_consignment_ids.filtered(
                lambda c: c.state != 'cancelled' and c.consignment_id
            )[:1]

            if consignment:
                order.pathao_consignment_id = consignment.consignment_id
                order.pathao_tracking_code = consignment.consignment_id  # Use consignment_id as tracking code
                # Generate tracking URL
                if consignment.consignment_id:
                    order.pathao_tracking_link = f"https://pathao.com/track/{consignment.consignment_id}"
                else:
                    order.pathao_tracking_link = False
            else:
                order.pathao_consignment_id = False
                order.pathao_tracking_code = False
                order.pathao_tracking_link = False

    @api.depends('steadfast_consignment_ids.state', 'pathao_consignment_ids.state',
                 'steadfast_consignment_ids.consignment_id', 'pathao_consignment_ids.consignment_id')
    def _compute_active_consignment_status(self):
        """Check if order has any active consignment and which type"""
        for order in self:
            # Check for active Steadfast consignments
            active_steadfast = order.steadfast_consignment_ids.filtered(
                lambda c: c.state not in ['cancelled', 'draft'] or c.consignment_id
            )

            # Check for active Pathao consignments
            active_pathao = order.pathao_consignment_ids.filtered(
                lambda c: c.state not in ['cancelled', 'draft'] or c.consignment_id
            )

            # Check for active RedX consignments
            try:
                redx_consignments = self.env['redx.consignment'].search([
                    ('sale_order_id', '=', order.id)
                ])
                active_redx = redx_consignments.filtered(
                    lambda c: c.state not in ['cancelled', 'draft'] or c.tracking_id
                )
            except:
                active_redx = False

            # Determine active consignment
            if active_steadfast:
                order.has_active_consignment = True
                order.active_consignment_type = 'steadfast'
                consignment = active_steadfast[0]
                order.active_consignment_info = f"Steadfast: {consignment.tracking_code or consignment.consignment_id or consignment.display_name}"
            elif active_pathao:
                order.has_active_consignment = True
                order.active_consignment_type = 'pathao'
                consignment = active_pathao[0]
                order.active_consignment_info = f"Pathao: {consignment.consignment_id or consignment.display_name}"
            elif active_redx:
                order.has_active_consignment = True
                order.active_consignment_type = 'redx'
                consignment = active_redx[0]
                order.active_consignment_info = f"RedX: {consignment.tracking_id or consignment.display_name}"
            else:
                order.has_active_consignment = False
                order.active_consignment_type = False
                order.active_consignment_info = False

    def _get_pathao_cities(self):
        """Get available Pathao cities"""
        try:
            return self.env['pathao.configuration'].get_cities_for_selection()
        except:
            return []

    def _get_pathao_zones(self):
        """Get zones for selected city"""
        if self.pathao_city_id:
            try:
                return self.env['pathao.configuration'].get_zones_for_city(int(self.pathao_city_id))
            except:
                return []
        return []

    def _get_pathao_areas(self):
        """Get areas for selected zone"""
        if self.pathao_zone_id:
            try:
                return self.env['pathao.configuration'].get_areas_for_zone(int(self.pathao_zone_id))
            except:
                return []
        return []

    @api.depends()
    def _compute_pathao_api_status(self):
        """Check if Pathao API is available"""
        for order in self:
            try:
                config = self.env['pathao.configuration'].search([('is_active', '=', True)], limit=1)
                order.pathao_api_available = bool(config and config.access_token)
            except:
                order.pathao_api_available = False



    # Keep legacy onchange methods for backward compatibility
    @api.onchange('pathao_city_id')
    def _onchange_pathao_city(self):
        """Reset zone and area when city changes"""
        if self.pathao_city_id:
            self.pathao_zone_id = False
            self.pathao_area_id = False

    @api.onchange('pathao_zone_id')
    def _onchange_pathao_zone(self):
        """Reset area when zone changes"""
        if self.pathao_zone_id:
            self.pathao_area_id = False

    @api.onchange('pathao_area_id')
    def _onchange_pathao_area(self):
        """Area selection"""
        pass

    def _calculate_delivery_estimate(self):
        """Calculate delivery price estimate using pathao fields"""
        city_id = self.pathao_city_id
        zone_id = self.pathao_zone_id

        if not city_id or not zone_id:
            return

        try:
            config = self.env['pathao.configuration'].search([('is_active', '=', True)], limit=1)
            if not config or not config.default_store_id:
                return

            # Calculate weight from order lines (same logic as Steadfast)
            total_weight = sum(self.order_line.mapped(lambda line: line.product_id.weight * line.product_uom_qty))
            item_weight = max(total_weight, 0.5)  # Minimum 0.5 KG

            price_data = config.calculate_price(
                store_id=config.default_store_id.pathao_store_id,
                item_type=2,  # Parcel
                delivery_type=48,  # Normal delivery
                item_weight=item_weight,
                recipient_city=int(city_id),
                recipient_zone=int(zone_id)
            )

            pass

        except Exception as e:
            # Silently fail for onchange
            pass

    def action_view_pathao_consignments(self):
        """View Pathao consignments for this order"""
        action = self.env.ref('dbsl_steadfast_courier.action_pathao_consignment').read()[0]
        if len(self.pathao_consignment_ids) == 1:
            action['views'] = [(self.env.ref('dbsl_steadfast_courier.view_pathao_consignment_form').id, 'form')]
            action['res_id'] = self.pathao_consignment_ids.id
        else:
            action['domain'] = [('order_id', '=', self.id)]
            action['context'] = {'default_order_id': self.id}
        return action

    def action_view_redx_consignments(self):
        """View RedX consignments for this order"""
        action = self.env.ref('dbsl_steadfast_courier.action_redx_consignment').read()[0]
        if len(self.redx_consignment_ids) == 1:
            action['views'] = [(self.env.ref('dbsl_steadfast_courier.view_redx_consignment_form').id, 'form')]
            action['res_id'] = self.redx_consignment_ids.id
        else:
            action['domain'] = [('sale_order_id', '=', self.id)]
            action['context'] = {'default_sale_order_id': self.id}
        return action

    # Pathao Pricing Methods
    def calculate_pathao_delivery_price(self):
        """Calculate Pathao delivery price for this order"""
        self.ensure_one()

        # Get delivery address
        partner = self.partner_shipping_id or self.partner_id
        if not partner:
            raise UserError(_("No delivery address found for this order."))

        # Prepare address string
        address_parts = []
        if partner.street:
            address_parts.append(partner.street)
        if partner.street2:
            address_parts.append(partner.street2)
        if partner.city:
            address_parts.append(partner.city)
        address = ', '.join(filter(None, address_parts))

        # Detect location type
        location_type = self.env['courier.pricing'].detect_location_type_from_address(
            address, partner.city
        )

        # Calculate weight
        weight = self.total_weight or 0.5  # Minimum 0.5 KG

        # Calculate COD amount
        cod_amount = self.cod_amount or self.amount_total

        # Calculate price
        pricing_result = self.env['courier.pricing'].calculate_courier_delivery_price(
            location_type=location_type,
            weight=weight,
            cod_amount=cod_amount
        )

        # Add location type to result for display
        pricing_result['location_type'] = location_type

        return pricing_result

    def action_calculate_delivery_charge(self):
        """Universal action to calculate delivery charge for all couriers"""
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Calculate Delivery Charge'),
            'res_model': 'delivery.charge.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_order_id': self.id,
                'active_model': 'sale.order',
                'active_id': self.id,
            }
        }

    def action_calculate_pathao_price(self):
        """Action to calculate and display Pathao delivery price"""
        self.ensure_one()

        try:
            pricing_result = self.calculate_pathao_delivery_price()

            # Format breakdown message
            breakdown = pricing_result.get('breakdown', {})
            message = f"""
🚚 Pathao Delivery Price Calculation

📍 Location Type: {pricing_result.get('location_type', 'Unknown')}
⚖️ Weight: {self.total_weight:.2f} KG
💰 COD Amount: ৳{self.cod_amount:.2f}

💵 Price Breakdown:
• Base Price: ৳{breakdown.get('base_price', 0):.2f}
• Weight Charge: ৳{breakdown.get('weight_charge', 0):.2f}
• COD Charge: ৳{breakdown.get('cod_charge', 0):.2f}

💳 Total Delivery Charge: ৳{pricing_result.get('total_price', 0):.2f}

ℹ️ Notes:
• Inside Dhaka: 15 BDT per KG after 2KG
• Outside Dhaka: 25 BDT per KG after 2KG
• Same Day: 15 BDT per KG after 2KG
• 1% COD Fee applies
• Return fee: 50% of delivery fee may apply
• Suburbs: Gazipur, Keranigong, Narayangong, Savar
• Prices may change during promotion
            """

            # Add delivery line if not exists
            existing_delivery = self.order_line.filtered(lambda line: line.is_delivery)
            if not existing_delivery:
                # Create delivery product if doesn't exist
                delivery_product = self.env['product.product'].search([
                    ('name', '=', 'Pathao Delivery'),
                    ('type', '=', 'service')
                ], limit=1)

                if not delivery_product:
                    delivery_product = self.env['product.product'].create({
                        'name': 'Pathao Delivery',
                        'type': 'service',
                        'categ_id': self.env.ref('delivery.product_category_deliveries', raise_if_not_found=False).id or 1,
                        'list_price': 0,
                        'purchase_ok': False,
                        'sale_ok': True,
                    })

                # Add delivery line
                self.order_line.create({
                    'order_id': self.id,
                    'product_id': delivery_product.id,
                    'name': 'Pathao Delivery Service',
                    'product_uom_qty': 1,
                    'price_unit': pricing_result.get('total_price', 0),
                    'is_delivery': True,
                })
            else:
                # Update existing delivery line
                existing_delivery[0].price_unit = pricing_result.get('total_price', 0)

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Pathao Delivery Price Calculated'),
                    'message': message,
                    'type': 'success',
                    'sticky': True,
                }
            }

        except Exception as e:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Price Calculation Failed'),
                    'message': str(e),
                    'type': 'danger',
                    'sticky': True,
                }
            }

    def _post_tracking_to_chatter(self, courier_type, consignment):
        """Post tracking information to chatter"""
        try:
            courier_names = {
                'steadfast': '📦 Steadfast',
                'pathao': '🚚 Pathao',
                'redx': '📮 RedX'
            }

            courier_name = courier_names.get(courier_type, courier_type.title())

            # Create tracking message
            message_body = f"""{courier_name} Consignment Created

Consignment ID: {consignment.name or 'Generated'}
Recipient: {consignment.recipient_name}
Phone: {consignment.recipient_phone}
Address: {consignment.recipient_address}

Items: {consignment.item_description or 'Order items'}
COD Amount: ৳{consignment.cod_amount if hasattr(consignment, 'cod_amount') else (consignment.amount_to_collect if hasattr(consignment, 'amount_to_collect') else '0')}
Weight: {consignment.item_weight if hasattr(consignment, 'item_weight') else (consignment.weight if hasattr(consignment, 'weight') else 'N/A')} kg

Status: Draft - Ready to send
Created: {fields.Datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"""

            # Post message to chatter
            self.message_post(
                body=message_body,
                subject=f"{courier_name} Consignment Created",
                message_type='comment',
                subtype_xmlid='mail.mt_note'
            )

        except Exception as e:
            # Don't raise error as consignment creation was successful
            import logging
            _logger = logging.getLogger(__name__)
            _logger.warning(f"Failed to post tracking to chatter: {e}")

    def action_create_pathao_consignment(self):
        """Create Pathao consignment for this order"""
        self.ensure_one()

        if not self.partner_shipping_id and not self.partner_id.street:
            raise UserError(_("Please set a delivery address for this order."))

        # Check if any active consignment already exists
        if self.has_active_consignment:
            raise UserError(_("This order already has an active %s consignment. Please cancel or complete the existing consignment before creating a new one.") % self.active_consignment_type.title())

        # Get delivery address
        partner = self.partner_shipping_id or self.partner_id

        # Prepare address
        address_parts = []
        if partner.street:
            address_parts.append(partner.street)
        if partner.street2:
            address_parts.append(partner.street2)
        if partner.city:
            address_parts.append(partner.city)
        address = ', '.join(filter(None, address_parts))

        # Create Pathao consignment
        consignment_vals = {
            'order_id': self.id,
            'sale_order_id': self.id,
            'partner_id': partner.id,
            'recipient_name': partner.name,
            'recipient_phone': partner.phone or '',
            'recipient_address': address,
            'amount_to_collect': self.cod_amount,
            'item_weight': self.total_weight,
            'item_description': '; '.join([line.product_id.name for line in self.order_line if line.product_id]),
            'special_instruction': self.delivery_instructions or self.note or '',
        }

        consignment = self.env['pathao.consignment'].create(consignment_vals)

        # Post tracking information to chatter
        self._post_tracking_to_chatter('pathao', consignment)

        # Open consignment form
        return {
            'type': 'ir.actions.act_window',
            'name': _('Pathao Consignment'),
            'res_model': 'pathao.consignment',
            'res_id': consignment.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_create_redx_consignment(self):
        """Create RedX consignment for this order"""
        self.ensure_one()

        if not self.partner_shipping_id and not self.partner_id.street:
            raise UserError(_("Please set a delivery address for this order."))

        # Check if any active consignment already exists
        if self.has_active_consignment:
            raise UserError(_("This order already has an active %s consignment. Please cancel or complete the existing consignment before creating a new one.") % self.active_consignment_type.title())

        # Get delivery address
        partner = self.partner_shipping_id or self.partner_id

        # Prepare address
        address_parts = []
        if partner.street:
            address_parts.append(partner.street)
        if partner.street2:
            address_parts.append(partner.street2)
        if partner.city:
            address_parts.append(partner.city)
        address = ', '.join(filter(None, address_parts))

        # Create RedX consignment
        consignment_vals = {
            'sale_order_id': self.id,
            'partner_id': partner.id,
            'merchant_invoice_id': self.name,  # Use sale order number as merchant invoice ID
            'customer_name': partner.name,
            'customer_phone': partner.phone or '',
            'customer_address': address,
            'collection_amount': self.cod_amount,
            'parcel_weight': self.total_weight,
            'parcel_details': '; '.join([line.product_id.name for line in self.order_line if line.product_id]),
            'instruction': self.delivery_instructions or self.note or '',
        }

        consignment = self.env['redx.consignment'].create(consignment_vals)

        # Post tracking information to chatter
        self._post_tracking_to_chatter('redx', consignment)

        # Open consignment form
        return {
            'type': 'ir.actions.act_window',
            'name': _('RedX Consignment'),
            'res_model': 'redx.consignment',
            'res_id': consignment.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_send_to_pathao(self):
        """Send all draft Pathao consignments to Pathao"""
        self.ensure_one()

        draft_consignments = self.pathao_consignment_ids.filtered(lambda c: c.state == 'draft')

        if not draft_consignments:
            raise UserError(_("No draft Pathao consignments found to send."))

        success_count = 0
        error_messages = []

        for consignment in draft_consignments:
            try:
                consignment.send_to_pathao()
                success_count += 1
            except Exception as e:
                error_messages.append(f"Consignment {consignment.display_name}: {str(e)}")

        if success_count > 0:
            self.message_post(
                body=_("%d Pathao consignment(s) sent successfully.") % success_count,
                subject=_("Pathao Shipment")
            )

        if error_messages:
            error_msg = "\n".join(error_messages)
            self.message_post(
                body=_("Errors occurred while sending Pathao consignments:\n%s") % error_msg,
                subject=_("Pathao Errors")
            )

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Partial Success'),
                    'message': _('%d sent successfully, %d failed. Check order messages for details.') % (
                        success_count, len(error_messages)
                    ),
                    'type': 'warning'
                }
            }

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Success'),
                'message': _('All Pathao consignments sent successfully.'),
                'type': 'success'
            }
        }

