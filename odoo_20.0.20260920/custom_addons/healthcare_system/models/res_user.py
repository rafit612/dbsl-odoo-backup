# -*- coding: utf-8 -*-
# Exactly copied from auto_logout_idle_user_odoo/models/res_users.py
from odoo import fields, models, tools
from odoo.api import ormcache  # 20.1: moved off odoo.tools


class Users(models.Model):
    """ Inherit and adding some fields to the 'res.users'"""
    _inherit = "res.users"

    enable_idle = fields.Boolean(string="Enable Idle Time", default=True,
                                 help="Enable Idle Timer")
    idle_time = fields.Integer(string="Idle Time (Minutes)", default=180,
                               help="Set Idle Time in minutes (e.g., 10 = 10 minutes, 60 = 1 hour)")
    # SQL constraints
    _positive_idle_time = models.Constraint(
        'CHECK(idle_time >= 1)',
        "Idle Time should be a positive number.",
    )

    # IP Access Restriction (from access_restriction_by_ip module)
    allowed_ip_ids = fields.One2many('hospital.allowed.ips', 'user_ip_id',
                                     string='Allowed IP Addresses',
                                     help="Allowed IP addresses for the user.")

    @ormcache('self.id')
    def _get_group_ids(self):
        """Override to handle empty recordsets (Odoo 19 compatibility fix for public access)"""
        if not self:
            # For empty recordsets (public user/no session), return public user's groups
            # Get the public user and return its group IDs
            public_user = self.env.ref('base.public_user', raise_if_not_found=False)
            if public_user:
                # Odoo 19 uses group_ids (not groups_id)
                return tuple(public_user.sudo().group_ids.ids)
            return ()
        return super()._get_group_ids()