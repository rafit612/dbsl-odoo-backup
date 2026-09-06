#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit

from odoo import models, fields, api


class CorsAllowedOrigin(models.Model):
    """Stores individual allowed origins for CORS."""
    _name = 'cors.allowed.origin'
    _description = 'CORS Allowed Origin'
    _order = 'name'

    name = fields.Char(
        string='Origin URL',
        required=True,
        help='Full origin including protocol, e.g. https://www.example.com (no trailing slash).',
    )
    active = fields.Boolean(default=True)
    note = fields.Text(string='Notes', help='Optional description for this origin.')


class CorsProxyServer(models.Model):
    """Each record is one upstream server the proxy can forward to."""
    _name = 'cors.proxy.server'
    _description = 'Proxy Upstream Server'
    _order = 'sequence, id'

    name = fields.Char(
        string='Label',
        required=True,
        help='Friendly name, e.g. "Destiny Products API"',
    )
    base_url = fields.Char(
        string='Base URL',
        required=True,
        help='Upstream server root, e.g. https://destiny2000ltd.com (no trailing slash)',
    )
    route_prefix = fields.Char(
        string='Route Prefix',
        required=True,
        help='Odoo URL prefix that maps to this server, e.g. /proxy/destiny\n'
             'Requests to /proxy/destiny/api/products → base_url/api/products',
    )
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    note = fields.Text(string='Notes')

    @api.model
    def get_all_active(self):
        """Return list of dicts for all active proxy servers."""
        return self.sudo().search([]).mapped(lambda r: {
            'name': r.name,
            'base_url': r.base_url.rstrip('/'),
            'route_prefix': '/' + r.route_prefix.strip('/'),
        })


class CorsConfig(models.Model):
    """Singleton configuration for the CORS middleware."""
    _name = 'cors.config'
    _description = 'CORS Configuration'

    name = fields.Char(default='CORS Settings', readonly=True)
    allow_all = fields.Boolean(
        string='Allow All Origins',
        default=True,
        help='If checked, every origin (*) is allowed. Uncheck to restrict to the list below.',
    )
    allowed_origin_ids = fields.Many2many(
        'cors.allowed.origin',
        string='Allowed Origins',
        help='Origins permitted when "Allow All Origins" is unchecked.',
    )

    @api.model
    def get_cors_config(self):
        config = self.sudo().search([], limit=1)
        if not config:
            return {'allow_all': True, 'origins': []}
        origins = config.allowed_origin_ids.filtered('active').mapped('name')
        return {
            'allow_all': config.allow_all,
            'origins': origins,
        }
