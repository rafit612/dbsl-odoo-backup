# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError
import json
import logging

_logger = logging.getLogger(__name__)


class RedXTrackingLog(models.Model):
    _name = 'redx.tracking.log'
    _description = 'RedX Parcel Tracking Log'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'tracking_id'
    _order = 'create_date desc'

    # Basic Information
    tracking_id = fields.Char(string='Tracking ID', required=True, tracking=True)
    config_id = fields.Many2one('redx.configuration', string='RedX Configuration', required=True)

    # Customer Information
    customer_name = fields.Char(string='Customer Name', tracking=True)
    customer_phone = fields.Char(string='Customer Phone', tracking=True)
    customer_address = fields.Text(string='Customer Address', tracking=True)

    # Delivery Information
    delivery_area = fields.Char(string='Delivery Area')
    delivery_area_id = fields.Integer(string='Delivery Area ID')
    delivery_type = fields.Selection([
        ('regular', 'Regular'),
        ('express', 'Express'),
        ('same_day', 'Same Day')
    ], string='Delivery Type')

    # Parcel Information
    parcel_weight = fields.Float(string='Parcel Weight (grams)', help='Weight in grams')
    parcel_value = fields.Float(string='Parcel Value')
    instruction = fields.Text(string='Delivery Instructions')
    merchant_invoice_id = fields.Char(string='Merchant Invoice ID')

    # Pricing Information
    delivery_charge = fields.Float(string='Delivery Charge')
    cash_collection_amount = fields.Float(string='COD Amount')

    # Status Information
    status = fields.Selection([
        ('pickup-pending', 'Pickup Pending'),
        ('picked-up', 'Picked Up'),
        ('in-transit', 'In Transit'),
        ('out-for-delivery', 'Out for Delivery'),
        ('delivered', 'Delivered'),
        ('returned', 'Returned'),
        ('cancelled', 'Cancelled'),
        ('unknown', 'Unknown')
    ], string='Status', default='unknown', tracking=True)

    # Pickup Location Information
    pickup_location_id = fields.Integer(string='Pickup Location ID')
    pickup_location_name = fields.Char(string='Pickup Location Name')
    pickup_location_address = fields.Text(string='Pickup Location Address')
    pickup_area_name = fields.Char(string='Pickup Area Name')
    pickup_area_id = fields.Integer(string='Pickup Area ID')

    # Timestamps
    parcel_created_at = fields.Datetime(string='Parcel Created At')
    last_updated = fields.Datetime(string='Last Updated', default=fields.Datetime.now)

    # Raw API Response
    raw_response = fields.Text(string='Raw API Response', help='Raw response from RedX API for debugging')

    # Company
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    _unique_tracking_id = models.Constraint(
        'unique(tracking_id, config_id)',
        "Tracking ID must be unique per RedX configuration!",
    )

    @api.model
    def fetch_parcel_details(self, tracking_id, config_id=None):
        """Fetch parcel details from RedX API and store in log"""
        if not config_id:
            config = self.env['redx.configuration'].search([('active', '=', True)], limit=1)
            if not config:
                raise UserError(_("No active RedX configuration found"))
            config_id = config.id
        else:
            config = self.env['redx.configuration'].browse(config_id)

        try:
            # Import RedX API
            from .redx_api import RedXAPI
            api = RedXAPI(config)

            # Fetch parcel details
            parcel_data = api.get_parcel_details(tracking_id)

            if not parcel_data:
                raise UserError(_("No parcel details found for tracking ID: %s") % tracking_id)

            # Check if record already exists
            existing_log = self.search([
                ('tracking_id', '=', tracking_id),
                ('config_id', '=', config_id)
            ], limit=1)

            # Prepare values
            pickup_location = parcel_data.get('pickup_location', {})
            values = {
                'tracking_id': tracking_id,
                'config_id': config_id,
                'customer_name': parcel_data.get('customer_name', ''),
                'customer_phone': parcel_data.get('customer_phone', ''),
                'customer_address': parcel_data.get('customer_address', ''),
                'delivery_area': parcel_data.get('delivery_area', ''),
                'delivery_area_id': parcel_data.get('delivery_area_id', 0),
                'delivery_type': parcel_data.get('delivery_type', 'regular'),
                'parcel_weight': parcel_data.get('parcel_weight', 0),
                'parcel_value': float(parcel_data.get('value', 0)),
                'instruction': parcel_data.get('instruction', ''),
                'merchant_invoice_id': parcel_data.get('merchant_invoice_id', ''),
                'delivery_charge': parcel_data.get('charge', 0),
                'cash_collection_amount': parcel_data.get('cash_collection_amount', 0),
                'status': parcel_data.get('status', 'unknown'),
                'pickup_location_id': pickup_location.get('id', 0),
                'pickup_location_name': pickup_location.get('name', ''),
                'pickup_location_address': pickup_location.get('address', ''),
                'pickup_area_name': pickup_location.get('area_name', ''),
                'pickup_area_id': pickup_location.get('area_id', 0),
                'parcel_created_at': fields.Datetime.from_string(parcel_data.get('created_at')) if parcel_data.get('created_at') else False,
                'last_updated': fields.Datetime.now(),
                'raw_response': json.dumps(parcel_data, indent=2)
            }

            if existing_log:
                # Update existing record
                existing_log.write(values)
                log_record = existing_log
                _logger.info(f"Updated RedX tracking log for {tracking_id}")
            else:
                # Create new record
                log_record = self.create(values)
                _logger.info(f"Created RedX tracking log for {tracking_id}")

            return log_record

        except Exception as e:
            _logger.error(f"Failed to fetch RedX parcel details for {tracking_id}: {e}")
            raise UserError(_("Failed to fetch parcel details: %s") % str(e))

    def action_refresh_details(self):
        """Refresh parcel details from RedX API"""
        self.ensure_one()
        try:
            updated_log = self.fetch_parcel_details(self.tracking_id, self.config_id.id)
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("✅ Details Updated"),
                    'message': f"Parcel details refreshed for {self.tracking_id}",
                    'type': 'success',
                }
            }
        except Exception as e:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("❌ Update Failed"),
                    'message': f"Failed to refresh details: {str(e)}",
                    'type': 'danger',
                }
            }

    def action_view_raw_response(self):
        """Show raw API response in a dialog"""
        self.ensure_one()
        return {
            'name': f'Raw API Response - {self.tracking_id}',
            'type': 'ir.actions.act_window',
            'res_model': 'redx.tracking.log',
            'res_id': self.id,
            'view_mode': 'form',
            'view_id': self.env.ref('dbsl_steadfast_courier.view_redx_tracking_log_raw_response').id,
            'target': 'new',
        }

    @api.model
    def get_status_color(self, status):
        """Get status color for kanban view"""
        color_map = {
            'pickup-pending': 'yellow',
            'picked-up': 'blue',
            'in-transit': 'orange',
            'out-for-delivery': 'purple',
            'delivered': 'green',
            'returned': 'red',
            'cancelled': 'black',
            'unknown': 'grey'
        }
        return color_map.get(status, 'grey')