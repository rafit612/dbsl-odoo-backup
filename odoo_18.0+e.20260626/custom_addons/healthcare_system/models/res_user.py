# -*- coding: utf-8 -*-
# Exactly copied from auto_logout_idle_user_odoo/models/res_users.py
from odoo import fields, models


class Users(models.Model):
    """ Inherit and adding some fields to the 'res.users'"""
    _inherit = "res.users"

    enable_idle = fields.Boolean(string="Enable Idle Time", default=True,
                                 help="Enable Idle Timer")
    idle_time = fields.Integer(string="Idle Time (Minutes)", default=180,
                               help="Set Idle Time in minutes (e.g., 10 = 10 minutes, 60 = 1 hour)")
    # SQL constraints
    _sql_constraints = [
        ('positive_idle_time', 'CHECK(idle_time >= 1)',
         'Idle Time should be a positive number.'),
    ]

    # IP Access Restriction (from access_restriction_by_ip module)
    allowed_ip_ids = fields.One2many('hospital.allowed.ips', 'user_ip_id',
                                     string='Allowed IP Addresses',
                                     help="Allowed IP addresses for the user.")