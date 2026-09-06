from odoo import models, fields, api, _
from odoo.exceptions import UserError
from .steadfast_api import SteadfastAPI


class SteadfastDeliveryCarrier(models.Model):
    _inherit = 'delivery.carrier'

    delivery_type = fields.Selection(selection_add=[
        ('steadfast', 'Steadfast Courier')
    ], ondelete={'steadfast': 'set default'})

    # Steadfast specific fields
    steadfast_config_id = fields.Many2one('steadfast.configuration', string='Steadfast Configuration',
                                         domain="[('company_id', '=', company_id)]")
    steadfast_delivery_type = fields.Selection([
        ('0', 'Home Delivery'),
        ('1', 'Point Delivery/Steadfast Hub Pick Up')
    ], string='Steadfast Delivery Type', default='0')

    # Pricing configuration
    steadfast_base_price = fields.Float(string='Base Delivery Price', default=0.0,
                                       help="Base delivery price for Steadfast")
    steadfast_per_kg_price = fields.Float(string='Price per KG', default=0.0,
                                         help="Additional price per kilogram")
    steadfast_cod_charge = fields.Float(string='COD Charge (%)', default=0.0,
                                       help="COD charge percentage")
    steadfast_min_cod_charge = fields.Float(string='Minimum COD Charge', default=0.0,
                                           help="Minimum COD charge amount")

    # Service areas
    steadfast_service_areas = fields.Text(string='Service Areas',
                                         help="Comma-separated list of service areas")

    @api.onchange('delivery_type')
    def _onchange_delivery_type_steadfast(self):
        if self.delivery_type == 'steadfast':
            if not self.steadfast_config_id:
                self.steadfast_config_id = self.env['steadfast.configuration'].search([
                    ('active', '=', True),
                    ('company_id', '=', self.company_id.id)
                ], limit=1)

    def steadfast_rate_shipment(self, order):
        """Calculate shipping rate for Steadfast delivery"""
        if self.delivery_type != 'steadfast':
            return {}

        if not self.steadfast_config_id:
            raise UserError(_("No Steadfast configuration found for this delivery method."))

        # Calculate base price
        price = self.steadfast_base_price

        # Add weight-based pricing
        total_weight = sum(line.product_id.weight * line.product_uom_qty for line in order.order_line)
        price += total_weight * self.steadfast_per_kg_price

        # Add COD charges if applicable
        is_cod = order.payment_term_id and 'cod' in order.payment_term_id.name.lower()
        if is_cod and self.steadfast_cod_charge > 0:
            cod_charge = order.amount_total * (self.steadfast_cod_charge / 100)
            if cod_charge < self.steadfast_min_cod_charge:
                cod_charge = self.steadfast_min_cod_charge
            price += cod_charge

        return {
            'success': True,
            'price': price,
            'error_message': False,
            'warning_message': False
        }

    def steadfast_send_shipping(self, pickings):
        """Send shipping request to Steadfast"""
        if self.delivery_type != 'steadfast':
            return {}

        result = []

        for picking in pickings:
            sale_order = picking.sale_id

            if not sale_order:
                result.append({
                    'exact_price': 0,
                    'tracking_number': False,
                    'error_message': _("No sale order found for this picking.")
                })
                continue

            try:
                # Create consignment record
                consignment_vals = self._prepare_steadfast_consignment_data(sale_order, picking)
                consignment = self.env['steadfast.consignment'].create(consignment_vals)

                # Send to Steadfast
                consignment.send_to_steadfast()

                # Update picking with tracking information
                picking.write({
                    'carrier_tracking_ref': consignment.tracking_code,
                })

                result.append({
                    'exact_price': self.steadfast_rate_shipment(sale_order)['price'],
                    'tracking_number': consignment.tracking_code,
                    'error_message': False
                })

            except Exception as e:
                result.append({
                    'exact_price': 0,
                    'tracking_number': False,
                    'error_message': str(e)
                })

        return result

    def _prepare_steadfast_consignment_data(self, sale_order, picking):
        """Prepare consignment data from sale order and picking"""
        partner = sale_order.partner_shipping_id or sale_order.partner_id

        # Calculate COD amount
        cod_amount = 0
        if sale_order.payment_term_id and 'cod' in sale_order.payment_term_id.name.lower():
            cod_amount = sale_order.amount_total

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
        for move in picking.move_ids:
            if move.product_id:
                items.append(f"{move.product_id.name} (Qty: {move.product_uom_qty})")

        item_description = '; '.join(items)

        return {
            'invoice_reference': sale_order.name,
            'sale_order_id': sale_order.id,
            'partner_id': partner.id,
            'recipient_name': partner.name,
            'recipient_phone': partner.phone or '',
            'recipient_email': partner.email,
            'recipient_address': address,
            'delivery_type': self.steadfast_delivery_type,
            'cod_amount': cod_amount,
            'item_description': item_description,
            'note': sale_order.note or '',
            'total_lot': len(picking.move_ids.filtered('product_id')),
            'config_id': self.steadfast_config_id.id,
        }

    def steadfast_get_tracking_link(self, picking):
        """Get tracking link for Steadfast consignment"""
        if not picking.carrier_tracking_ref:
            return False

        # Return Steadfast tracking URL
        return f"https://steadfast.com.bd/track/{picking.carrier_tracking_ref}"

    def steadfast_cancel_shipment(self, pickings):
        """Cancel Steadfast shipment - would need to create return request"""
        for picking in pickings:
            if picking.carrier_tracking_ref:
                # Find consignment
                consignment = self.env['steadfast.consignment'].search([
                    ('tracking_code', '=', picking.carrier_tracking_ref)
                ], limit=1)

                if consignment:
                    # Create return request
                    return_request = self.env['steadfast.return.request'].create({
                        'consignment_id': consignment.id,
                        'steadfast_consignment_id': consignment.consignment_id,
                        'reason': 'Shipment cancelled by sender',
                        'type': 'cancellation'
                    })
                    return_request.send_to_steadfast()

        return True

    @api.model
    def _get_steadfast_service_areas(self):
        """Get list of Steadfast service areas (could be enhanced with API call)"""
        # This could be populated from an API call or configuration
        return [
            'Dhaka', 'Chittagong', 'Sylhet', 'Rajshahi', 'Barisal', 'Rangpur', 'Khulna', 'Mymensingh'
        ]