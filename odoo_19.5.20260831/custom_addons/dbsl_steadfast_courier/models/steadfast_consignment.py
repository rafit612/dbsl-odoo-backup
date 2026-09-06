from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from .steadfast_api import SteadfastAPI
from datetime import datetime
import logging

_logger = logging.getLogger(__name__)


class SteadfastConsignment(models.Model):
    _name = 'steadfast.consignment'
    _description = 'Steadfast Consignment/Parcel'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'
    _rec_name = 'display_name'

    # Basic Information
    name = fields.Char(string='Reference', readonly=True, copy=False, default='New')
    display_name = fields.Char(string='Display Name', compute='_compute_display_name', store=True)

    # Steadfast API Data
    consignment_id = fields.Char(string='Consignment ID', readonly=True, tracking=True,
                                help="Unique consignment ID from Steadfast")
    tracking_code = fields.Char(string='Tracking Code', readonly=True, tracking=True,
                               help="Tracking code from Steadfast")
    invoice_reference = fields.Char(string='Invoice Reference', required=True, tracking=True,
                                   help="Invoice reference sent to Steadfast")

    # Order Information
    sale_order_id = fields.Many2one('sale.order', string='Sale Order', tracking=True)
    partner_id = fields.Many2one('res.partner', string='Customer', required=True, tracking=True)

    # Store Information
    active_store_id = fields.Many2one('store.information', string='Active Store',
                                     compute='_compute_active_store', store=True,
                                     help="Active store when this consignment was created")
    store_name = fields.Char(string='Store Name', related='active_store_id.name', store=True)
    store_mobile = fields.Char(string='Store Mobile', related='active_store_id.mobile', store=True)

    # Recipient Information
    recipient_name = fields.Char(string='Recipient Name', required=True, tracking=True)
    recipient_phone = fields.Char(string='Recipient Phone', required=True, tracking=True)
    alternative_phone = fields.Char(string='Alternative Phone', tracking=True)
    recipient_email = fields.Char(string='Recipient Email', tracking=True)
    recipient_address = fields.Text(string='Recipient Address', required=True, tracking=True)

    # Smart Address Fields for UI
    delivery_city_id = fields.Selection(selection='_get_pathao_cities', string='Delivery City')
    delivery_zone_id = fields.Selection(selection='_get_pathao_zones', string='Delivery Zone')
    delivery_area_id = fields.Selection(selection='_get_pathao_areas', string='Delivery Area')
    smart_address = fields.Text(string='Smart Address', compute='_compute_smart_address', store=True)

    # Delivery Information
    delivery_type = fields.Selection([
        ('0', 'Home Delivery'),
        ('1', 'Point Delivery/Steadfast Hub Pick Up')
    ], string='Delivery Type', default='0', required=True, tracking=True)

    cod_amount = fields.Float(string='COD Amount', tracking=True,
                             help="Cash on Delivery amount in BDT")
    total_lot = fields.Integer(string='Total Lot', help="Total number of items")

    # Delivery Pricing Configuration
    delivery_charge = fields.Float(string='Delivery Charge (BDT)', compute='_compute_delivery_charge', store=True,
                                  help="Calculated delivery charge based on pricing rules")
    manual_delivery_charge = fields.Float(string='Manual Delivery Charge (BDT)',
                                         help="Override automatic delivery charge calculation")
    delivery_paid = fields.Boolean(string='Delivery Paid', default=False,
                                  help="Check if delivery charge is paid separately (not added to COD)")
    use_manual_charge = fields.Boolean(string='Use Manual Charge', default=False,
                                      help="Use manual delivery charge instead of calculated amount")

    # Pricing Configuration Fields
    item_category = fields.Selection([
        ('regular_document', 'Regular/Document'),
        ('book', 'Book'),
        ('fragile', 'Fragile'),
        ('liquid', 'Liquid'),
        ('other', 'Other'),
    ], string='Item Category', default='regular_document', help="Category of items being delivered")

    service_type_override = fields.Selection([
        ('regular', 'Regular'),
        ('same_day', 'Same Day'),
        ('express', 'Express'),
        ('pickup_drop', 'Pick & Drop'),
    ], string='Service Type', help="Override automatic service type detection")

    # Calculated fields for pricing
    calculated_delivery_charge = fields.Float(string='Calculated Charge', compute='_compute_delivery_charge', store=True)
    final_delivery_charge = fields.Float(string='Final Delivery Charge', compute='_compute_final_delivery_charge', store=True)
    total_cod_amount = fields.Float(string='Total COD Amount', compute='_compute_total_cod_amount', store=True,
                                   help="COD Amount + Delivery Charge (if not paid separately)")

    # Simplified delivery zone selection
    delivery_zone = fields.Selection([
        ('inside_city', 'Inside City'),
        ('sub_urban', 'Sub Urban'),
        ('outside_city', 'Outside City'),
    ], string='Delivery Zone', default='inside_city', required=True,
       help="Select delivery zone type for pricing calculation")
    weight = fields.Float(string='Weight (KG)', help="Total weight of the consignment")
    item_description = fields.Text(string='Item Description')
    note = fields.Text(string='Delivery Note')

    # Status Information
    delivery_status = fields.Selection([
        ('pending', 'Pending'),
        ('delivered_approval_pending', 'Delivered (Approval Pending)'),
        ('partial_delivered_approval_pending', 'Partially Delivered (Approval Pending)'),
        ('cancelled_approval_pending', 'Cancelled (Approval Pending)'),
        ('unknown_approval_pending', 'Unknown (Approval Pending)'),
        ('delivered', 'Delivered'),
        ('partial_delivered', 'Partially Delivered'),
        ('cancelled', 'Cancelled'),
        ('hold', 'On Hold'),
        ('in_review', 'In Review'),
        ('unknown', 'Unknown')
    ], string='Delivery Status', default='in_review', tracking=True)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('sent', 'Sent to Steadfast'),
        ('in_transit', 'In Transit'),
        ('delivered', 'Delivered'),
        ('cancelled', 'Cancelled'),
        ('error', 'Error')
    ], string='State', default='draft', tracking=True)

    # Timestamps
    created_at = fields.Datetime(string='Created At', readonly=True)
    updated_at = fields.Datetime(string='Updated At', readonly=True)
    last_status_sync = fields.Datetime(string='Last Status Sync')
    delivered_date = fields.Datetime(string='Delivered Date', readonly=True)

    # Configuration
    config_id = fields.Many2one('steadfast.configuration', string='Configuration',
                               default=lambda self: self.env['steadfast.configuration'].get_default_config())

    # Company
    company_id = fields.Many2one('res.company', string='Company', required=True,
                                default=lambda self: self.env.company)

    @api.depends('company_id')
    def _compute_active_store(self):
        """Get the currently active store for this consignment"""
        for record in self:
            active_store = self.env['store.information'].search([
                ('is_active', '=', True),
                ('company_id', '=', record.company_id.id)
            ], limit=1)
            record.active_store_id = active_store.id if active_store else False

    @api.depends('consignment_id', 'tracking_code', 'invoice_reference')
    def _compute_display_name(self):
        for record in self:
            if record.tracking_code:
                record.display_name = f"{record.tracking_code} - {record.recipient_name}"
            elif record.consignment_id:
                record.display_name = f"C{record.consignment_id} - {record.recipient_name}"
            else:
                record.display_name = f"{record.invoice_reference} - {record.recipient_name}"

    @api.depends('delivery_zone', 'weight', 'delivery_type', 'item_category', 'service_type_override')
    def _compute_delivery_charge(self):
        """Calculate delivery charge based on simple pricing rules"""
        for record in self:
            if not record.weight:
                record.calculated_delivery_charge = 0.0
                record.delivery_charge = 0.0
                continue

            # Simple base rates
            base_rates = {
                'inside_city': 50.0,    # Inside city minimum 50 taka
                'sub_urban': 100.0,     # Sub urban 100 taka
                'outside_city': 110.0,  # Outside city 110 taka
            }

            base_price = base_rates.get(record.delivery_zone, 50.0)

            # Weight-based calculation (additional charge per kg above 1kg)
            weight = record.weight or 1.0
            if weight > 1.0:
                extra_weight = weight - 1.0
                weight_charge = extra_weight * 10.0  # 10 taka per extra kg
                base_price += weight_charge

            # Service type multiplier
            service_multiplier = 1.0
            if record.service_type_override:
                service_type = record.service_type_override
            elif record.delivery_type == '1':  # Point Delivery/Hub Pickup
                service_type = 'pickup_drop'
            else:
                service_type = 'regular'

            # Apply service type multiplier
            if service_type == 'express':
                service_multiplier = 1.5  # 50% extra for express
            elif service_type == 'same_day':
                service_multiplier = 2.0  # 100% extra for same day

            # Category multiplier
            category_multiplier = 1.0
            category = record.item_category or 'regular_document'
            if category == 'fragile':
                category_multiplier = 1.2  # 20% extra for fragile
            elif category == 'liquid':
                category_multiplier = 1.3  # 30% extra for liquid

            # Final price calculation
            final_price = base_price * service_multiplier * category_multiplier

            # Set calculated charge
            record.calculated_delivery_charge = final_price
            record.delivery_charge = final_price

    @api.depends('use_manual_charge', 'manual_delivery_charge', 'calculated_delivery_charge')
    def _compute_final_delivery_charge(self):
        """Compute final delivery charge (manual override or calculated)"""
        for record in self:
            if record.use_manual_charge and record.manual_delivery_charge > 0:
                record.final_delivery_charge = record.manual_delivery_charge
            else:
                record.final_delivery_charge = record.calculated_delivery_charge

    @api.depends('cod_amount', 'final_delivery_charge', 'delivery_paid')
    def _compute_total_cod_amount(self):
        """Compute total COD amount including delivery charge if not paid separately"""
        for record in self:
            if record.delivery_paid:
                # Delivery paid separately, COD only includes item amount
                record.total_cod_amount = record.cod_amount
            else:
                # Delivery charge added to COD
                record.total_cod_amount = record.cod_amount + record.final_delivery_charge

    def action_recalculate_pricing(self):
        """Manually trigger pricing recalculation"""
        self.ensure_one()
        self._compute_delivery_charge()
        self._compute_final_delivery_charge()
        self._compute_total_cod_amount()

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Pricing Recalculated"),
                'message': _("Delivery pricing has been recalculated. Final charge: %.2f BDT") % self.final_delivery_charge,
                'type': 'success',
            }
        }

    @api.model
    def create(self, vals_list):
        # Handle both single dict and list of dicts
        if not isinstance(vals_list, list):
            vals_list = [vals_list]

        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('steadfast.consignment') or 'New'

        return super(SteadfastConsignment, self).create(vals_list)

    def _parse_iso_datetime(self, datetime_str):
        """Parse ISO datetime string to Odoo datetime format"""
        if not datetime_str:
            return False
        try:
            # Handle ISO format with 'Z' timezone (e.g., '2025-09-23T04:48:33.000000Z')
            if datetime_str.endswith('Z'):
                datetime_str = datetime_str.replace('Z', '+00:00')

            # Try different datetime formats
            formats = [
                '%Y-%m-%dT%H:%M:%S.%f%z',  # 2025-09-23T04:48:33.000000+00:00
                '%Y-%m-%dT%H:%M:%S%z',     # 2025-09-23T04:48:33+00:00
                '%Y-%m-%dT%H:%M:%S.%f',    # 2025-09-23T04:48:33.000000
                '%Y-%m-%dT%H:%M:%S',       # 2025-09-23T04:48:33
                '%Y-%m-%d %H:%M:%S',       # 2025-09-23 04:48:33
            ]

            for fmt in formats:
                try:
                    dt = datetime.strptime(datetime_str, fmt)
                    # Convert to naive datetime (Odoo handles timezone internally)
                    if dt.tzinfo:
                        dt = dt.replace(tzinfo=None)
                    return dt
                except ValueError:
                    continue

            _logger.warning(f"Could not parse datetime string: {datetime_str}")
            return False

        except Exception as e:
            _logger.error(f"Error parsing datetime string {datetime_str}: {e}")
            return False

    def send_to_steadfast(self):
        """Send consignment to Steadfast API"""
        self.ensure_one()

        if self.state != 'draft':
            raise UserError(_("Only draft consignments can be sent to Steadfast."))

        if not self.config_id:
            raise UserError(_("No Steadfast configuration found."))

        try:
            api = SteadfastAPI(self.config_id)

            # Prepare order data
            order_data = {
                'invoice': self.invoice_reference,
                'recipient_name': self.recipient_name,
                'recipient_phone': self.recipient_phone,
                'recipient_address': self.recipient_address,
                'cod_amount': self.total_cod_amount,  # Use total COD amount including delivery charge
                'delivery_type': self.delivery_type,
            }

            # Add optional fields
            if self.alternative_phone:
                order_data['alternative_phone'] = self.alternative_phone
            if self.recipient_email:
                order_data['recipient_email'] = self.recipient_email
            if self.note:
                order_data['note'] = self.note
            if self.item_description:
                order_data['item_description'] = self.item_description
            if self.total_lot:
                order_data['total_lot'] = self.total_lot

            # Send to API
            response = api.create_order(order_data)

            # Update consignment with response data
            update_vals = {
                'consignment_id': response.get('consignment_id'),
                'tracking_code': response.get('tracking_code'),
                'delivery_status': response.get('status', 'in_review'),
                'state': 'sent',
                'last_status_sync': fields.Datetime.now(),
            }

            # Parse datetime fields properly
            if response.get('created_at'):
                created_at = self._parse_iso_datetime(response.get('created_at'))
                if created_at:
                    update_vals['created_at'] = created_at

            if response.get('updated_at'):
                updated_at = self._parse_iso_datetime(response.get('updated_at'))
                if updated_at:
                    update_vals['updated_at'] = updated_at

            self.write(update_vals)

            # Update sale order if linked
            if self.sale_order_id:
                tracking_message = f"""📦 Steadfast Consignment Sent Successfully

Consignment ID: {self.consignment_id}
Tracking Code: {self.tracking_code}
Delivery Status: {self.delivery_status}

Track online: https://steadfast.com.bd/t/{self.tracking_code}

Consignment sent to Steadfast courier service and is now in their system for processing."""

                self.sale_order_id.message_post(
                    body=tracking_message,
                    subject="📦 Steadfast Tracking Update"
                )

            self.message_post(
                body=_("Consignment successfully sent to Steadfast. Tracking code: %s") % self.tracking_code,
                subject=_("Sent to Steadfast")
            )

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Success'),
                    'message': _('Consignment sent successfully. Tracking code: %s') % self.tracking_code,
                    'type': 'success'
                }
            }

        except Exception as e:
            self.write({'state': 'error'})
            error_msg = str(e)
            _logger.error(f"Failed to send consignment to Steadfast: {error_msg}")

            self.message_post(
                body=_("Failed to send consignment to Steadfast: %s") % error_msg,
                subject=_("Steadfast Error")
            )

            raise UserError(_("Failed to send consignment: %s") % error_msg)

    def sync_status(self):
        """Sync delivery status from Steadfast"""
        for record in self:
            if not record.consignment_id and not record.tracking_code:
                continue

            try:
                api = SteadfastAPI(record.config_id)

                # Try to get status by consignment ID first, then tracking code
                status = None
                if record.consignment_id:
                    status = api.get_delivery_status_by_consignment(record.consignment_id)
                elif record.tracking_code:
                    status = api.get_delivery_status_by_tracking(record.tracking_code)

                if status and status != record.delivery_status:
                    old_status = record.delivery_status
                    record.write({
                        'delivery_status': status,
                        'last_status_sync': fields.Datetime.now(),
                        'updated_at': fields.Datetime.now(),
                    })

                    # Update state based on delivery status
                    if status in ['delivered', 'partial_delivered']:
                        record.write({
                            'state': 'delivered',
                            'delivered_date': fields.Datetime.now()
                        })
                    elif status == 'cancelled':
                        record.write({'state': 'cancelled'})
                    elif status in ['pending', 'in_review', 'hold']:
                        record.write({'state': 'in_transit'})

                    # Notify customer if enabled
                    if record.config_id.notify_customers:
                        record._notify_customer_status_change(old_status, status)

                    # Log status change
                    record.message_post(
                        body=_("Delivery status updated from '%s' to '%s'") % (
                            dict(record._fields['delivery_status'].selection).get(old_status, old_status),
                            dict(record._fields['delivery_status'].selection).get(status, status)
                        ),
                        subject=_("Status Update")
                    )

            except Exception as e:
                _logger.error(f"Failed to sync status for consignment {record.id}: {str(e)}")
                continue

    def _notify_customer_status_change(self, old_status, new_status):
        """Send notification to customer about status change"""
        self.ensure_one()

        if not self.partner_id.email:
            return

        # Prepare email content
        status_mapping = SteadfastAPI.get_delivery_status_mapping()
        old_status_name = status_mapping.get(old_status, old_status)
        new_status_name = status_mapping.get(new_status, new_status)

        template = self.env.ref('dbsl_steadfast_courier.email_template_status_update', raise_if_not_found=False)
        if template:
            template.with_context(
                old_status=old_status_name,
                new_status=new_status_name
            ).send_mail(self.id, force_send=True)

    def create_return_request(self):
        """Create return request for this consignment"""
        self.ensure_one()

        if not self.consignment_id:
            raise UserError(_("Cannot create return request for consignment without Steadfast ID."))

        return {
            'type': 'ir.actions.act_window',
            'name': _('Create Return Request'),
            'res_model': 'steadfast.return.request',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_consignment_id': self.id,
                'default_steadfast_consignment_id': self.consignment_id,
                'default_tracking_code': self.tracking_code,
                'default_invoice_reference': self.invoice_reference,
            }
        }

    @api.model
    def auto_sync_all_statuses(self):
        """Cron method to sync all active consignment statuses"""
        consignments = self.search([
            ('state', 'in', ['sent', 'in_transit']),
            ('consignment_id', '!=', False)
        ])

        _logger.info(f"Starting auto sync for {len(consignments)} consignments")

        success_count = 0
        error_count = 0

        for consignment in consignments:
            try:
                consignment.sync_status()
                success_count += 1
            except Exception as e:
                error_count += 1
                _logger.error(f"Auto sync failed for consignment {consignment.id}: {str(e)}")

        _logger.info(f"Auto sync completed. Success: {success_count}, Errors: {error_count}")

    @api.constrains('invoice_reference')
    def _check_invoice_reference_unique(self):
        for record in self:
            if record.invoice_reference:
                existing = self.search([
                    ('invoice_reference', '=', record.invoice_reference),
                    ('id', '!=', record.id),
                    ('company_id', '=', record.company_id.id)
                ])
                if existing:
                    raise ValidationError(_("Invoice reference must be unique per company."))

    @api.constrains('recipient_phone')
    def _check_phone_format(self):
        for record in self:
            if record.recipient_phone and len(record.recipient_phone.replace('-', '').replace(' ', '')) != 11:
                raise ValidationError(_("Recipient phone must be 11 digits."))

    def check_delivery_status_by_consignment_id(self):
        """Check delivery status by Consignment ID"""
        self.ensure_one()
        if not self.consignment_id:
            raise UserError(_("No consignment ID available."))

        try:
            api = SteadfastAPI(self.config_id)
            result = api.get_delivery_status_by_consignment_id(self.consignment_id)

            if result.get('status') == 200:
                new_status = result.get('delivery_status', 'unknown')
                if new_status != self.delivery_status:
                    old_status = self.delivery_status
                    self.delivery_status = new_status
                    self._update_state_from_delivery_status()
                    self._log_status_change(old_status, new_status)

                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _("Status Updated"),
                        'message': _("Delivery status: %s") % new_status,
                        'type': 'success',
                    }
                }
            else:
                raise UserError(_("Failed to check status: %s") % result.get('message', 'Unknown error'))

        except Exception as e:
            _logger.error(f"Error checking delivery status: {e}")
            raise UserError(_("Error checking delivery status: %s") % str(e))

    def check_delivery_status_by_invoice(self):
        """Check delivery status by Invoice ID"""
        self.ensure_one()
        if not self.invoice_reference:
            raise UserError(_("No invoice reference available."))

        try:
            api = SteadfastAPI(self.config_id)
            result = api.get_delivery_status_by_invoice(self.invoice_reference)

            if result.get('status') == 200:
                new_status = result.get('delivery_status', 'unknown')
                if new_status != self.delivery_status:
                    old_status = self.delivery_status
                    self.delivery_status = new_status
                    self._update_state_from_delivery_status()
                    self._log_status_change(old_status, new_status)

                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _("Status Updated"),
                        'message': _("Delivery status: %s") % new_status,
                        'type': 'success',
                    }
                }
            else:
                raise UserError(_("Failed to check status: %s") % result.get('message', 'Unknown error'))

        except Exception as e:
            _logger.error(f"Error checking delivery status: {e}")
            raise UserError(_("Error checking delivery status: %s") % str(e))

    def check_delivery_status_by_consignment_id(self):
        """Check delivery status by Consignment ID"""
        self.ensure_one()
        if not self.consignment_id:
            raise UserError(_("No consignment ID available."))
        try:
            api = SteadfastAPI(self.config_id)
            result = api.get_delivery_status_by_consignment_id(self.consignment_id)

            if isinstance(result, dict) and result.get('status') == 200:
                new_status = result.get('delivery_status', 'unknown')
                if new_status != self.delivery_status:
                    old_status = self.delivery_status
                    self.delivery_status = new_status
                    self._update_state_from_delivery_status()
                    self._log_status_change(old_status, new_status)

                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _("Status Updated"),
                        'message': _("Delivery status: %s") % new_status,
                        'type': 'success',
                    }
                }
            else:
                raise UserError(_("Failed to check status: %s") % result.get('message', 'Unknown error'))

        except Exception as e:
            _logger.error(f"Error checking delivery status: {e}")
            raise UserError(_("Error checking delivery status: %s") % str(e))

    def check_delivery_status_by_invoice(self):
        """Check delivery status by Invoice ID"""
        self.ensure_one()
        if not self.invoice_reference:
            raise UserError(_("No invoice reference available."))

        try:
            api = SteadfastAPI(self.config_id)
            result = api.get_delivery_status_by_invoice(self.invoice_reference)

            if isinstance(result, dict) and result.get('status') == 200:
                new_status = result.get('delivery_status', 'unknown')
                if new_status != self.delivery_status:
                    old_status = self.delivery_status
                    self.delivery_status = new_status
                    self._update_state_from_delivery_status()
                    self._log_status_change(old_status, new_status)

                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _("Status Updated"),
                        'message': _("Delivery status: %s") % new_status,
                        'type': 'success',
                    }
                }
            else:
                raise UserError(_("Failed to check status: %s") % result.get('message', 'Unknown error'))

        except Exception as e:
            _logger.error(f"Error checking delivery status: {e}")
            raise UserError(_("Error checking delivery status: %s") % str(e))

    def check_delivery_status_by_tracking_code(self):
        """Check delivery status by Tracking Code"""
        self.ensure_one()
        if not self.tracking_code:
            raise UserError(_("No tracking code available."))

        try:
            api = SteadfastAPI(self.config_id)
            result = api.get_delivery_status_by_tracking_code(self.tracking_code)

            if isinstance(result, dict) and result.get('status') == 200:
                new_status = result.get('delivery_status', 'unknown')
                if new_status != self.delivery_status:
                    old_status = self.delivery_status
                    self.delivery_status = new_status
                    self._update_state_from_delivery_status()
                    self._log_status_change(old_status, new_status)

                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _("Status Updated"),
                        'message': _("Delivery status: %s") % new_status,
                        'type': 'success',
                    }
                }
            else:
                raise UserError(_("Failed to check status: %s") % result.get('message', 'Unknown error'))

        except Exception as e:
            _logger.error(f"Error checking delivery status: {e}")
            raise UserError(_("Error checking delivery status: %s") % str(e))

    def _update_state_from_delivery_status(self):
        """Update consignment state based on delivery status"""
        status_mapping = {
            'pending': 'draft',
            'in_review': 'draft',
            'cancelled': 'cancelled',
            'hold': 'draft',
            'partial_delivered': 'in_transit',
            'delivered': 'delivered',
            'unknown': 'draft'
        }

        new_state = status_mapping.get(self.delivery_status, 'draft')
        if new_state != self.state:
            self.state = new_state

    def action_track_online(self):
        """Open online tracking page"""
        self.ensure_one()
        if not self.tracking_code:
            raise UserError(_("No tracking code available for this consignment."))

        # This would open Steadfast's tracking page
        return {
            'type': 'ir.actions.act_url',
            'url': f'https://steadfast.com.bd/t/{self.tracking_code}',
            'target': 'new',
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
        """Combine city, zone, area into smart address for Steadfast"""
        for consignment in self:
            address_parts = []

            if consignment.delivery_area_id:
                area = self.env['pathao.area'].search([('area_id', '=', int(consignment.delivery_area_id))], limit=1)
                if area:
                    address_parts.append(area.area_name)

            if consignment.delivery_zone_id:
                zone = self.env['pathao.zone'].search([('zone_id', '=', int(consignment.delivery_zone_id))], limit=1)
                if zone:
                    address_parts.append(zone.zone_name)

            if consignment.delivery_city_id:
                city = self.env['pathao.city'].search([('city_id', '=', int(consignment.delivery_city_id))], limit=1)
                if city:
                    address_parts.append(city.city_name)

            # Combine smart address with existing recipient address
            smart_addr = ', '.join(address_parts) if address_parts else ''
            if smart_addr and consignment.recipient_address:
                # Append smart address to existing address
                consignment.smart_address = f"{consignment.recipient_address}, {smart_addr}"
            elif smart_addr:
                consignment.smart_address = smart_addr
            else:
                consignment.smart_address = consignment.recipient_address or ''

    @api.onchange('delivery_city_id')
    def _onchange_delivery_city(self):
        """Reset zone and area when city changes"""
        if self.delivery_city_id:
            self.delivery_zone_id = False
            self.delivery_area_id = False

    @api.onchange('delivery_zone_id')
    def _onchange_delivery_zone(self):
        """Reset area when zone changes"""
        if self.delivery_zone_id:
            self.delivery_area_id = False

    @api.onchange('smart_address')
    def _onchange_smart_address(self):
        """Update recipient address when smart address changes"""
        if self.smart_address:
            self.recipient_address = self.smart_address