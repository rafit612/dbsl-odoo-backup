# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import models, fields

class ResCountryState(models.Model):
    _inherit = "res.country.state"

    so_prefix_code = fields.Char(
        string="Sale Order Prefix Code",
        help="Code used in Sale Order sequence (e.g. SST, BRA, KP, PRA)"
    )