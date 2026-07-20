# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit
#
################################################################################
from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    pos_modifier_ok = fields.Boolean(
        string="Enable POS Modifiers",
        help="Ask for optional add-ons (extra sauce, cheese…) when this "
             "product is added in the Point of Sale.")
    pos_modifier_line_ids = fields.One2many(
        "pos.modifier.line", "product_tmpl_id", string="POS Modifiers")
