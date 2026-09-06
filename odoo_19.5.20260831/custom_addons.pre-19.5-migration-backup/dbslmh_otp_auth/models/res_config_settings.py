# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    auth_otp_enabled = fields.Boolean(
        string='Enable OTP Verification',
        help='Require OTP verification after password login for all users.',
        config_parameter='dbslmh_otp_auth.otp_enabled',
    )
    
    auth_otp_validity_minutes = fields.Integer(
        string='OTP Validity (Minutes)',
        help='How long the OTP code remains valid.',
        config_parameter='dbslmh_otp_auth.otp_validity_minutes',
        default=10,
    )
    
    auth_otp_portal_users = fields.Boolean(
        string='Enable OTP for All Portal Users',
        help='Automatically require OTP for all portal users. Portal users can toggle it on/off from their account.',
        config_parameter='dbslmh_otp_auth.otp_portal_users',
    )
