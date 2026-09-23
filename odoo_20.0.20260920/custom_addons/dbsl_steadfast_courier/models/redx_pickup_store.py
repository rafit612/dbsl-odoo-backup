# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from .redx_api import RedXAPI
import logging

_logger = logging.getLogger(__name__)


class RedXPickupStore(models.Model):
    _name = 'redx.pickup.store'
    _description = 'RedX Pickup Store'
    _rec_name = 'name'
    _order = 'name'
    # Basic Information
    name = fields.Char(string='Store Name', required=True)
    phone = fields.Char(string='Contact Phone', required=True)
    address = fields.Text(string='Store Address', required=True)

    # RedX API Data
    store_id = fields.Integer(string='RedX Store ID', readonly=True, copy=False)
    area_id = fields.Integer(string='Area ID', readonly=True)
    area_name = fields.Char(string='Area Name', readonly=True)

    # User-friendly area selection (this is now the required field)
    redx_area_id = fields.Many2one('redx.area', string='RedX Area', required=True,
                                  help="Select area by name or postal code")

    # Configuration
    config_id = fields.Many2one('redx.configuration', string='RedX Configuration', required=True,
                               default=lambda self: self.env['redx.configuration'].search([('active', '=', True)], limit=1))

    # Status and Tracking
    is_active = fields.Boolean(string='Active', default=True)
    created_at = fields.Datetime(string='Created At', readonly=True)
    last_sync = fields.Datetime(string='Last Sync', readonly=True)

    # Company
    company_id = fields.Many2one('res.company', string='Company',
                                default=lambda self: self.env.company)

    @api.constrains('phone')
    def _check_phone_format(self):
        """Validate phone number format"""
        for record in self:
            if record.phone and len(record.phone) < 10:
                raise ValidationError(_("Phone number must be at least 10 digits long."))

    @api.constrains('redx_area_id', 'area_id')
    def _check_area_id_set(self):
        """Ensure area_id is set when redx_area_id is selected"""
        for record in self:
            if record.redx_area_id and not record.area_id:
                raise ValidationError(_("Area ID must be set. Please select a valid RedX area."))

    @api.onchange('redx_area_id')
    def _onchange_redx_area_id(self):
        """Auto-fill area_id and area_name when RedX area is selected"""
        if self.redx_area_id:
            self.area_id = self.redx_area_id.area_id
            self.area_name = self.redx_area_id.area_name
        else:
            self.area_id = False
            self.area_name = False

    def action_create_store_step(self):
        """First step: Create store in Odoo"""
        # Validate required fields
        if not self.name:
            raise UserError(_("Store Name is required"))
        if not self.phone:
            raise UserError(_("Contact Phone is required"))
        if not self.address:
            raise UserError(_("Store Address is required"))
        if not self.redx_area_id:
            raise UserError(_("Please select a RedX Area"))

        # Create the record (this will trigger create method)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("✅ Store Created in Odoo"),
                'message': _("Store saved successfully! Now click 'Create in RedX' to register with RedX API."),
                'type': 'success',
            }
        }

    @api.model_create_multi
    def create(self, vals_list):
        """Override create to ensure area_id is set from redx_area_id"""
        for vals in vals_list:
            if vals.get('redx_area_id') and not vals.get('area_id'):
                redx_area = self.env['redx.area'].browse(vals['redx_area_id'])
                if redx_area:
                    vals['area_id'] = redx_area.area_id
                    vals['area_name'] = redx_area.area_name
        return super().create(vals_list)

    def action_get_store_details(self):
        """Fetch detailed store information from RedX API"""
        self.ensure_one()

        if not self.store_id:
            raise UserError(_("No RedX Store ID found. Please sync pickup stores first."))

        try:
            api = RedXAPI(self.config_id)
            store_data = api.get_pickup_store_details(self.store_id)

            # Update store information
            self.write({
                'name': store_data.get('name', self.name),
                'phone': store_data.get('phone', self.phone),
                'address': store_data.get('address', self.address),
                'area_name': store_data.get('area_name', self.area_name),
                'area_id': store_data.get('area_id', self.area_id),
                'created_at': store_data.get('created_at'),
                'last_sync': fields.Datetime.now(),
            })

            self.message_post(
                body=_("Store details updated from RedX API\nStore ID: %s\nLast Sync: %s") % (
                    self.store_id, fields.Datetime.now()),
                subject=_("Store Details Updated")
            )

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("✅ Store Details Updated"),
                    'message': f"Store information synced successfully",
                    'type': 'success',
                }
            }

        except Exception as e:
            _logger.error(f"Failed to get store details: {e}")
            raise UserError(_("Failed to get store details: %s") % str(e))

    def action_create_pickup_store(self):
        """Create new pickup store via RedX API"""
        self.ensure_one()

        # Enhanced debugging
        _logger.info(f"Creating pickup store: {self.name}, Phone: {self.phone}, Area ID: {self.area_id}")

        if self.store_id:
            raise UserError(_("Store already exists in RedX (Store ID: %s)") % self.store_id)

        if not self.area_id:
            _logger.error(f"Area ID missing for store: {self.name}")
            raise UserError(_("Please select an area before creating the pickup store. Current area_id: %s") % self.area_id)

        if not self.config_id:
            _logger.error(f"RedX configuration missing for store: {self.name}")
            raise UserError(_("RedX configuration is required. Please check your settings."))

        try:
            _logger.info(f"Initializing RedX API with config: {self.config_id.name}")
            api = RedXAPI(self.config_id)

            _logger.info(f"Sending API request - Name: {self.name}, Phone: {self.phone}, Address: {self.address}, Area ID: {self.area_id}")
            store_data = api.create_pickup_store(
                name=self.name,
                phone=self.phone,
                address=self.address,
                area_id=self.area_id
            )

            _logger.info(f"RedX API Response: {store_data}")

            # Update with RedX response data
            self.write({
                'store_id': store_data.get('id'),
                'area_name': store_data.get('area_name'),
                'created_at': fields.Datetime.now(),
                'last_sync': fields.Datetime.now(),
            })

            success_message = f"Pickup store created in RedX successfully\nStore ID: {store_data.get('id')}\nArea: {store_data.get('area_name')}\nAPI Response: {store_data}"

            self.message_post(
                body=_(success_message),
                subject=_("Pickup Store Created")
            )

            _logger.info(f"Store created successfully with ID: {store_data.get('id')}")

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("🏪 Store Created Successfully"),
                    'message': f"Store ID: {store_data.get('id')} | Area: {store_data.get('area_name')}",
                    'type': 'success',
                }
            }

        except Exception as e:
            error_msg = f"Failed to create pickup store '{self.name}': {str(e)}"
            _logger.error(error_msg)

            # Log detailed debug info
            _logger.error(f"Debug Info - Store: {self.name}, Phone: {self.phone}, Area ID: {self.area_id}, Config: {self.config_id.name if self.config_id else 'None'}")

            self.message_post(
                body=_(f"Failed to create pickup store in RedX\nError: {str(e)}\nStore Name: {self.name}\nArea ID: {self.area_id}"),
                subject=_("Pickup Store Creation Failed")
            )

            raise UserError(_("Failed to create pickup store: %s\n\nDebug Info:\nStore: %s\nPhone: %s\nArea ID: %s") % (str(e), self.name, self.phone, self.area_id))

    @api.model
    def sync_pickup_stores_from_api(self, config_id=None):
        """Sync all pickup stores from RedX API"""
        if not config_id:
            config = self.env['redx.configuration'].search([('active', '=', True)], limit=1)
        else:
            config = self.env['redx.configuration'].browse(config_id)

        if not config:
            raise UserError(_("No active RedX configuration found."))

        try:
            api = RedXAPI(config)
            stores_data = api.get_pickup_stores()

            created_count = 0
            updated_count = 0

            for store_data in stores_data.get('pickup_stores', []):
                store_id = store_data.get('id')

                # Debug: Log the actual API data to see what we're getting
                _logger.info(f"RedX Pickup Store API Data: {store_data}")
                _logger.info(f"Store Name from API: '{store_data.get('name')}'")
                _logger.info(f"Area Name from API: '{store_data.get('area_name')}'")

                existing_store = self.search([
                    ('store_id', '=', store_id),
                    ('config_id', '=', config.id)
                ], limit=1)

                # Find matching redx_area_id based on area_id from API
                redx_area = self.env['redx.area'].search([
                    ('area_id', '=', store_data.get('area_id'))
                ], limit=1)

                store_values = {
                    'name': store_data.get('name'),  # This should be shop name, not area name
                    'phone': store_data.get('phone'),
                    'address': store_data.get('address'),
                    'area_id': store_data.get('area_id'),
                    'area_name': store_data.get('area_name'),
                    'redx_area_id': redx_area.id if redx_area else False,
                    'store_id': store_id,
                    'config_id': config.id,
                    'created_at': store_data.get('created_at'),
                    'last_sync': fields.Datetime.now(),
                }

                if existing_store:
                    existing_store.write(store_values)
                    updated_count += 1
                else:
                    self.create(store_values)
                    created_count += 1

            _logger.info(f"Pickup stores sync completed. Created: {created_count}, Updated: {updated_count}")

            return {
                'created': created_count,
                'updated': updated_count,
                'total': len(stores_data.get('pickup_stores', []))
            }

        except Exception as e:
            _logger.error(f"Failed to sync pickup stores: {e}")
            raise UserError(_("Failed to sync pickup stores: %s") % str(e))

    def action_toggle_active(self):
        """Toggle store active status"""
        for record in self:
            record.is_active = not record.is_active
            record.message_post(
                body=_("Store status changed to: %s") % (_("Active") if record.is_active else _("Inactive")),
                subject=_("Status Changed")
            )

    def action_test_connection(self):
        """Test RedX API connection"""
        self.ensure_one()

        if not self.config_id:
            raise UserError(_("Please select a RedX configuration first."))

        try:
            api = RedXAPI(self.config_id)
            # Test by getting areas (simple API call)
            areas_data = api.get_areas()

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("🔗 Connection Successful"),
                    'message': f"RedX API connection working. Found {len(areas_data.get('areas', []))} areas.",
                    'type': 'success',
                }
            }

        except Exception as e:
            _logger.error(f"RedX API connection test failed: {e}")
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("❌ Connection Failed"),
                    'message': f"RedX API connection failed: {str(e)}",
                    'type': 'danger',
                }
            }