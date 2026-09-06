# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class SmartAddress(models.TransientModel):
    _name = 'smart.address'
    _description = 'Smart Address Helper'

    # Address Intelligence Fields
    pathao_city_id = fields.Many2one('pathao.city', string='City')
    pathao_zone_id = fields.Many2one('pathao.zone', string='Zone')
    pathao_area_id = fields.Many2one('pathao.area', string='Area')

    # Traditional Address Fields
    street = fields.Char(string='Street')
    street2 = fields.Char(string='Street 2')
    city = fields.Char(string='City')
    state_id = fields.Many2one('res.country.state', string='State')
    zip = fields.Char(string='ZIP')
    country_id = fields.Many2one('res.country', string='Country')

    # Computed Full Address
    full_address = fields.Text(string='Full Address', compute='_compute_full_address')

    # Status
    pathao_api_available = fields.Boolean(string='Pathao API Available', compute='_compute_api_status')


    @api.depends('pathao_city_id', 'pathao_zone_id', 'pathao_area_id', 'street', 'street2', 'city', 'state_id', 'zip', 'country_id')
    def _compute_full_address(self):
        """Compute full address from selected fields"""
        for record in self:
            address_parts = []

            # Add street addresses
            if record.street:
                address_parts.append(record.street)
            if record.street2:
                address_parts.append(record.street2)

            # Add Pathao location if selected
            if record.pathao_area_id:
                address_parts.append(record.pathao_area_id.area_name)

            if record.pathao_zone_id:
                address_parts.append(record.pathao_zone_id.zone_name)

            if record.pathao_city_id:
                address_parts.append(record.pathao_city_id.city_name)

            # Add traditional address parts
            if record.city and not record.pathao_city_id:
                address_parts.append(record.city)
            if record.state_id:
                address_parts.append(record.state_id.name)
            if record.zip:
                address_parts.append(record.zip)
            if record.country_id:
                address_parts.append(record.country_id.name)

            record.full_address = ', '.join(address_parts)

    @api.depends()
    def _compute_api_status(self):
        """Check if Pathao API is available"""
        for record in self:
            try:
                config = self.env['pathao.configuration'].search([('is_active', '=', True)], limit=1)
                record.pathao_api_available = bool(config and config.access_token)
            except:
                record.pathao_api_available = False

    @api.onchange('pathao_city_id')
    def _onchange_pathao_city(self):
        """Reset zone and area when city changes"""
        if self.pathao_city_id:
            # Clear dependent fields
            self.pathao_zone_id = False
            self.pathao_area_id = False

            # Auto-sync zones if needed
            try:
                config = self.env['pathao.configuration'].search([('is_active', '=', True)], limit=1)
                if config:
                    existing_zones = self.env['pathao.zone'].search([
                        ('config_id', '=', config.id),
                        ('city_id', '=', self.pathao_city_id.city_id)
                    ])
                    if not existing_zones:
                        config.sync_zones(self.pathao_city_id.city_id)
            except:
                pass

    @api.onchange('pathao_zone_id')
    def _onchange_pathao_zone(self):
        """Reset area when zone changes"""
        if self.pathao_zone_id:
            # Clear dependent fields
            self.pathao_area_id = False

            # Auto-sync areas if needed
            try:
                config = self.env['pathao.configuration'].search([('is_active', '=', True)], limit=1)
                if config:
                    existing_areas = self.env['pathao.area'].search([
                        ('config_id', '=', config.id),
                        ('zone_id', '=', self.pathao_zone_id.zone_id)
                    ])
                    if not existing_areas:
                        config.sync_areas(self.pathao_zone_id.zone_id)
            except:
                pass

    def get_delivery_price_estimate(self, weight=0.5, item_type=2, delivery_type=48):
        """Get delivery price estimate using Pathao API"""
        if not self.pathao_city_id or not self.pathao_zone_id:
            return {
                'error': 'City and Zone must be selected for price calculation',
                'final_price': 0
            }

        try:
            config = self.env['pathao.configuration'].search([('is_active', '=', True)], limit=1)
            if not config or not config.default_store_id:
                return {
                    'error': 'Pathao configuration or default store not found',
                    'final_price': 0
                }

            price_data = config.calculate_price(
                store_id=config.default_store_id.pathao_store_id,
                item_type=item_type,
                delivery_type=delivery_type,
                item_weight=weight,
                recipient_city=self.pathao_city_id.city_id,
                recipient_zone=self.pathao_zone_id.zone_id
            )

            return price_data

        except Exception as e:
            return {
                'error': str(e),
                'final_price': 0
            }