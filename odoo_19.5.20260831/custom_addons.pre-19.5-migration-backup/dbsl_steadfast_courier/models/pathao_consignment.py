# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError
import requests
import json
from datetime import datetime, timedelta


class PathaoConsignment(models.Model):
    _name = 'pathao.consignment'
    _description = 'Pathao Consignment'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'
    _rec_name = 'display_name'

    # Basic Information
    display_name = fields.Char(string='Reference', compute='_compute_display_name', store=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)
    config_id = fields.Many2one('pathao.configuration', string='Pathao Configuration', required=True,
                                default=lambda self: self.env['pathao.configuration'].get_active_config())

    @api.depends('company_id')
    def _compute_active_store(self):
        """Get the currently active store for this consignment"""
        for record in self:
            active_store = self.env['store.information'].search([
                ('is_active', '=', True),
                ('company_id', '=', record.company_id.id)
            ], limit=1)
            record.active_store_id = active_store.id if active_store else False

    # Pathao Details
    consignment_id = fields.Char(string='Consignment ID', readonly=True, copy=False)
    merchant_order_id = fields.Char(string='Merchant Order ID')
    invoice_id = fields.Char(string='Invoice ID', readonly=True, copy=False)

    # Store Information
    store_id = fields.Many2one('pathao.store', string='Store', required=True)

    # Order References
    sale_order_id = fields.Many2one('sale.order', string='Sale Order')
    partner_id = fields.Many2one('res.partner', string='Customer')

    # Store Information
    active_store_id = fields.Many2one('store.information', string='Active Store',
                                     compute='_compute_active_store', store=True,
                                     help="Active store when this consignment was created")
    store_name = fields.Char(string='Store Name', related='active_store_id.name', store=True)
    store_mobile = fields.Char(string='Store Mobile', related='active_store_id.mobile', store=True)

    # Recipient Information
    recipient_name = fields.Char(string='Recipient Name', required=True)
    recipient_phone = fields.Char(string='Recipient Phone', required=True)
    recipient_secondary_phone = fields.Char(string='Secondary Phone')
    recipient_address = fields.Text(string='Recipient Address', required=True)

    # Location Information
    recipient_city = fields.Integer(string='City ID')
    recipient_zone = fields.Integer(string='Zone ID')
    recipient_area = fields.Integer(string='Area ID')

    # Smart Address Fields for UI
    delivery_city_id = fields.Many2one('pathao.city', string='Delivery City')
    delivery_zone_id = fields.Many2one('pathao.zone', string='Delivery Zone')
    delivery_area_id = fields.Many2one('pathao.area', string='Delivery Area')

    # Helper fields for filtering
    selected_city_id = fields.Integer(string='Selected City ID', related='delivery_city_id.city_id', store=False)
    selected_zone_id = fields.Integer(string='Selected Zone ID', related='delivery_zone_id.zone_id', store=False)
    smart_address = fields.Text(string='Smart Address', compute='_compute_smart_address', store=True)

    # Delivery Configuration
    delivery_type = fields.Selection([
        ('48', 'Normal Delivery (48 hours)'),
        ('12', 'On Demand Delivery (12 hours)')
    ], string='Delivery Type', default='48', required=True)

    item_type = fields.Selection([
        ('1', 'Document'),
        ('2', 'Parcel')
    ], string='Item Type', default='2', required=True)

    # Item Details
    item_quantity = fields.Integer(string='Item Quantity', default=1, required=True)
    item_weight = fields.Float(string='Item Weight (KG)', default=0.5, required=True)
    item_description = fields.Text(string='Item Description')
    special_instruction = fields.Text(string='Special Instructions')

    # Financial Information
    amount_to_collect = fields.Float(string='COD Amount', default=0.0)
    delivery_fee = fields.Float(string='Delivery Fee', readonly=True)
    delivery_paid = fields.Boolean(string='Delivery Paid Separately', default=False,
                                  help="Check if delivery fee is paid separately, otherwise it will be added to COD")
    total_cod_amount = fields.Float(string='Total COD', compute='_compute_total_cod_amount', store=True,
                                   help="Total amount including delivery fee that will be collected")

    # Status Information
    order_status = fields.Char(string='Order Status', readonly=True, tracking=True)
    order_status_slug = fields.Char(string='Status Slug', readonly=True)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('sent', 'Sent to Pathao'),
        ('pending', 'Pending Pickup'),
        ('pickup_cancelled', 'Pickup Cancelled'),
        ('at_sorting_hub', 'At Sorting Hub'),
        ('in_transit', 'In Transit'),
        ('received_at_last_mile', 'Received at Last Mile Hub'),
        ('assigned_for_delivery', 'Assigned for Delivery'),
        ('delivered', 'Delivered'),
        ('partial_delivery', 'Partial Delivery'),
        ('returned', 'Returned'),
        ('delivery_failed', 'Delivery Failed'),
        ('cancelled', 'Cancelled')
    ], string='State', default='draft', tracking=True)

    # Delivery Information
    collected_amount = fields.Float(string='Collected Amount', readonly=True)
    delivery_reason = fields.Text(string='Delivery Reason/Note', readonly=True)

    # Timestamps
    created_at = fields.Datetime(string='Created At', default=fields.Datetime.now, readonly=True)
    updated_at = fields.Datetime(string='Updated At', readonly=True)
    delivered_date = fields.Datetime(string='Delivered Date', readonly=True)
    last_status_sync = fields.Datetime(string='Last Status Sync', readonly=True)

    @api.depends('consignment_id', 'merchant_order_id', 'recipient_name')
    def _compute_display_name(self):
        for record in self:
            if record.consignment_id:
                record.display_name = f"PC-{record.consignment_id}"
            elif record.merchant_order_id:
                record.display_name = f"PO-{record.merchant_order_id}"
            elif record.recipient_name:
                record.display_name = f"Pathao-{record.recipient_name}"
            else:
                record.display_name = f"Pathao-{record.id}"

    @api.onchange('sale_order_id')
    def _onchange_sale_order_id(self):
        if self.sale_order_id:
            order = self.sale_order_id
            self.partner_id = order.partner_id
            self.recipient_name = order.partner_id.name
            self.recipient_phone = order.partner_id.phone or order.partner_id.mobile
            self.merchant_order_id = order.name

            # Set address
            if order.partner_shipping_id:
                address_parts = []
                if order.partner_shipping_id.street:
                    address_parts.append(order.partner_shipping_id.street)
                if order.partner_shipping_id.street2:
                    address_parts.append(order.partner_shipping_id.street2)
                if order.partner_shipping_id.city:
                    address_parts.append(order.partner_shipping_id.city)
                if order.partner_shipping_id.state_id:
                    address_parts.append(order.partner_shipping_id.state_id.name)
                self.recipient_address = ', '.join(address_parts)

            # Calculate COD amount - use sale order's COD amount which includes delivery
            if hasattr(order, 'cod_amount') and order.cod_amount > 0:
                self.amount_to_collect = order.cod_amount
            elif order.invoice_ids:
                unpaid_invoices = order.invoice_ids.filtered(lambda inv: inv.state == 'posted' and inv.payment_state in ['not_paid', 'partial'])
                self.amount_to_collect = sum(unpaid_invoices.mapped('amount_residual'))
            else:
                # For new orders without invoices, use total amount
                self.amount_to_collect = order.amount_total

            # Set item details
            total_qty = sum(order.order_line.mapped('product_uom_qty'))
            self.item_quantity = int(total_qty)

            # Calculate weight
            total_weight = sum(order.order_line.mapped(lambda line: line.product_id.weight * line.product_uom_qty))
            self.item_weight = max(total_weight, 0.5)  # Minimum 0.5 KG

    @api.onchange('delivery_city_id')
    def _onchange_delivery_city_id(self):
        """Auto-populate recipient_city when delivery_city_id changes"""
        if self.delivery_city_id:
            self.recipient_city = self.delivery_city_id.city_id
        else:
            self.recipient_city = False
            # Clear zone and area when city changes
            self.delivery_zone_id = False
            self.delivery_area_id = False
            self.recipient_zone = False
            self.recipient_area = False

    @api.onchange('delivery_zone_id')
    def _onchange_delivery_zone_id(self):
        """Auto-populate recipient_zone when delivery_zone_id changes"""
        if self.delivery_zone_id:
            self.recipient_zone = self.delivery_zone_id.zone_id
        else:
            self.recipient_zone = False
            # Clear area when zone changes
            self.delivery_area_id = False
            self.recipient_area = False

    @api.onchange('delivery_area_id')
    def _onchange_delivery_area_id(self):
        """Auto-populate recipient_area when delivery_area_id changes"""
        if self.delivery_area_id:
            self.recipient_area = self.delivery_area_id.area_id
        else:
            self.recipient_area = False

    @api.depends('amount_to_collect', 'delivery_fee', 'delivery_paid')
    def _compute_total_cod_amount(self):
        """Compute total COD amount including delivery fee that will be sent to Pathao"""
        for record in self:
            if record.delivery_paid:
                # Delivery paid separately, only collect COD amount
                record.total_cod_amount = record.amount_to_collect
            else:
                # Delivery not paid separately, add to COD (default behavior)
                record.total_cod_amount = record.amount_to_collect + record.delivery_fee

    def calculate_delivery_price(self):
        """Calculate delivery price using Pathao API"""
        if not all([self.store_id, self.item_type, self.delivery_type, self.item_weight]):
            raise ValidationError(_('Please fill all required fields before calculating price.'))

        config = self.config_id
        if not config.access_token:
            config.issue_access_token()

        url = f"{config.get_base_url()}/aladdin/api/v1/merchant/price-plan"

        payload = {
            "store_id": self.store_id.pathao_store_id,
            "item_type": int(self.item_type),
            "delivery_type": int(self.delivery_type),
            "item_weight": self.item_weight,
            "recipient_city": self.recipient_city,  # Default to Dhaka
            "recipient_zone": self.recipient_zone  # Default zone
        }

        try:
            response = requests.post(url, json=payload, headers=config.get_headers())
            response.raise_for_status()

            data = response.json()
            price_data = data.get('data', {})

            # Round up delivery fee to nearest 10
            delivery_fee = price_data.get('final_price', 0)
            if delivery_fee > 0:
                import math
                self.delivery_fee = math.ceil(delivery_fee / 10) * 10
            else:
                self.delivery_fee = delivery_fee

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'message': _('Delivery price calculated: ৳%.2f and added to COD amount') % self.delivery_fee,
                    'type': 'success',
                    'sticky': False,
                }
            }

        except requests.exceptions.RequestException as e:
            raise ValidationError(_('Failed to calculate delivery price: %s') % str(e))

    def send_to_pathao(self):
        """Send consignment to Pathao"""
        self._validate_consignment_data()

        config = self.config_id
        if not config.access_token:
            config.issue_access_token()

        url = f"{config.get_base_url()}/aladdin/api/v1/orders"

        payload = {
            "store_id": self.store_id.pathao_store_id,
            "merchant_order_id": self.merchant_order_id,
            "recipient_name": self.recipient_name,
            "recipient_phone": self.recipient_phone,
            "recipient_address": self.recipient_address,
            "delivery_type": int(self.delivery_type),
            "item_type": int(self.item_type),
            "item_quantity": self.item_quantity,
            "item_weight": self.item_weight,
            "amount_to_collect": int(self.amount_to_collect)
        }

        # Add optional fields
        if self.recipient_secondary_phone:
            payload["recipient_secondary_phone"] = self.recipient_secondary_phone
        if self.item_description:
            payload["item_description"] = self.item_description
        if self.special_instruction:
            payload["special_instruction"] = self.special_instruction

        # Location fields - Always include if user has selected them (mandatory city/zone, optional area)
        # Note: Pathao API docs say these are optional but recommended for accuracy
        if self.delivery_city_id and self.delivery_city_id.city_id:
            payload["recipient_city"] = self.delivery_city_id.city_id
        if self.delivery_zone_id and self.delivery_zone_id.zone_id:
            payload["recipient_zone"] = self.delivery_zone_id.zone_id
        if self.delivery_area_id and self.delivery_area_id.area_id:
            payload["recipient_area"] = self.delivery_area_id.area_id

        try:
            response = requests.post(url, json=payload, headers=config.get_headers())
            response.raise_for_status()

            data = response.json()
            result_data = data.get('data', {})

            self.write({
                'consignment_id': result_data.get('consignment_id'),
                'order_status': result_data.get('order_status'),
                'delivery_fee': result_data.get('delivery_fee'),
                'state': 'sent',
                'updated_at': fields.Datetime.now()
            })

            self.message_post(
                body=_('Consignment sent to Pathao successfully. Consignment ID: %s') % self.consignment_id
            )

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'message': _('Consignment sent to Pathao successfully!'),
                    'type': 'success',
                    'sticky': False,
                }
            }

        except requests.exceptions.RequestException as e:
            raise ValidationError(_('Failed to send consignment to Pathao: %s') % str(e))

    def create_bulk_orders(self, consignments):
        """Create multiple orders in bulk"""
        config = self.config_id
        if not config.access_token:
            config.issue_access_token()

        url = f"{config.get_base_url()}/aladdin/api/v1/orders/bulk"

        orders = []
        for consignment in consignments:
            consignment._validate_consignment_data()

            order_data = {
                "store_id": consignment.store_id.pathao_store_id,
                "merchant_order_id": consignment.merchant_order_id,
                "recipient_name": consignment.recipient_name,
                "recipient_phone": consignment.recipient_phone,
                "recipient_address": consignment.recipient_address,
                "delivery_type": int(consignment.delivery_type),
                "item_type": int(consignment.item_type),
                "item_quantity": consignment.item_quantity,
                "item_weight": consignment.item_weight,
                "amount_to_collect": int(consignment.amount_to_collect)
            }

            # Add optional fields
            if consignment.recipient_secondary_phone:
                order_data["recipient_secondary_phone"] = consignment.recipient_secondary_phone
            if consignment.item_description:
                order_data["item_description"] = consignment.item_description
            if consignment.special_instruction:
                order_data["special_instruction"] = consignment.special_instruction

            orders.append(order_data)

        payload = {"orders": orders}

        try:
            response = requests.post(url, json=payload, headers=config.get_headers())
            response.raise_for_status()

            # Mark all as sent
            consignments.write({
                'state': 'sent',
                'updated_at': fields.Datetime.now()
            })

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'message': _('Bulk orders sent to Pathao successfully!'),
                    'type': 'success',
                    'sticky': False,
                }
            }

        except requests.exceptions.RequestException as e:
            raise ValidationError(_('Failed to send bulk orders: %s') % str(e))

    def sync_order_status(self):
        """Sync order status from Pathao"""
        if not self.consignment_id:
            raise ValidationError(_('No consignment ID found. Cannot sync status.'))

        config = self.config_id
        if not config.access_token:
            config.issue_access_token()

        url = f"{config.get_base_url()}/aladdin/api/v1/orders/{self.consignment_id}/info"

        try:
            response = requests.get(url, headers=config.get_headers())
            response.raise_for_status()

            data = response.json()
            result_data = data.get('data', {})

            # Map Pathao status to internal state
            status_mapping = {
                'Pending': 'pending',
                'Pickup Cancelled': 'pickup_cancelled',
                'At the Sorting Hub': 'at_sorting_hub',
                'In Transit': 'in_transit',
                'Received at Last Mile Hub': 'received_at_last_mile',
                'Assigned for Delivery': 'assigned_for_delivery',
                'Delivered': 'delivered',
                'Partial Delivery': 'partial_delivery',
                'Return': 'returned',
                'Delivery Failed': 'delivery_failed'
            }

            old_status = self.state
            new_status = status_mapping.get(result_data.get('order_status_slug', ''), self.state)

            self.write({
                'order_status': result_data.get('order_status'),
                'order_status_slug': result_data.get('order_status_slug'),
                'state': new_status,
                'updated_at': fields.Datetime.now(),
                'last_status_sync': fields.Datetime.now()
            })

            if old_status != new_status:
                self.message_post(
                    body=_('Status updated from %s to %s') % (old_status.title(), new_status.title())
                )

            return True

        except requests.exceptions.RequestException as e:
            raise ValidationError(_('Failed to sync status: %s') % str(e))

    def track_online(self):
        """Open Pathao tracking page"""
        if not self.consignment_id:
            raise ValidationError(_('No consignment ID found for tracking.'))

        tracking_url = f"https://pathao.com/track/{self.consignment_id}"

        return {
            'type': 'ir.actions.act_url',
            'url': tracking_url,
            'target': 'new',
        }

    def _validate_consignment_data(self):
        """Validate required data before sending to Pathao"""
        if not self.store_id:
            raise ValidationError(_('Store is required.'))
        if not self.recipient_name:
            raise ValidationError(_('Recipient name is required.'))
        if not self.recipient_phone:
            raise ValidationError(_('Recipient phone is required.'))
        if not self.recipient_address:
            raise ValidationError(_('Recipient address is required.'))

        # Mandatory location fields based on Pathao API requirements
        if not self.delivery_city_id:
            raise ValidationError(_('🏙️ Delivery City is mandatory. Please select a city before sending to Pathao.'))
        if not self.delivery_zone_id:
            raise ValidationError(_('🗺️ Delivery Zone is mandatory. Please select a zone before sending to Pathao.'))
        # Note: delivery_area_id is optional as per API docs, but recommended for accuracy

        if self.item_weight < 0.5:
            raise ValidationError(_('Minimum weight is 0.5 KG.'))
        if self.item_weight > 10:
            raise ValidationError(_('Maximum weight is 10 KG.'))

    def action_bulk_send_to_pathao(self):
        """Send multiple consignments to Pathao in bulk"""
        selected_records = self.env.context.get('active_ids', [])
        consignments = self.browse(selected_records)

        draft_consignments = consignments.filtered(lambda c: c.state == 'draft')
        if not draft_consignments:
            raise ValidationError(_('No draft consignments selected.'))

        return draft_consignments[0].create_bulk_orders(draft_consignments)

    def action_sync_all_statuses(self):
        """Sync status for all sent consignments"""
        sent_consignments = self.search([
            ('state', 'in', ['sent', 'pending', 'in_transit', 'at_sorting_hub']),
            ('consignment_id', '!=', False)
        ])

        for consignment in sent_consignments:
            try:
                consignment.sync_order_status()
            except Exception as e:
                continue  # Continue with next consignment

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'message': _('Status sync completed for all consignments.'),
                'type': 'success',
                'sticky': False,
            }
        }

    # Smart Address Methods
    def _get_pathao_cities(self):
        """Get available Pathao cities"""
        try:
            return self.env['pathao.configuration'].get_cities_for_selection()
        except:
            return []

    def _get_pathao_zones(self):
        """Get zones for selected city"""
        if self.delivery_city_id:
            try:
                return self.env['pathao.configuration'].get_zones_for_city(int(self.delivery_city_id))
            except:
                return []
        return []

    def _get_pathao_areas(self):
        """Get areas for selected zone"""
        if self.delivery_zone_id:
            try:
                return self.env['pathao.configuration'].get_areas_for_zone(int(self.delivery_zone_id))
            except:
                return []
        return []

    @api.depends('delivery_city_id', 'delivery_zone_id', 'delivery_area_id')
    def _compute_smart_address(self):
        """Combine city, zone, area into smart address"""
        for consignment in self:
            address_parts = []

            if consignment.delivery_area_id:
                address_parts.append(consignment.delivery_area_id.area_name)

            if consignment.delivery_zone_id:
                address_parts.append(consignment.delivery_zone_id.zone_name)

            if consignment.delivery_city_id:
                address_parts.append(consignment.delivery_city_id.city_name)

            consignment.smart_address = ', '.join(address_parts) if address_parts else ''

    @api.onchange('delivery_city_id')
    def _onchange_delivery_city(self):
        """Reset zone and area when city changes and return domain for zones"""
        result = {'domain': {}}

        if self.delivery_city_id:
            self.delivery_zone_id = False
            self.delivery_area_id = False
            self.recipient_city = self.delivery_city_id.city_id

            # Return domain for zones filtered by city
            result['domain']['delivery_zone_id'] = [('city_id', '=', self.delivery_city_id.city_id)]
            result['domain']['delivery_area_id'] = [('id', '=', False)]  # Clear areas until zone is selected
        else:
            result['domain']['delivery_zone_id'] = [('id', '=', False)]
            result['domain']['delivery_area_id'] = [('id', '=', False)]

        return result

    @api.onchange('delivery_zone_id')
    def _onchange_delivery_zone(self):
        """Reset area when zone changes and return domain for areas"""
        result = {'domain': {}}

        if self.delivery_zone_id:
            self.delivery_area_id = False
            self.recipient_zone = self.delivery_zone_id.zone_id

            # Return domain for areas filtered by zone
            result['domain']['delivery_area_id'] = [('zone_id', '=', self.delivery_zone_id.zone_id)]
        else:
            result['domain']['delivery_area_id'] = [('id', '=', False)]

        return result

    @api.onchange('delivery_area_id')
    def _onchange_delivery_area(self):
        """Update recipient area when area changes"""
        if self.delivery_area_id:
            self.recipient_area = self.delivery_area_id.area_id