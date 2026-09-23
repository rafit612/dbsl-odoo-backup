# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError
import requests
import logging

_logger = logging.getLogger(__name__)


class RedXConfiguration(models.Model):
    _name = 'redx.configuration'
    _description = 'RedX Courier Configuration'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'name'

    name = fields.Char(string='Configuration Name', required=True, default='RedX Config')
    active = fields.Boolean(string='Active', default=True)

    # API Configuration
    api_key = fields.Char(string='API Access Token', required=True, help='Your RedX API Access Token')
    secret_key = fields.Char(string='Secret Key (Optional)', help='Secret key for webhook verification (not required for API calls)')
    base_url = fields.Char(string='Base URL', required=True,
                          default='https://openapi.redx.com.bd/v1.0.0-beta',
                          help='RedX API Base URL with version (Production: openapi.redx.com.bd/v1.0.0-beta, Sandbox: sandbox.redx.com.bd/v1.0.0-beta)')

    # Merchant Information
    merchant_id = fields.Char(string='Merchant ID', help='Your RedX Merchant ID')
    pickup_area_id = fields.Many2one('redx.area', string='Default Pickup Area',
                                    help='Default pickup area for parcels')

    # Webhook Configuration
    webhook_url = fields.Char(string='Webhook URL', compute='_compute_webhook_url',
                             help='Webhook URL for status updates')
    webhook_secret = fields.Char(string='Webhook Secret', help='Secret for webhook verification')

    # Company
    company_id = fields.Many2one('res.company', string='Company',
                                default=lambda self: self.env.company)

    @api.depends('active')
    def _compute_webhook_url(self):
        """Auto-generate webhook URL"""
        for record in self:
            if record.active:
                base_url = self.env['ir.config_parameter'].sudo().get_str('web.base.url', False)
                record.webhook_url = f"{base_url}/redx/webhook/status_update"
            else:
                record.webhook_url = False

    @api.constrains('active')
    def _check_single_active_config(self):
        """Ensure only one active configuration per company"""
        for record in self:
            if record.active:
                other_active = self.search([
                    ('active', '=', True),
                    ('company_id', '=', record.company_id.id),
                    ('id', '!=', record.id)
                ])
                if other_active:
                    raise ValidationError(_("Only one RedX configuration can be active per company."))

    def test_api_connection(self):
        """Test API connection"""
        self.ensure_one()
        try:
            from .redx_api import RedXAPI
            api = RedXAPI(self)

            # Test by getting areas
            areas = api.get_areas()

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("✅ Connection Successful"),
                    'message': f"Successfully connected to RedX API. Found {len(areas)} delivery areas.",
                    'type': 'success',
                    'sticky': True,
                }
            }

        except Exception as e:
            _logger.error(f"RedX API connection test failed: {e}")
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("❌ Connection Failed"),
                    'message': f"Failed to connect to RedX API: {str(e)}",
                    'type': 'danger',
                    'sticky': True,
                }
            }

    def action_sync_areas(self):
        """Sync areas from RedX API"""
        self.ensure_one()
        try:
            from .redx_api import RedXAPI
            api = RedXAPI(self)
            areas_data = api.get_areas()

            synced_count = 0
            for area_data in areas_data:
                area = self.env['redx.area'].search([
                    ('area_id', '=', area_data.get('id'))
                ], limit=1)

                # Map division name to area type
                division = area_data.get('division_name', 'Dhaka').lower()
                area_type = 'dhaka' if 'dhaka' in division else 'outside_dhaka'

                area_values = {
                    'area_id': area_data.get('id'),
                    'area_name': area_data.get('name'),
                    'area_type': area_type,
                    'post_code': area_data.get('post_code', 0),
                    'postcode': str(area_data.get('post_code', '')),  # Keep for compatibility
                    'division_name': area_data.get('division_name', ''),
                    'zone_id': area_data.get('zone_id', 0),
                    'home_delivery_charge': 0,  # RedX doesn't provide this in areas API
                    'office_delivery_charge': 0,  # RedX doesn't provide this in areas API
                    'config_id': self.id,
                }

                if area:
                    area.write(area_values)
                else:
                    self.env['redx.area'].create(area_values)
                    synced_count += 1

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("✅ Sync Complete"),
                    'message': f"Successfully synced {len(areas_data)} areas ({synced_count} new).",
                    'type': 'success',
                    'sticky': True,
                }
            }

        except Exception as e:
            _logger.error(f"Area sync failed: {e}")
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("❌ Sync Failed"),
                    'message': f"Failed to sync areas: {str(e)}",
                    'type': 'danger',
                    'sticky': True,
                }
            }

    @api.model
    def fix_existing_base_urls(self):
        """Fix existing RedX configurations with incorrect base URLs"""
        old_urls = [
            'https://sandbox.redx.com.bd/v1.0.0-beta',
            'https://sandbox.redx.com.bd',
            'https://openapi.redx.com.bd'
        ]
        new_url = 'https://openapi.redx.com.bd/v1.0.0-beta'

        total_fixed = 0
        for old_url in old_urls:
            configs_to_fix = self.search([('base_url', '=', old_url)])
            if configs_to_fix:
                configs_to_fix.write({'base_url': new_url})
                total_fixed += len(configs_to_fix)

        if total_fixed > 0:
            _logger.info(f"Fixed {total_fixed} RedX configurations with correct production base URL")

        return True

    def action_sync_areas_by_postal_code(self):
        """Sync areas from RedX API by postal code"""
        return {
            'name': 'Sync Areas by Postal Code',
            'type': 'ir.actions.act_window',
            'res_model': 'redx.area.sync.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_config_id': self.id,
                'default_sync_type': 'postal_code'
            }
        }

    def action_sync_areas_by_district(self):
        """Sync areas from RedX API by district"""
        return {
            'name': 'Sync Areas by District',
            'type': 'ir.actions.act_window',
            'res_model': 'redx.area.sync.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_config_id': self.id,
                'default_sync_type': 'district'
            }
        }

    def sync_areas_by_postal_code(self, post_code):
        """Sync areas by postal code"""
        self.ensure_one()
        try:
            from .redx_api import RedXAPI
            api = RedXAPI(self)
            areas_data = api.get_areas_by_postal_code(post_code)

            synced_count = 0
            for area_data in areas_data:
                area = self.env['redx.area'].search([
                    ('area_id', '=', area_data.get('id')),
                    ('config_id', '=', self.id)
                ], limit=1)

                # Map division name to area type
                division = area_data.get('division_name', 'Dhaka').lower()
                area_type = 'dhaka' if 'dhaka' in division else 'outside_dhaka'

                area_values = {
                    'area_id': area_data.get('id'),
                    'area_name': area_data.get('name'),
                    'area_type': area_type,
                    'post_code': area_data.get('post_code', 0),
                    'postcode': str(area_data.get('post_code', '')),
                    'division_name': area_data.get('division_name', ''),
                    'zone_id': area_data.get('zone_id', 0),
                    'home_delivery_charge': 0,
                    'office_delivery_charge': 0,
                    'config_id': self.id,
                }

                if area:
                    area.write(area_values)
                else:
                    self.env['redx.area'].create(area_values)
                    synced_count += 1

            return {
                'synced_count': synced_count,
                'total_areas': len(areas_data),
                'message': f"Successfully synced {len(areas_data)} areas for postal code {post_code} ({synced_count} new)."
            }

        except Exception as e:
            _logger.error(f"Area sync by postal code failed: {e}")
            raise UserError(_("Failed to sync areas by postal code: %s") % str(e))

    def sync_areas_by_district(self, district_name):
        """Sync areas by district name"""
        self.ensure_one()
        try:
            from .redx_api import RedXAPI
            api = RedXAPI(self)
            areas_data = api.get_areas_by_district(district_name)

            synced_count = 0
            for area_data in areas_data:
                area = self.env['redx.area'].search([
                    ('area_id', '=', area_data.get('id')),
                    ('config_id', '=', self.id)
                ], limit=1)

                # Map division name to area type
                division = area_data.get('division_name', 'Dhaka').lower()
                area_type = 'dhaka' if 'dhaka' in division else 'outside_dhaka'

                area_values = {
                    'area_id': area_data.get('id'),
                    'area_name': area_data.get('name'),
                    'area_type': area_type,
                    'post_code': area_data.get('post_code', 0),
                    'postcode': str(area_data.get('post_code', '')),
                    'division_name': area_data.get('division_name', ''),
                    'zone_id': area_data.get('zone_id', 0),
                    'home_delivery_charge': 0,
                    'office_delivery_charge': 0,
                    'config_id': self.id,
                }

                if area:
                    area.write(area_values)
                else:
                    self.env['redx.area'].create(area_values)
                    synced_count += 1

            return {
                'synced_count': synced_count,
                'total_areas': len(areas_data),
                'message': f"Successfully synced {len(areas_data)} areas for district {district_name} ({synced_count} new)."
            }

        except Exception as e:
            _logger.error(f"Area sync by district failed: {e}")
            raise UserError(_("Failed to sync areas by district: %s") % str(e))

    def action_sync_pickup_stores(self):
        """Sync pickup stores from RedX API"""
        self.ensure_one()
        try:
            result = self.env['redx.pickup.store'].sync_pickup_stores_from_api(self.id)

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("🏪 Pickup Stores Synced"),
                    'message': f"Created: {result['created']}, Updated: {result['updated']}, Total: {result['total']}",
                    'type': 'success',
                    'sticky': True,
                }
            }

        except Exception as e:
            _logger.error(f"Pickup store sync failed: {e}")
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("❌ Sync Failed"),
                    'message': f"Failed to sync pickup stores: {str(e)}",
                    'type': 'danger',
                    'sticky': True,
                }
            }

    def action_view_pickup_stores(self):
        """View pickup stores for this configuration"""
        self.ensure_one()
        return {
            'name': _('RedX Pickup Stores'),
            'type': 'ir.actions.act_window',
            'res_model': 'redx.pickup.store',
            'view_mode': 'list,form',
            'domain': [('config_id', '=', self.id)],
            'context': {
                'default_config_id': self.id,
                'search_default_active': 1,
            },
            'help': """
                <p class="o_view_nocontent_smiling_face">
                    No pickup stores found
                </p>
                <p>
                    Click "Get Pickup Stores" to fetch stores from RedX API,
                    or create a new store manually.
                </p>
            """
        }


class RedXArea(models.Model):
    _name = 'redx.area'
    _description = 'RedX Delivery Area'
    _rec_name = 'display_name'

    area_id = fields.Integer(string='Area ID', required=True)
    area_name = fields.Char(string='Area Name', required=True, index=True)
    area_type = fields.Selection([
        ('inside_dhaka', 'Inside Dhaka'),
        ('sub_area', 'Sub Area'),
        ('outside_dhaka', 'Outside Dhaka'),
        ('dhaka', 'Dhaka'),  # Added based on API response
    ], string='Area Type', required=True)
    post_code = fields.Integer(string='Post Code', index=True)
    postcode = fields.Char(string='Postcode (String)')  # Keep old field for compatibility
    division_name = fields.Char(string='Division Name', index=True)
    zone_id = fields.Integer(string='Zone ID')
    home_delivery_charge = fields.Float(string='Home Delivery Charge')
    office_delivery_charge = fields.Float(string='Office Delivery Charge')
    config_id = fields.Many2one('redx.configuration', string='Configuration', ondelete='cascade')

    # Display name with postal code
    display_name = fields.Char(string='Display Name', compute='_compute_display_name', store=True)

    _unique_area_id = models.Constraint(
        'unique(area_id, config_id)',
        "Area ID must be unique per configuration!",
    )

    @api.depends('area_name', 'post_code', 'division_name')
    def _compute_display_name(self):
        """Compute display name with postal code and division"""
        for area in self:
            parts = [area.area_name]
            if area.post_code:
                parts.append(f"({area.post_code})")
            if area.division_name and area.division_name != area.area_name:
                parts.append(f"- {area.division_name}")
            area.display_name = ' '.join(parts)

    @api.model
    def get_areas_for_selection(self):
        """Get areas formatted for selection field"""
        areas = self.search([])
        return [(area.area_id, area.display_name) for area in areas]

    @api.model
    def search_areas(self, name):
        """Search areas by name with auto-complete"""
        domain = [
            '|', '|', '|',
            ('area_name', 'ilike', name),
            ('display_name', 'ilike', name),
            ('postcode', 'ilike', name),
            ('division_name', 'ilike', name)
        ]
        areas = self.search(domain, limit=20)
        return [{'id': area.area_id, 'name': area.display_name} for area in areas]

    @api.model
    def search_areas_by_postal_code(self, post_code):
        """Search areas by postal code"""
        areas = self.search([('post_code', '=', post_code)], limit=20)
        return [{'id': area.area_id, 'name': area.display_name} for area in areas]

    @api.model
    def get_postal_codes(self):
        """Get all postal codes for suggestions"""
        postal_codes = self.search([]).mapped('post_code')
        return list(set([pc for pc in postal_codes if pc]))

    @api.model
    def get_divisions(self):
        """Get all divisions for suggestions"""
        divisions = self.search([]).mapped('division_name')
        return list(set([div for div in divisions if div]))

    @api.model
    def search_areas_by_name_or_postal(self, search_term):
        """Smart search areas by name or postal code for user-friendly selection"""
        if not search_term:
            return []

        domain = [
            '|', '|', '|',
            ('area_name', 'ilike', search_term),
            ('display_name', 'ilike', search_term),
            ('post_code', '=', int(search_term) if search_term.isdigit() else 0),
            ('division_name', 'ilike', search_term)
        ]

        areas = self.search(domain, limit=20, order='area_name')
        return [{'id': area.area_id, 'name': area.display_name, 'area_name': area.area_name, 'post_code': area.post_code} for area in areas]

    @api.model
    def get_area_by_name(self, area_name):
        """Get area ID by area name for form processing"""
        area = self.search([('area_name', '=', area_name)], limit=1)
        return area.area_id if area else False

    @api.model
    def get_area_by_postal_code(self, post_code):
        """Get area ID by postal code for form processing"""
        area = self.search([('post_code', '=', int(post_code) if str(post_code).isdigit() else 0)], limit=1)
        return area.area_id if area else False

    def name_get(self):
        """Override name_get to show user-friendly format"""
        result = []
        for area in self:
            name = area.area_name
            if area.post_code:
                name += f" ({area.post_code})"
            if area.division_name and area.division_name != area.area_name:
                name += f" - {area.division_name}"
            result.append((area.id, name))
        return result

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        """Override name_search for smart area searching"""
        if not name:
            return super().name_search(name, args, operator, limit)

        domain = args or []

        # Search by area name, postal code, or division
        search_domain = [
            '|', '|', '|',
            ('area_name', operator, name),
            ('display_name', operator, name),
            ('division_name', operator, name),
            ('post_code', '=', int(name) if name.isdigit() else 0)
        ]

        domain = domain + search_domain
        areas = self.search(domain, limit=limit, order='area_name')
        return areas.name_get()