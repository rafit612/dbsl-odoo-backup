# -*- coding: utf-8 -*-
from odoo import api, fields, models


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    # HR Officers only: without `groups`, a stored field on hr.employee is
    # prefetched whenever a non-HR user touches an employee (e.g. Odoo's own
    # expense approval rights) and hr's public-profile check then refuses the
    # whole read. Our code reads them with sudo().
    kormi_checkin_blocked = fields.Boolean(
        'Block Kormi Mobile Check-in', groups='hr.group_hr_user',
        help='Stops this employee checking in from the app, whatever the '
             'global setting says.')
    kormi_grant_ids = fields.One2many(
        'kormi.access.grant', 'employee_id', string='Mobile Access Grants')
    kormi_grant_count = fields.Integer(compute='_compute_kormi_grant_count')

    # ── Geofence (one rule for portal AND internal check-in/out) ────────────
    kormi_allow_remote = fields.Boolean(
        'Remote Check-in / Check-out', groups='hr.group_hr_user',
        help='May check in or out from anywhere. Location and IP address are '
             'still recorded on the attendance.')
    kormi_use_global_fences = fields.Boolean(
        'Use Global Geofences', default=True, groups='hr.group_hr_user',
        help='Also accept check-ins inside the company-wide (global) '
             'geofences, not only this employee\'s own ones.')
    kormi_fence_ids = fields.Many2many(
        'kormi.site', 'kormi_employee_site_rel', 'employee_id', 'site_id',
        string='Own Geofences', groups='hr.group_hr_user',
        help='Areas where this employee may check in or out.')

    def _kormi_allowed_sites(self, extra_sites=None):
        """Fences that count for this employee: their own, plus the global
        ones when they use global fences, plus any the caller adds (a portal
        grant's own sites)."""
        self.ensure_one()
        employee = self.sudo()
        sites = employee.kormi_fence_ids.filtered('active')
        if employee.kormi_use_global_fences:
            sites |= self.env['kormi.site'].sudo().search([
                ('is_global', '=', True), ('active', '=', True),
                ('company_id', 'in', [employee.company_id.id, False]),
            ])
        if extra_sites:
            sites |= extra_sites
        return sites

    def _kormi_geofence_check(self, lat, lon, ip, extra_sites=None, force=False):
        """May this employee check in/out at (lat, lon)? Returns
        (allowed, payload); the payload names the nearest site and the
        distance so the refusal can say how far away the person is.

        Enforcement is the global `Enforce Geofence` switch (or `force`, a
        portal grant's Require Geofence). "Show sites on map" never refuses.
        """
        self.ensure_one()
        cfg = self.env['kormi.config'].get_singleton()
        enforcing = bool(cfg.geofence_enabled or force)
        if self.sudo().kormi_allow_remote:
            return True, {'enforced': False, 'site': None,
                          'reason': 'remote_allowed'}
        sites = self._kormi_allowed_sites(extra_sites).filtered('has_location')
        if not sites:
            # Enforcing with nothing to measure against must not lock
            # everyone out; say so instead of treating it as "outside".
            return True, {'enforced': enforcing, 'site': None,
                          'reason': 'no_sites_configured'}
        if lat is None or lon is None:
            if enforcing:
                return False, {'enforced': True, 'error': 'location_required'}
            return True, {'enforced': False, 'site': None,
                          'reason': 'no_location_supplied'}
        measured = sorted(
            ((cfg.haversine_distance(lat, lon, s.latitude, s.longitude), s)
             for s in sites), key=lambda pair: pair[0])
        distance, nearest = measured[0]
        inside = [(d, s) for d, s in measured if d <= s.radius]
        payload = {
            'enforced': enforcing,
            'site': {'id': nearest.id, 'name': nearest.name,
                     'radius': nearest.radius},
            'distance_m': round(distance, 1),
            'inside': bool(inside),
        }
        if not enforcing:
            return True, payload
        if not inside:
            payload['error'] = 'outside_geofence'
            return False, payload
        first = inside[0][1]
        payload['site'] = {'id': first.id, 'name': first.name,
                           'radius': first.radius}
        if not any(s._ip_allowed(ip) for _, s in inside):
            payload['error'] = 'ip_not_allowed'
            return False, payload
        return True, payload

    @api.model
    def _kormi_geofence_message(self, payload):
        """What to tell a person whose check-in was refused."""
        error = payload.get('error')
        site = payload.get('site') or {}
        if error == 'location_required':
            return 'Turn on location to check in or out here.'
        if error == 'ip_not_allowed':
            return ('Checking in from this network is not allowed at %s.'
                    % site.get('name', 'this site'))
        return ('You are %d m from %s (allowed %s m). Move inside the area or '
                'ask HR for remote check-in.' % (
                    int(payload.get('distance_m') or 0),
                    site.get('name', 'the nearest site'),
                    site.get('radius', '?')))

    def _compute_kormi_grant_count(self):
        if not self.ids:
            for rec in self:
                rec.kormi_grant_count = 0
            return
        groups = self.env['kormi.access.grant'].sudo()._read_group(
            [('employee_id', 'in', self.ids)],
            groupby=['employee_id'], aggregates=['__count'])
        counts = {e.id: c for e, c in groups}
        for rec in self:
            rec.kormi_grant_count = counts.get(rec.id, 0)

    def action_kormi_grants(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Mobile Access Grants',
            'res_model': 'kormi.access.grant',
            'view_mode': 'list,form',
            'domain': [('employee_id', '=', self.id)],
            'context': {'default_employee_id': self.id},
        }
