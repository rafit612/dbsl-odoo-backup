# -*- coding: utf-8 -*-
"""A physical place an employee may check in from.

Used when no biometric device is installed. When a suite *is* installed, the
devices' own geofences take priority — a device is a better ground truth for
"where the office is" than a hand-typed coordinate.
"""
import ipaddress
import logging

from odoo import api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class KormiSite(models.Model):
    _name = 'kormi.site'
    _description = 'kormiDotHRM Site'
    _order = 'name'

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company', default=lambda s: s.env.company, index=True)

    latitude = fields.Float('Latitude', digits=(10, 7))
    longitude = fields.Float('Longitude', digits=(10, 7))
    radius = fields.Integer(
        'Radius (metres)', default=200,
        help='How far from the centre point a check-in is still accepted.')
    has_location = fields.Boolean(compute='_compute_has_location', store=True)
    is_global = fields.Boolean(
        'Global Geofence', default=True,
        help='A global fence applies to every employee who uses global '
             'geofences. Untick it for a fence meant only for the employees '
             'it is assigned to (Employee > Mobile Attendance).')

    ip_cidrs = fields.Char(
        'Allowed IP Ranges',
        help='Optional comma-separated CIDRs, e.g. "203.0.113.0/24, 10.0.0.0/8". '
             'When set, a check-in from this site must also come from one of '
             'these addresses. Leave empty to skip the IP check.')

    maps_url = fields.Char(compute='_compute_maps_url')

    @api.depends('latitude', 'longitude')
    def _compute_has_location(self):
        for rec in self:
            rec.has_location = bool(rec.latitude and rec.longitude)

    @api.depends('latitude', 'longitude')
    def _compute_maps_url(self):
        for rec in self:
            rec.maps_url = (
                'https://www.google.com/maps?q=%s,%s' % (rec.latitude, rec.longitude)
                if rec.has_location else False)

    @api.constrains('radius')
    def _check_radius(self):
        for rec in self:
            if rec.radius <= 0:
                raise ValidationError('Radius must be greater than zero.')

    @api.constrains('ip_cidrs')
    def _check_ip_cidrs(self):
        for rec in self:
            for cidr in rec._parsed_cidrs(raise_on_error=True):
                pass

    def _parsed_cidrs(self, raise_on_error=False):
        self.ensure_one()
        nets = []
        for raw in (self.ip_cidrs or '').split(','):
            raw = raw.strip()
            if not raw:
                continue
            try:
                nets.append(ipaddress.ip_network(raw, strict=False))
            except ValueError:
                if raise_on_error:
                    raise ValidationError('%r is not a valid IP range.' % raw)
                _logger.warning('kormi: site %s has invalid CIDR %r', self.id, raw)
        return nets

    def _ip_allowed(self, remote_addr):
        """True when this site imposes no IP restriction, or `remote_addr` matches."""
        self.ensure_one()
        nets = self._parsed_cidrs()
        if not nets:
            return True
        try:
            addr = ipaddress.ip_address(remote_addr)
        except (ValueError, TypeError):
            return False
        return any(addr in net for net in nets)
