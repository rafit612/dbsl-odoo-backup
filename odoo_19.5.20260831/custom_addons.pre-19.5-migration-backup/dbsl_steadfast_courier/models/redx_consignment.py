# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from .redx_api import RedXAPI
import logging
from datetime import datetime

_logger = logging.getLogger(__name__)


class RedXConsignment(models.Model):
    _name = 'redx.consignment'
    _description = 'RedX Consignment'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'fraud.check.mixin']
    _rec_name = 'display_name'

    # Basic Information
    display_name = fields.Char(string='Reference', compute='_compute_display_name', store=True)
    name = fields.Char(string='Internal Reference', default=lambda self: _('New'), copy=False, readonly=True)

    # RedX API Data
    tracking_id = fields.Char(string='Tracking ID', readonly=True, copy=False)
    merchant_invoice_id = fields.Char(string='Merchant Invoice ID', required=True)

    # Configuration
    config_id = fields.Many2one('redx.configuration', string='RedX Configuration', required=True,
                               default=lambda self: self.env['redx.configuration'].search([('active', '=', True)], limit=1))

    # Store Information
    active_store_id = fields.Many2one('store.information', string='Active Store',
                                     compute='_compute_active_store', store=True,
                                     help="Active store when this consignment was created")
    store_name = fields.Char(string='Store Name', related='active_store_id.name', store=True)
    store_mobile = fields.Char(string='Store Mobile', related='active_store_id.mobile', store=True)

    # Customer Information
    partner_id = fields.Many2one('res.partner', string='Customer', required=True)
    customer_name = fields.Char(string='Customer Name', required=True)
    customer_phone = fields.Char(string='Customer Phone', required=True)
    customer_email = fields.Char(string='Customer Email')
    customer_address = fields.Text(string='Customer Address', required=True)

    # Pickup Store and Delivery Areas
    pickup_store_id = fields.Many2one('redx.pickup.store', string='Pickup Store')
    delivery_area_id = fields.Many2one('redx.area', string='Delivery Area')

    # Area names for API (required by RedX API)
    delivery_area = fields.Char(string='Delivery Area Name', required=True, help="Area name for RedX API (required)")


    # Display fields for selected areas
    delivery_area_name = fields.Char(string='Delivery Area Name', compute='_compute_area_names', store=True,
                                    help="Human-readable delivery area name")

    # Parcel Details
    parcel_weight = fields.Float(string='Parcel Weight (KG)', default=1.0, required=True)
    collection_amount = fields.Float(string='Collection Amount (COD)')
    delivery_charge = fields.Float(string='Delivery Charge', readonly=True)
    total_charge = fields.Float(string='Total Charge', compute='_compute_total_charge', store=True)

    # Instructions
    instruction = fields.Text(string='Special Instructions')
    parcel_details = fields.Text(string='Parcel Details')

    # Status and Tracking
    state = fields.Selection([
        ('draft', 'Draft'),
        ('sent', 'Sent to RedX'),
        ('pickup_pending', 'Pickup Pending'),
        ('picked_up', 'Picked Up'),
        ('in_transit', 'In Transit'),
        ('delivered', 'Delivered'),
        ('partial_delivered', 'Partially Delivered'),
        ('returned', 'Returned'),
        ('cancelled', 'Cancelled'),
        ('hold', 'On Hold'),
        ('lost_damage', 'Lost/Damaged')
    ], string='Status', default='draft', tracking=True)

    # Timestamps
    created_at = fields.Datetime(string='Created At', default=fields.Datetime.now, readonly=True)
    sent_at = fields.Datetime(string='Sent At', readonly=True)
    delivered_at = fields.Datetime(string='Delivered At', readonly=True)
    last_status_sync = fields.Datetime(string='Last Status Sync', readonly=True)

    # Relations
    sale_order_id = fields.Many2one('sale.order', string='Sale Order', ondelete='cascade')
    company_id = fields.Many2one('res.company', string='Company',
                                default=lambda self: self.env.company)

    @api.constrains('state', 'pickup_store_id', 'delivery_area_id')
    def _check_areas_before_send(self):
        """Validate that pickup store and delivery area are set before sending to RedX"""
        for record in self:
            if record.state != 'draft':  # If not draft (i.e., being sent or already sent)
                if not record.pickup_store_id:
                    raise ValidationError(_("Pickup store must be set before sending to RedX. Please use 'Find Pickup Store' field to search and select a store."))
                if not record.delivery_area_id:
                    raise ValidationError(_("Delivery area must be set before sending to RedX. Please use 'Find Delivery Area' field to search and select an area."))

    @api.model
    def create(self, vals):
        """Override create - areas should be set manually via form input fields"""
        # No auto-detection - user should manually select areas via the smart input fields
        # This ensures user has control over area selection with auto-suggestion
        return super().create(vals)

    @api.depends('company_id')
    def _compute_active_store(self):
        """Get the currently active store for this consignment"""
        for record in self:
            active_store = self.env['store.information'].search([
                ('is_active', '=', True),
                ('company_id', '=', record.company_id.id)
            ], limit=1)
            record.active_store_id = active_store.id if active_store else False

    @api.depends('delivery_area_id')
    def _compute_area_names(self):
        """Compute human-readable delivery area name"""
        for record in self:
            record.delivery_area_name = record.delivery_area_id.area_name if record.delivery_area_id else ''

    @api.depends('name', 'tracking_id', 'customer_name')
    def _compute_display_name(self):
        for record in self:
            if record.tracking_id:
                record.display_name = f"RedX-{record.tracking_id}"
            elif record.name and record.name != _('New'):
                record.display_name = f"RedX-{record.name}"
            else:
                record.display_name = f"RedX-{record.customer_name or 'Draft'}"

    @api.depends('collection_amount', 'delivery_charge')
    def _compute_total_charge(self):
        for record in self:
            record.total_charge = record.collection_amount + record.delivery_charge

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('redx.consignment') or _('New')
        return super().create(vals_list)

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        if self.partner_id:
            self.customer_name = self.partner_id.name
            self.customer_phone = self.partner_id.phone or self.partner_id.mobile
            self.customer_email = self.partner_id.email

            # Build address
            address_parts = []
            if self.partner_id.street:
                address_parts.append(self.partner_id.street)
            if self.partner_id.street2:
                address_parts.append(self.partner_id.street2)
            if self.partner_id.city:
                address_parts.append(self.partner_id.city)
            if self.partner_id.state_id:
                address_parts.append(self.partner_id.state_id.name)
            if self.partner_id.zip:
                address_parts.append(self.partner_id.zip)

            self.customer_address = ', '.join(filter(None, address_parts))

    @api.onchange('sale_order_id')
    def _onchange_sale_order_id(self):
        if self.sale_order_id:
            self.partner_id = self.sale_order_id.partner_id
            self.merchant_invoice_id = self.sale_order_id.name

            # Calculate COD amount
            if self.sale_order_id.payment_term_id and 'cod' in self.sale_order_id.payment_term_id.name.lower():
                self.collection_amount = self.sale_order_id.amount_total

            # Calculate weight
            total_weight = sum(line.product_id.weight * line.product_uom_qty
                             for line in self.sale_order_id.order_line
                             if line.product_id.weight)
            self.parcel_weight = total_weight or 1.0

            # Set instruction
            if self.sale_order_id.note:
                self.instruction = self.sale_order_id.note


    @api.onchange('config_id')
    def _onchange_config_id(self):
        """Set default pickup store when config changes"""
        if self.config_id:
            # Find first available pickup store for this config
            default_store = self.env['redx.pickup.store'].search([
                ('config_id', '=', self.config_id.id)
            ], limit=1)
            if default_store:
                self.pickup_store_id = default_store


    @api.onchange('delivery_area_id')
    def _onchange_delivery_area_id(self):
        """Set delivery area name for API when area is selected directly"""
        if self.delivery_area_id:
            self.delivery_area = self.delivery_area_id.area_name
        else:
            self.delivery_area = False

    def action_calculate_charge(self):
        """Calculate delivery charge using RedX API"""
        self.ensure_one()
        if not self.pickup_store_id or not self.delivery_area_id:
            raise UserError(_("Please select pickup store and delivery area first."))

        try:
            api = RedXAPI(self.config_id)
            charge_data = api.calculate_charge(
                pickup_store_id=self.pickup_store_id.store_id,
                delivery_area=self.delivery_area_id.area_id,
                weight=self.parcel_weight,
                collection_amount=self.collection_amount
            )

            self.delivery_charge = charge_data.get('delivery_charge', 0)

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("💰 Charge Calculated"),
                    'message': f"Delivery charge: ৳{self.delivery_charge}",
                    'type': 'success',
                }
            }

        except Exception as e:
            _logger.error(f"Charge calculation failed: {e}")
            raise UserError(_("Failed to calculate charge: %s") % str(e))

    def send_to_redx(self):
        """Send consignment to RedX"""
        self.ensure_one()

        if self.state != 'draft':
            raise UserError(_("Only draft consignments can be sent to RedX."))

        if not self.config_id:
            raise UserError(_("Please configure RedX settings first."))

        # Validate pickup store and delivery area
        if not self.pickup_store_id:
            raise UserError(_("Pickup store is required. Please enter pickup store name in 'Find Pickup Store' field."))
        if not self.delivery_area_id:
            raise UserError(_("Delivery area is required. Please enter delivery area name in 'Find Delivery Area' field."))

        try:
            api = RedXAPI(self.config_id)

            # Prepare parcel data
            if self.sale_order_id:
                parcel_data = RedXAPI.prepare_parcel_data(
                    self.sale_order_id,
                    self.pickup_store_id.store_id,
                    self.delivery_area_id.area_id
                )
            else:
                parcel_data = {
                    'customer_name': self.customer_name,
                    'customer_phone': self.customer_phone,
                    'delivery_area': self.delivery_area,  # String - required
                    'delivery_area_id': self.delivery_area_id.area_id,  # Integer - required
                    'customer_address': self.customer_address,
                    'cash_collection_amount': str(self.collection_amount or 0),  # String - required
                    'parcel_weight': str(self.parcel_weight),  # String - required
                    'value': str(int(self.collection_amount or 100)),  # String - required (declared value)
                    'parcel_details_json': [
                        {
                            'name': self.parcel_details or 'General items',
                            'category': 'General',
                            'value': int(self.collection_amount or 100)
                        }
                    ]
                }

                # Add optional fields
                if self.pickup_store_id and self.pickup_store_id.store_id:
                    parcel_data['pickup_store_id'] = str(self.pickup_store_id.store_id)  # String - optional

                if self.merchant_invoice_id:
                    parcel_data['merchant_invoice_id'] = self.merchant_invoice_id  # Optional

                if self.customer_email:
                    parcel_data['customer_email'] = self.customer_email
                if self.instruction:
                    parcel_data['instruction'] = self.instruction

            # Send to RedX
            result = api.create_parcel(parcel_data)

            # Update consignment
            self.write({
                'tracking_id': result.get('tracking_id'),
                'state': 'sent',
                'sent_at': fields.Datetime.now(),
                'last_status_sync': fields.Datetime.now(),
            })

            # Post message to chatter
            self.message_post(
                body=_("Consignment sent to RedX successfully. Tracking ID: %s") % self.tracking_id,
                subject=_("Sent to RedX")
            )

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("✅ Sent to RedX"),
                    'message': f"Tracking ID: {self.tracking_id}",
                    'type': 'success',
                }
            }

        except Exception as e:
            _logger.error(f"Failed to send consignment to RedX: {e}")
            raise UserError(_("Failed to send to RedX: %s") % str(e))

    def sync_status(self):
        """Sync status from RedX"""
        self.ensure_one()

        if not self.tracking_id:
            raise UserError(_("No tracking ID found. Please send to RedX first."))

        try:
            api = RedXAPI(self.config_id)
            parcel_data = api.get_parcel_details(self.tracking_id)

            # Update status
            new_status = parcel_data.get('parcel_status', 'unknown')
            if new_status in dict(self._fields['state'].selection):
                self.state = new_status

            # Update timestamps
            if new_status == 'delivered' and not self.delivered_at:
                self.delivered_at = fields.Datetime.now()

            self.last_status_sync = fields.Datetime.now()

            # Post message
            self.message_post(
                body=_("Status synced from RedX: %s") % new_status,
                subject=_("Status Update")
            )

        except Exception as e:
            _logger.error(f"Status sync failed: {e}")
            raise UserError(_("Failed to sync status: %s") % str(e))

    def action_cancel(self):
        """Cancel consignment"""
        self.ensure_one()

        if self.state in ['delivered', 'cancelled']:
            raise UserError(_("Cannot cancel delivered or already cancelled consignment."))

        if self.tracking_id:
            try:
                api = RedXAPI(self.config_id)
                api.cancel_parcel(self.tracking_id)
            except Exception as e:
                _logger.warning(f"Failed to cancel in RedX API: {e}")

        self.state = 'cancelled'
        self.message_post(
            body=_("Consignment cancelled"),
            subject=_("Cancellation")
        )

    def action_track_online(self):
        """Open RedX tracking page"""
        self.ensure_one()
        if not self.tracking_id:
            raise UserError(_("No tracking ID available."))

        return {
            'type': 'ir.actions.act_url',
            'url': f'https://redx.com.bd/track-parcel/?trackingId={self.tracking_id}',
            'target': 'new',
        }

    @api.model
    def create_from_sale_order(self, sale_order, pickup_store_id=None, delivery_area_id=None):
        """Create consignment from sale order - pickup store and delivery area must be provided manually"""
        if not pickup_store_id or not delivery_area_id:
            raise UserError(_(
                "RedX consignments require both pickup store and delivery area to be specified manually.\n"
                "Please use the RedX Consignment form to create consignments with proper store and area selection."
            ))

        values = {
            'sale_order_id': sale_order.id,
            'partner_id': sale_order.partner_id.id,
            'pickup_store_id': pickup_store_id,
            'delivery_area_id': delivery_area_id,
        }

        consignment = self.create(values)
        consignment._onchange_sale_order_id()
        consignment._onchange_partner_id()

        return consignment

    def _find_delivery_area_from_address(self, partner):
        """Find delivery area based on partner's address"""
        if not partner:
            return None

        # List of address components to search for
        search_terms = []

        # Add city if available
        if partner.city:
            search_terms.append(partner.city.strip())

        # Add state if available
        if partner.state_id and partner.state_id.name:
            search_terms.append(partner.state_id.name.strip())

        # Add postal code if available
        if partner.zip:
            search_terms.append(partner.zip.strip())

        # Add street parts for area detection
        if partner.street:
            # Extract potential area names from street
            street_parts = partner.street.split(',')
            for part in street_parts:
                part = part.strip()
                if len(part) > 3:  # Avoid very short strings
                    search_terms.append(part)

        # Search for RedX areas using the address components
        for term in search_terms:
            # Try exact match first
            area = self.env['redx.area'].search([
                ('area_name', '=', term)
            ], limit=1)
            if area:
                return area

            # Try partial match
            area = self.env['redx.area'].search([
                ('area_name', 'ilike', term)
            ], limit=1)
            if area:
                return area

            # Try postal code match
            area = self.env['redx.area'].search([
                ('postal_code', '=', term)
            ], limit=1)
            if area:
                return area

        # If no match found, try common area names based on city
        if partner.city:
            city_name = partner.city.strip().lower()
            common_areas = []

            if 'dhaka' in city_name:
                common_areas = ['Dhanmondi', 'Gulshan', 'Mohammadpur', 'Mirpur', 'Uttara']
            elif 'chittagong' in city_name or 'chattogram' in city_name:
                common_areas = ['Agrabad', 'Nasirabad', 'Panchlaish']
            elif 'sylhet' in city_name:
                common_areas = ['Zindabazar', 'Subhanighat']

            for area_name in common_areas:
                area = self.env['redx.area'].search([
                    ('area_name', 'ilike', area_name)
                ], limit=1)
                if area:
                    return area

        return None

    def action_bulk_send_to_redx(self):
        """Bulk send consignments to RedX"""
        draft_consignments = self.filtered(lambda c: c.state == 'draft')

        if not draft_consignments:
            raise UserError(_("No draft consignments selected."))

        success_count = 0
        error_count = 0

        for consignment in draft_consignments:
            try:
                consignment.send_to_redx()
                success_count += 1
            except Exception as e:
                _logger.error(f"Bulk send failed for {consignment.display_name}: {e}")
                error_count += 1

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("📦 Bulk Send Complete"),
                'message': f"Success: {success_count}, Errors: {error_count}",
                'type': 'info',
            }
        }