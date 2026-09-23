# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    # Pathao Integration Fields
    pathao_consignment_ids = fields.One2many('pathao.consignment', 'sale_order_id', string='Pathao Consignments')
    pathao_consignment_count = fields.Integer(string='Pathao Consignments', compute='_compute_pathao_consignment_count')
    pathao_delivery_status = fields.Selection([
        ('not_sent', 'Not Sent'),
        ('sent', 'Sent to Pathao'),
        ('in_transit', 'In Transit'),
        ('delivered', 'Delivered'),
        ('partial_delivered', 'Partially Delivered'),
        ('failed', 'Delivery Failed'),
        ('returned', 'Returned')
    ], string='Pathao Delivery Status', compute='_compute_pathao_delivery_status', store=True)

    @api.depends('pathao_consignment_ids')
    def _compute_pathao_consignment_count(self):
        for order in self:
            order.pathao_consignment_count = len(order.pathao_consignment_ids)

    @api.depends('pathao_consignment_ids.state')
    def _compute_pathao_delivery_status(self):
        for order in self:
            if not order.pathao_consignment_ids:
                order.pathao_delivery_status = 'not_sent'
            else:
                states = order.pathao_consignment_ids.mapped('state')
                if all(state == 'delivered' for state in states):
                    order.pathao_delivery_status = 'delivered'
                elif any(state == 'delivered' for state in states):
                    order.pathao_delivery_status = 'partial_delivered'
                elif any(state in ['in_transit', 'pending', 'at_sorting_hub', 'assigned_for_delivery'] for state in states):
                    order.pathao_delivery_status = 'in_transit'
                elif any(state == 'sent' for state in states):
                    order.pathao_delivery_status = 'sent'
                elif any(state == 'delivery_failed' for state in states):
                    order.pathao_delivery_status = 'failed'
                elif any(state == 'returned' for state in states):
                    order.pathao_delivery_status = 'returned'
                else:
                    order.pathao_delivery_status = 'not_sent'

    def action_create_pathao_consignment(self):
        """Create Pathao consignment from sale order"""
        self.ensure_one()

        if not self.partner_shipping_id and not self.partner_id:
            raise ValidationError(_('Please set a delivery address for this order.'))

        # Get active Pathao configuration
        pathao_config = self.env['pathao.configuration'].search([('is_active', '=', True)], limit=1)
        if not pathao_config:
            raise ValidationError(_('No active Pathao configuration found. Please configure Pathao first.'))

        # Get default store
        default_store = pathao_config.default_store_id
        if not default_store:
            # Get first available store
            default_store = self.env['pathao.store'].search([('config_id', '=', pathao_config.id), ('is_active', '=', True)], limit=1)
            if not default_store:
                raise ValidationError(_('No active Pathao store found. Please sync stores first.'))

        # Prepare delivery address
        delivery_partner = self.partner_shipping_id or self.partner_id
        address_parts = []
        if delivery_partner.street:
            address_parts.append(delivery_partner.street)
        if delivery_partner.street2:
            address_parts.append(delivery_partner.street2)
        if delivery_partner.city:
            address_parts.append(delivery_partner.city)
        if delivery_partner.state_id:
            address_parts.append(delivery_partner.state_id.name)
        if delivery_partner.country_id:
            address_parts.append(delivery_partner.country_id.name)

        recipient_address = ', '.join(address_parts)

        # Calculate COD amount using the same logic as Steadfast
        cod_amount = 0.0
        unpaid_amount = 0.0

        # Calculate COD amount based on unpaid invoices (same as Steadfast)
        for invoice in self.invoice_ids.filtered(lambda inv: inv.state == 'posted'):
            if invoice.payment_state in ['not_paid', 'partial']:
                unpaid_amount += invoice.amount_residual

        # If no invoices or all paid, use order total for new orders
        if not self.invoice_ids or unpaid_amount == 0:
            cod_amount = self.amount_total
        else:
            cod_amount = unpaid_amount

        # Calculate total weight
        total_weight = sum(self.order_line.mapped(lambda line: line.product_id.weight * line.product_uom_qty))
        item_weight = max(total_weight, 0.5)  # Minimum 0.5 KG

        # Prepare item description
        items = self.order_line.mapped(lambda line: f"{line.product_id.name} (x{int(line.product_uom_qty)})")
        item_description = ', '.join(items[:3])  # First 3 items
        if len(items) > 3:
            item_description += f' and {len(items) - 3} more items'

        # Create Pathao consignment
        consignment_data = {
            'config_id': pathao_config.id,
            'store_id': default_store.id,
            'sale_order_id': self.id,
            'partner_id': self.partner_id.id,
            'merchant_order_id': self.name,

            # Recipient Information
            'recipient_name': delivery_partner.name,
            'recipient_phone': delivery_partner.phone or delivery_partner.mobile,
            'recipient_address': recipient_address,

            # Item Details
            'item_quantity': int(sum(self.order_line.mapped('product_uom_qty'))),
            'item_weight': item_weight,
            'item_description': item_description,
            'amount_to_collect': cod_amount,

            # Default delivery settings
            'delivery_type': '48',  # Normal delivery
            'item_type': '2',  # Parcel
        }

        # Note: Using phone field only as mobile field is not standard in Odoo 19
        # Secondary phone can be added later if needed

        # Add price calculation using Pathao API if smart address is available
        if self.pathao_city_id and self.pathao_zone_id:
            try:
                config = self.env['pathao.configuration'].search([('is_active', '=', True)], limit=1)
                if config and config.default_store_id:
                    price_data = config.calculate_price(
                        store_id=config.default_store_id.pathao_store_id,
                        item_type=2,  # Parcel
                        delivery_type=48,  # Normal delivery
                        item_weight=item_weight,
                        recipient_city=int(self.pathao_city_id),
                        recipient_zone=int(self.pathao_zone_id)
                    )
                    consignment_data['estimated_price'] = price_data.get('final_price', 0)
            except:
                pass  # Use default pricing if API fails

        pathao_consignment = self.env['pathao.consignment'].create(consignment_data)

        # Post tracking information to chatter
        self._post_tracking_to_chatter('pathao', pathao_consignment)

        return {
            'type': 'ir.actions.act_window',
            'name': _('Pathao Consignment'),
            'res_model': 'pathao.consignment',
            'res_id': pathao_consignment.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_view_pathao_consignments(self):
        """View all Pathao consignments for this order"""
        self.ensure_one()

        action = self.env.ref('dbsl_steadfast_courier.action_pathao_consignment').read()[0]

        if len(self.pathao_consignment_ids) > 1:
            action['domain'] = [('id', 'in', self.pathao_consignment_ids.ids)]
        elif len(self.pathao_consignment_ids) == 1:
            action['views'] = [(self.env.ref('dbsl_steadfast_courier.view_pathao_consignment_form').id, 'form')]
            action['res_id'] = self.pathao_consignment_ids.id
        else:
            action = self.action_create_pathao_consignment()

        return action

    def action_send_to_pathao(self):
        """Send all draft Pathao consignments to Pathao"""
        self.ensure_one()

        draft_consignments = self.pathao_consignment_ids.filtered(lambda c: c.state == 'draft')
        if not draft_consignments:
            raise ValidationError(_('No draft Pathao consignments found for this order.'))

        for consignment in draft_consignments:
            consignment.send_to_pathao()

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'message': _('Pathao consignments sent successfully!'),
                'type': 'success',
                'sticky': False,
            }
        }


class DeliveryCarrier(models.Model):
    _inherit = 'delivery.carrier'

    delivery_type = fields.Selection(selection_add=[
        ('pathao', 'Pathao Courier')
    ], ondelete={'pathao': 'set default'})

    pathao_config_id = fields.Many2one('pathao.configuration', string='Pathao Configuration')
    pathao_store_id = fields.Many2one('pathao.store', string='Pathao Store')
    pathao_delivery_type = fields.Selection([
        ('48', 'Normal Delivery (48 hours)'),
        ('12', 'On Demand Delivery (12 hours)')
    ], string='Pathao Delivery Type', default='48')
    pathao_item_type = fields.Selection([
        ('1', 'Document'),
        ('2', 'Parcel')
    ], string='Pathao Item Type', default='2')

    @api.onchange('pathao_config_id')
    def _onchange_pathao_config_id(self):
        if self.pathao_config_id:
            return {'domain': {'pathao_store_id': [('config_id', '=', self.pathao_config_id.id)]}}
        else:
            return {'domain': {'pathao_store_id': []}}

    def pathao_rate_shipment(self, order):
        """Calculate Pathao shipping rate"""
        if not self.pathao_config_id or not self.pathao_store_id:
            return {'success': False, 'price': 0.0, 'error_message': 'Pathao configuration incomplete'}

        try:
            config = self.pathao_config_id
            if not config.access_token:
                config.issue_access_token()

            # Calculate total weight
            total_weight = sum(order.order_line.mapped(lambda line: line.product_id.weight * line.product_uom_qty))
            item_weight = max(total_weight, 0.5)  # Minimum 0.5 KG

            # Prepare delivery address for zone detection
            delivery_partner = order.partner_shipping_id or order.partner_id

            # Use default city/zone if not specified
            recipient_city = 1  # Default to Dhaka
            recipient_zone = 298  # Default zone

            url = f"{config.get_base_url()}/aladdin/api/v1/merchant/price-plan"

            payload = {
                "store_id": self.pathao_store_id.pathao_store_id,
                "item_type": int(self.pathao_item_type),
                "delivery_type": int(self.pathao_delivery_type),
                "item_weight": item_weight,
                "recipient_city": recipient_city,
                "recipient_zone": recipient_zone
            }

            import requests
            response = requests.post(url, json=payload, headers=config.get_headers())
            response.raise_for_status()

            data = response.json()
            price_data = data.get('data', {})

            return {
                'success': True,
                'price': price_data.get('final_price', 0),
                'error_message': False,
                'warning_message': False
            }

        except Exception as e:
            return {
                'success': False,
                'price': 0.0,
                'error_message': f'Pathao rate calculation failed: {str(e)}'
            }

    def pathao_send_shipping(self, pickings):
        """Create Pathao consignment for delivery"""
        res = []

        for picking in pickings:
            if not picking.sale_id:
                res.append({
                    'exact_price': 0.0,
                    'tracking_number': False
                })
                continue

            try:
                # Create Pathao consignment
                sale_order = picking.sale_id
                pathao_consignment = sale_order.action_create_pathao_consignment()

                if isinstance(pathao_consignment, dict) and pathao_consignment.get('res_id'):
                    consignment = self.env['pathao.consignment'].browse(pathao_consignment['res_id'])

                    # Send to Pathao
                    consignment.send_to_pathao()

                    res.append({
                        'exact_price': consignment.delivery_fee or 0.0,
                        'tracking_number': consignment.consignment_id or False
                    })
                else:
                    res.append({
                        'exact_price': 0.0,
                        'tracking_number': False
                    })

            except Exception as e:
                res.append({
                    'exact_price': 0.0,
                    'tracking_number': False
                })

        return res

    def pathao_get_tracking_link(self, picking):
        """Get Pathao tracking link"""
        if picking.carrier_tracking_ref:
            return f"https://pathao.com/track/{picking.carrier_tracking_ref}"
        return False

    def pathao_cancel_shipment(self, pickings):
        """Cancel Pathao shipment (if supported by API)"""
        # Pathao doesn't provide cancel API in the documentation
        # This would need to be handled manually through Pathao merchant panel
        return True