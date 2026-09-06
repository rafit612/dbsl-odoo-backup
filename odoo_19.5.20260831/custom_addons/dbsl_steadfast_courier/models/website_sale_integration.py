from odoo import models, fields, api, _
from odoo.http import request
import logging

_logger = logging.getLogger(__name__)


class WebsiteSaleOrder(models.Model):
    _inherit = 'sale.order'

    # Website integration fields
    website_steadfast_enabled = fields.Boolean(string='Website Steadfast Enabled', default=True,
                                              help="Enable Steadfast delivery for website orders")
    website_delivery_preference = fields.Selection([
        ('auto', 'Automatic Selection'),
        ('steadfast_only', 'Steadfast Only'),
        ('exclude_steadfast', 'Exclude Steadfast')
    ], string='Website Delivery Preference', default='auto')

    def _cart_update_steadfast_delivery(self):
        """Update Steadfast delivery options in cart"""
        if not hasattr(self, 'website_id') or not self.website_id:
            return

        # Check if customer address is suitable for Steadfast
        if self.partner_shipping_id:
            availability = self.partner_shipping_id.check_steadfast_service_availability()
            if availability['available']:
                # Enable Steadfast auto-creation for website orders
                self.steadfast_auto_create = True

                # Set preferred delivery type based on customer preference
                if self.partner_shipping_id.steadfast_preferred_delivery:
                    self.preferred_delivery_type = self.partner_shipping_id.steadfast_delivery_type_preference


class WebsiteDeliveryIntegration(models.Model):
    _inherit = 'website'

    # Steadfast website settings
    steadfast_enabled = fields.Boolean(string='Enable Steadfast Delivery', default=True,
                                      help="Enable Steadfast delivery option on website")
    steadfast_auto_select = fields.Boolean(string='Auto-select Steadfast', default=False,
                                          help="Automatically select Steadfast delivery when available")
    steadfast_cod_enabled = fields.Boolean(string='Enable COD for Steadfast', default=True,
                                          help="Allow Cash on Delivery for Steadfast orders")
    steadfast_display_tracking = fields.Boolean(string='Display Tracking Info', default=True,
                                               help="Show tracking information on order confirmation")

    # Delivery areas configuration
    steadfast_delivery_areas = fields.Text(string='Steadfast Delivery Areas',
                                          default='Dhaka, Chittagong, Sylhet, Rajshahi, Barisal, Rangpur, Khulna, Mymensingh',
                                          help="Comma-separated list of areas where Steadfast delivers")

    def get_steadfast_delivery_options(self, order):
        """Get available Steadfast delivery options for an order"""
        if not self.steadfast_enabled or not order:
            return []

        options = []

        # Check if delivery address is serviceable
        shipping_partner = order.partner_shipping_id or order.partner_id
        if shipping_partner:
            availability = shipping_partner.check_steadfast_service_availability()
            if availability['available']:
                # Get Steadfast delivery carriers
                steadfast_carriers = self.env['delivery.carrier'].search([
                    ('delivery_type', '=', 'steadfast'),
                    ('website_published', '=', True),
                    ('company_id', '=', order.company_id.id)
                ])

                for carrier in steadfast_carriers:
                    try:
                        rate_result = carrier.rate_shipment(order)
                        if rate_result['success']:
                            options.append({
                                'carrier': carrier,
                                'price': rate_result['price'],
                                'delivery_type': carrier.steadfast_delivery_type,
                                'estimated_delivery': self._get_estimated_delivery_time(carrier),
                                'cod_available': self.steadfast_cod_enabled
                            })
                    except Exception as e:
                        _logger.warning(f"Failed to get rate for carrier {carrier.name}: {str(e)}")

        return options

    def _get_estimated_delivery_time(self, carrier):
        """Get estimated delivery time for carrier"""
        # Default delivery times (could be enhanced with API data)
        if carrier.steadfast_delivery_type == '0':  # Home delivery
            return "2-3 business days"
        else:  # Hub pickup
            return "1-2 business days"


class SaleOrderWebsiteAutomation(models.Model):
    _inherit = 'sale.order'

    def _website_product_id_change(self, order_id, product_id, qty=0):
        """Override to handle Steadfast delivery updates"""
        result = super(SaleOrderWebsiteAutomation, self)._website_product_id_change(order_id, product_id, qty)

        # Update Steadfast delivery options when products change
        order = self.browse(order_id) if order_id else None
        if order and hasattr(order, 'website_id') and order.website_id and hasattr(order.website_id, 'steadfast_enabled') and order.website_id.steadfast_enabled:
            order._cart_update_steadfast_delivery()

        return result

    def action_confirm(self):
        """Override to handle website order confirmation"""
        result = super(SaleOrderWebsiteAutomation, self).action_confirm()

        # Handle website orders with Steadfast delivery
        for order in self:
            # Check if website_id field exists (requires website_sale module)
            if hasattr(order, 'website_id') and order.website_id and hasattr(order, 'website_steadfast_enabled') and order.website_steadfast_enabled:
                # Check if order should use Steadfast
                if order._should_use_steadfast_for_website():
                    order.steadfast_auto_create = True

                    # Auto-send if configured
                    website_config = order.website_id
                    if hasattr(website_config, 'steadfast_auto_send') and website_config.steadfast_auto_send:
                        order.steadfast_auto_send = True

        return result

    def _should_use_steadfast_for_website(self):
        """Check if website order should use Steadfast"""
        self.ensure_one()

        # Check website delivery preference
        if self.website_delivery_preference == 'exclude_steadfast':
            return False
        elif self.website_delivery_preference == 'steadfast_only':
            return True

        # Auto selection logic
        if hasattr(self, 'website_id') and self.website_id and hasattr(self.website_id, 'steadfast_auto_select') and self.website_id.steadfast_auto_select:
            # Check if customer address is serviceable
            shipping_partner = self.partner_shipping_id or self.partner_id
            if shipping_partner:
                availability = shipping_partner.check_steadfast_service_availability()
                return availability['available']

        # Check if Steadfast carrier is selected
        if self.carrier_id and self.carrier_id.delivery_type == 'steadfast':
            return True

        return False


class PaymentTransactionSteadfast(models.Model):
    _inherit = 'payment.transaction'

    def _set_done(self):
        """Override to handle COD orders with Steadfast"""
        result = super(PaymentTransactionSteadfast, self)._set_done()

        # Handle COD orders
        for tx in self:
            if tx.sale_order_ids:
                for order in tx.sale_order_ids:
                    # Check if this is a COD order with Steadfast delivery
                    if (tx.provider_code == 'cod' and
                        order.carrier_id and
                        order.carrier_id.delivery_type == 'steadfast'):

                        # Ensure COD amount is set correctly in consignment
                        for consignment in order.steadfast_consignment_ids:
                            if consignment.cod_amount != order.amount_total:
                                consignment.cod_amount = order.amount_total

                                # Update consignment in Steadfast if already sent
                                if consignment.consignment_id:
                                    consignment.message_post(
                                        body=_("COD amount updated to %.2f after payment confirmation") % order.amount_total
                                    )

        return result


class AccountMove(models.Model):
    _inherit = 'account.move'

    def action_post(self):
        """Override to handle invoice posting with Steadfast orders"""
        result = super(AccountMove, self).action_post()

        # Handle invoice posting for Steadfast orders
        for move in self:
            if move.move_type == 'out_invoice' and move.invoice_origin:
                # Find related sale orders
                sale_orders = self.env['sale.order'].search([
                    ('name', '=', move.invoice_origin)
                ])

                for order in sale_orders:
                    if order.steadfast_consignment_ids:
                        for consignment in order.steadfast_consignment_ids:
                            # Update consignment with invoice information
                            consignment.message_post(
                                body=_("Invoice %s posted for this consignment") % move.name,
                                subject=_("Invoice Posted")
                            )

                            # If COD order, ensure amounts match
                            if consignment.cod_amount > 0 and consignment.cod_amount != move.amount_total:
                                consignment.message_post(
                                    body=_("COD amount difference detected. Consignment: %.2f, Invoice: %.2f") % (
                                        consignment.cod_amount, move.amount_total
                                    ),
                                    subject=_("COD Amount Check")
                                )

        return result