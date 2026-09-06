from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class SaleOrderAutomation(models.Model):
    _inherit = 'sale.order'

    # Steadfast automation flags
    steadfast_auto_create = fields.Boolean(string='Auto Create Consignment', default=True,
                                          help="Automatically create Steadfast consignment when order is confirmed")
    steadfast_auto_send = fields.Boolean(string='Auto Send to Steadfast', default=False,
                                        help="Automatically send consignment to Steadfast API")
    steadfast_delivery_priority = fields.Selection([
        ('normal', 'Normal'),
        ('urgent', 'Urgent'),
        ('express', 'Express')
    ], string='Delivery Priority', default='normal')

    # Pathao automation flags
    pathao_auto_create = fields.Boolean(string='Auto Create Pathao Consignment', default=True,
                                       help="Automatically create Pathao consignment when order is confirmed")
    pathao_auto_send = fields.Boolean(string='Auto Send to Pathao', default=False,
                                     help="Automatically send consignment to Pathao API")

    # Integration fields
    steadfast_integration_status = fields.Selection([
        ('none', 'No Integration'),
        ('pending', 'Pending Creation'),
        ('created', 'Consignment Created'),
        ('sent', 'Sent to Steadfast'),
        ('tracking', 'In Transit'),
        ('delivered', 'Delivered'),
        ('failed', 'Failed')
    ], string='Steadfast Status', default='none', tracking=True)

    pathao_integration_status = fields.Selection([
        ('none', 'No Integration'),
        ('pending', 'Pending Creation'),
        ('created', 'Consignment Created'),
        ('sent', 'Sent to Pathao'),
        ('tracking', 'In Transit'),
        ('delivered', 'Delivered'),
        ('failed', 'Failed')
    ], string='Pathao Status', default='none', tracking=True)

    def action_confirm(self):
        """Override to auto-create consignments"""
        result = super(SaleOrderAutomation, self).action_confirm()

        # Auto-create consignments for confirmed orders
        for order in self:
            # Steadfast auto-creation
            if order.steadfast_auto_create and order._should_create_steadfast_consignment():
                try:
                    order._auto_create_steadfast_consignment()
                except Exception as e:
                    _logger.error(f"Failed to auto-create Steadfast consignment for order {order.name}: {str(e)}")
                    order.message_post(
                        body=_("Failed to auto-create Steadfast consignment: %s") % str(e),
                        subject=_("Steadfast Auto-Creation Error")
                    )

            # Pathao auto-creation
            if order.pathao_auto_create and order._should_create_pathao_consignment():
                try:
                    order._auto_create_pathao_consignment()
                except Exception as e:
                    _logger.error(f"Failed to auto-create Pathao consignment for order {order.name}: {str(e)}")
                    order.message_post(
                        body=_("Failed to auto-create Pathao consignment: %s") % str(e),
                        subject=_("Pathao Auto-Creation Error")
                    )

        return result

    def _should_create_steadfast_consignment(self):
        """Check if order should create Steadfast consignment"""
        # Check if order has Steadfast delivery method
        if self.carrier_id and self.carrier_id.delivery_type == 'steadfast':
            return True

        # Check if customer prefers Steadfast delivery
        if self.partner_id.steadfast_preferred_delivery:
            return True

        # Check if order is for e-commerce (website orders)
        if self.origin and 'website' in self.origin.lower():
            return True

        # Check if order has delivery address and COD payment
        if self.partner_shipping_id and self.payment_term_id:
            if 'cod' in self.payment_term_id.name.lower():
                return True

        return False

    def _auto_create_steadfast_consignment(self):
        """Automatically create Steadfast consignment from order"""
        self.ensure_one()

        if self.steadfast_consignment_ids:
            _logger.info(f"Consignment already exists for order {self.name}")
            return self.steadfast_consignment_ids[0]

        # Get or create Steadfast configuration
        config = self.env['steadfast.configuration'].search([
            ('active', '=', True),
            ('company_id', '=', self.company_id.id)
        ], limit=1)

        if not config:
            raise UserError(_("No active Steadfast configuration found for company %s") % self.company_id.name)

        # Prepare consignment data from order
        consignment_data = self._prepare_steadfast_consignment_from_order()
        consignment_data['config_id'] = config.id

        # Create consignment
        consignment = self.env['steadfast.consignment'].create(consignment_data)

        # Update integration status
        self.steadfast_integration_status = 'created'

        # Auto-send if enabled
        if self.steadfast_auto_send:
            try:
                consignment.send_to_steadfast()
                self.steadfast_integration_status = 'sent'

                self.message_post(
                    body=_("Steadfast consignment auto-created and sent. Tracking: %s") % consignment.tracking_code,
                    subject=_("Steadfast Delivery Created")
                )
            except Exception as e:
                _logger.error(f"Failed to auto-send consignment: {str(e)}")
                self.message_post(
                    body=_("Consignment created but failed to send: %s") % str(e),
                    subject=_("Steadfast Send Error")
                )
        else:
            self.message_post(
                body=_("Steadfast consignment auto-created: %s") % consignment.display_name,
                subject=_("Steadfast Delivery Created")
            )

        return consignment

    def _prepare_steadfast_consignment_from_order(self):
        """Prepare consignment data from sale order with smart defaults"""
        self.ensure_one()

        # Get shipping partner (customer or delivery address)
        shipping_partner = self.partner_shipping_id or self.partner_id

        # Prepare recipient information
        recipient_name = shipping_partner.name
        recipient_phone = shipping_partner.phone or ''
        recipient_email = shipping_partner.email

        # Alternative phone logic (mobile field not available in basic res.partner)
        alternative_phone = None

        # Build address
        address_parts = []
        if shipping_partner.street:
            address_parts.append(shipping_partner.street)
        if shipping_partner.street2:
            address_parts.append(shipping_partner.street2)
        if shipping_partner.city:
            address_parts.append(shipping_partner.city)
        if shipping_partner.state_id:
            address_parts.append(shipping_partner.state_id.name)
        if shipping_partner.zip:
            address_parts.append(shipping_partner.zip)

        recipient_address = ', '.join(filter(None, address_parts))

        # Calculate COD amount using the same logic as Pathao
        cod_amount = 0.0
        unpaid_amount = 0.0

        # Calculate COD amount based on unpaid invoices
        for invoice in self.invoice_ids.filtered(lambda inv: inv.state == 'posted'):
            if invoice.payment_state in ['not_paid', 'partial']:
                unpaid_amount += invoice.amount_residual

        # If no invoices or all paid, use order total for new orders (including website orders)
        if not self.invoice_ids or unpaid_amount == 0:
            cod_amount = self.amount_total
        else:
            cod_amount = unpaid_amount

        # Determine delivery type
        delivery_type = getattr(self, 'preferred_delivery_type', 'regular')
        if self.carrier_id and hasattr(self.carrier_id, 'steadfast_delivery_type'):
            delivery_type = self.carrier_id.steadfast_delivery_type

        # Prepare item description
        items = []
        total_weight = 0
        for line in self.order_line:
            if line.product_id and line.product_uom_qty > 0:
                item_desc = f"{line.product_id.name}"
                if line.product_uom_qty != 1:
                    item_desc += f" (Qty: {int(line.product_uom_qty)})"
                items.append(item_desc)

                # Calculate weight
                if line.product_id.weight:
                    total_weight += line.product_id.weight * line.product_uom_qty

        item_description = '; '.join(items)

        # Prepare delivery notes
        notes = []
        # Safely check if delivery_instructions field exists
        if hasattr(self, 'delivery_instructions') and self.delivery_instructions:
            notes.append(self.delivery_instructions)
        if self.note:
            notes.append(f"Order Note: {self.note}")
        if self.steadfast_delivery_priority != 'normal':
            notes.append(f"Priority: {self.steadfast_delivery_priority.upper()}")

        delivery_note = ' | '.join(notes)

        return {
            'invoice_reference': self.name,
            'sale_order_id': self.id,
            'partner_id': shipping_partner.id,
            'recipient_name': recipient_name,
            'recipient_phone': recipient_phone or '',
            'alternative_phone': alternative_phone,
            'recipient_email': recipient_email,
            'recipient_address': recipient_address,
            'delivery_type': delivery_type,
            'cod_amount': cod_amount,
            'item_description': item_description,
            'note': delivery_note,
            'total_lot': len([line for line in self.order_line if line.product_id and line.product_uom_qty > 0]),
            'state': 'draft'
        }

    def _should_create_pathao_consignment(self):
        """Check if order should create Pathao consignment"""
        # Check if order has Pathao delivery method
        if self.carrier_id and self.carrier_id.delivery_type == 'pathao':
            return True

        # Check if customer prefers Pathao delivery (safely check if field exists)
        if hasattr(self.partner_id, 'pathao_preferred_delivery') and self.partner_id.pathao_preferred_delivery:
            return True

        # Check if order is for e-commerce (website orders) with Pathao method
        if self.origin and 'website' in self.origin.lower() and self.carrier_id:
            if self.carrier_id.delivery_type == 'pathao':
                return True

        return False

    def _auto_create_pathao_consignment(self):
        """Automatically create Pathao consignment from order"""
        self.ensure_one()

        if self.pathao_consignment_ids:
            _logger.info(f"Pathao consignment already exists for order {self.name}")
            return self.pathao_consignment_ids[0]

        # Get or create Pathao configuration
        config = self.env['pathao.configuration'].search([
            ('is_active', '=', True),
            ('company_id', '=', self.company_id.id)
        ], limit=1)

        if not config:
            raise UserError(_("No active Pathao configuration found for company %s") % self.company_id.name)

        # Prepare consignment data from order
        consignment_data = self._prepare_pathao_consignment_from_order()
        consignment_data['config_id'] = config.id

        # Set default store from configuration
        if config.default_store_id:
            consignment_data['store_id'] = config.default_store_id.id
        else:
            # Try to find any available store for this configuration
            available_store = self.env['pathao.store'].search([
                ('config_id', '=', config.id)
            ], limit=1)
            if available_store:
                consignment_data['store_id'] = available_store.id
            else:
                raise UserError(_("No Pathao store found for configuration '%s'. Please configure a default store or create at least one store.") % config.name)

        # Create consignment
        consignment = self.env['pathao.consignment'].create(consignment_data)

        # Update integration status
        self.pathao_integration_status = 'created'

        # Auto-send if enabled
        if self.pathao_auto_send:
            try:
                consignment.send_to_pathao()
                self.pathao_integration_status = 'sent'

                self.message_post(
                    body=_("Pathao consignment auto-created and sent. Consignment ID: %s") % consignment.consignment_id,
                    subject=_("Pathao Delivery Created")
                )
            except Exception as e:
                _logger.error(f"Failed to auto-send Pathao consignment: {str(e)}")
                self.message_post(
                    body=_("Pathao consignment created but failed to send: %s") % str(e),
                    subject=_("Pathao Send Error")
                )
        else:
            self.message_post(
                body=_("Pathao consignment auto-created: %s") % consignment.display_name,
                subject=_("Pathao Delivery Created")
            )

        return consignment

    def _prepare_pathao_consignment_from_order(self):
        """Prepare Pathao consignment data from sale order with smart defaults"""
        self.ensure_one()

        # Get shipping partner (customer or delivery address)
        shipping_partner = self.partner_shipping_id or self.partner_id

        # Prepare recipient information
        recipient_name = shipping_partner.name
        # Safely get phone - mobile field might not exist on basic res.partner
        recipient_phone = shipping_partner.phone or (hasattr(shipping_partner, 'mobile') and shipping_partner.mobile) or ''
        recipient_secondary_phone = None

        # Build address
        address_parts = []
        if shipping_partner.street:
            address_parts.append(shipping_partner.street)
        if shipping_partner.street2:
            address_parts.append(shipping_partner.street2)
        if shipping_partner.city:
            address_parts.append(shipping_partner.city)
        if shipping_partner.state_id:
            address_parts.append(shipping_partner.state_id.name)
        if shipping_partner.zip:
            address_parts.append(shipping_partner.zip)

        recipient_address = ', '.join(filter(None, address_parts))

        # Calculate COD amount using the same logic as Pathao
        cod_amount = 0.0
        unpaid_amount = 0.0

        # Calculate COD amount based on unpaid invoices
        for invoice in self.invoice_ids.filtered(lambda inv: inv.state == 'posted'):
            if invoice.payment_state in ['not_paid', 'partial']:
                unpaid_amount += invoice.amount_residual

        # If no invoices or all paid, use order total for new orders (including website orders)
        if not self.invoice_ids or unpaid_amount == 0:
            cod_amount = self.amount_total
        else:
            cod_amount = unpaid_amount

        # Prepare item description
        items = []
        total_weight = 0
        for line in self.order_line:
            if line.product_id and line.product_uom_qty > 0:
                item_desc = f"{line.product_id.name}"
                if line.product_uom_qty != 1:
                    item_desc += f" (Qty: {int(line.product_uom_qty)})"
                items.append(item_desc)

                # Calculate weight
                if line.product_id.weight:
                    total_weight += line.product_id.weight * line.product_uom_qty

        item_description = '; '.join(items)

        # Prepare special instructions
        instructions = []
        # Safely check if delivery_instructions field exists
        if hasattr(self, 'delivery_instructions') and self.delivery_instructions:
            instructions.append(self.delivery_instructions)
        if self.note:
            instructions.append(f"Order Note: {self.note}")

        special_instruction = ' | '.join(instructions)

        return {
            'merchant_order_id': self.name,
            'sale_order_id': self.id,
            'partner_id': shipping_partner.id,
            'recipient_name': recipient_name,
            'recipient_phone': recipient_phone,
            'recipient_secondary_phone': recipient_secondary_phone,
            'recipient_address': recipient_address,
            'item_quantity': len([line for line in self.order_line if line.product_id and line.product_uom_qty > 0]),
            'item_weight': max(total_weight, 1.0),  # Minimum 1kg
            'item_description': item_description,
            'amount_to_collect': cod_amount,
            'special_instruction': special_instruction,
            'state': 'draft'
        }

    @api.model
    def _cron_process_pending_steadfast_orders(self):
        """Cron job to process pending Steadfast orders"""
        pending_orders = self.search([
            ('state', 'in', ['sale', 'done']),
            ('steadfast_integration_status', '=', 'none'),
            ('steadfast_auto_create', '=', True),
            ('steadfast_consignment_count', '=', 0)
        ])

        _logger.info(f"Processing {len(pending_orders)} pending Steadfast orders")

        success_count = 0
        error_count = 0

        for order in pending_orders:
            try:
                if order._should_create_steadfast_consignment():
                    order.steadfast_integration_status = 'pending'
                    order._auto_create_steadfast_consignment()
                    success_count += 1
                else:
                    # Mark as no integration needed
                    order.steadfast_integration_status = 'none'
            except Exception as e:
                error_count += 1
                _logger.error(f"Failed to process order {order.name}: {str(e)}")
                order.steadfast_integration_status = 'failed'
                order.message_post(
                    body=_("Auto-processing failed: %s") % str(e),
                    subject=_("Steadfast Auto-Processing Error")
                )

        _logger.info(f"Steadfast order processing completed. Success: {success_count}, Errors: {error_count}")

    @api.model
    def _cron_process_pending_pathao_orders(self):
        """Cron job to process pending Pathao orders"""
        pending_orders = self.search([
            ('state', 'in', ['sale', 'done']),
            ('pathao_integration_status', '=', 'none'),
            ('pathao_auto_create', '=', True),
            ('pathao_consignment_count', '=', 0)
        ])

        _logger.info(f"Processing {len(pending_orders)} pending Pathao orders")

        success_count = 0
        error_count = 0

        for order in pending_orders:
            try:
                if order._should_create_pathao_consignment():
                    order.pathao_integration_status = 'pending'
                    order._auto_create_pathao_consignment()
                    success_count += 1
                else:
                    # Mark as no integration needed
                    order.pathao_integration_status = 'none'
            except Exception as e:
                error_count += 1
                _logger.error(f"Failed to process Pathao order {order.name}: {str(e)}")
                order.pathao_integration_status = 'failed'
                order.message_post(
                    body=_("Pathao auto-processing failed: %s") % str(e),
                    subject=_("Pathao Auto-Processing Error")
                )

        _logger.info(f"Pathao order processing completed. Success: {success_count}, Errors: {error_count}")

    def action_update_steadfast_status(self):
        """Update Steadfast integration status based on consignments"""
        for order in self:
            if not order.steadfast_consignment_ids:
                order.steadfast_integration_status = 'none'
                continue

            # Get latest consignment status
            latest_consignment = order.steadfast_consignment_ids.sorted('create_date', reverse=True)[0]

            if latest_consignment.state == 'draft':
                order.steadfast_integration_status = 'created'
            elif latest_consignment.state == 'sent':
                order.steadfast_integration_status = 'sent'
            elif latest_consignment.state == 'in_transit':
                order.steadfast_integration_status = 'tracking'
            elif latest_consignment.state == 'delivered':
                order.steadfast_integration_status = 'delivered'
            elif latest_consignment.state == 'error':
                order.steadfast_integration_status = 'failed'

    def action_create_and_send_steadfast(self):
        """Manual action to create and send consignment"""
        self.ensure_one()

        if not self.steadfast_consignment_ids:
            consignment = self._auto_create_steadfast_consignment()
        else:
            consignment = self.steadfast_consignment_ids[0]

        if consignment.state == 'draft':
            consignment.send_to_steadfast()

        self.action_update_steadfast_status()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Steadfast Consignment'),
            'res_model': 'steadfast.consignment',
            'res_id': consignment.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_update_pathao_status(self):
        """Update Pathao integration status based on consignments"""
        for order in self:
            if not order.pathao_consignment_ids:
                order.pathao_integration_status = 'none'
                continue

            # Get latest consignment status
            latest_consignment = order.pathao_consignment_ids.sorted('create_date', reverse=True)[0]

            if latest_consignment.state == 'draft':
                order.pathao_integration_status = 'created'
            elif latest_consignment.state == 'sent':
                order.pathao_integration_status = 'sent'
            elif latest_consignment.state in ['pending', 'in_transit']:
                order.pathao_integration_status = 'tracking'
            elif latest_consignment.state == 'delivered':
                order.pathao_integration_status = 'delivered'
            elif latest_consignment.state in ['cancelled', 'delivery_failed']:
                order.pathao_integration_status = 'failed'

    def action_create_and_send_pathao(self):
        """Manual action to create and send Pathao consignment"""
        self.ensure_one()

        if not self.pathao_consignment_ids:
            consignment = self._auto_create_pathao_consignment()
        else:
            consignment = self.pathao_consignment_ids[0]

        if consignment.state == 'draft':
            consignment.send_to_pathao()

        self.action_update_pathao_status()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Pathao Consignment'),
            'res_model': 'pathao.consignment',
            'res_id': consignment.id,
            'view_mode': 'form',
            'target': 'current',
        }