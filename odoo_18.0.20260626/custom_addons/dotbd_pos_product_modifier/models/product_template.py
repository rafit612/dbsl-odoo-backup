# -*- coding: utf-8 -*-
################################################################################
#
#    Sys mates trading and solutions
#    Author: Rafiur Rahman Rafit
#
################################################################################
from odoo import api, fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    pos_modifier_ok = fields.Boolean(
        string="Enable POS Modifiers",
        help="Ask for optional add-ons (extra sauce, cheese…) when this "
             "product is added in the Point of Sale.")
    pos_modifier_line_ids = fields.One2many(
        "pos.modifier.line", "product_tmpl_id", string="POS Modifiers")

    @api.model
    def _load_pos_data_fields(self, config_id):
        fields_list = super()._load_pos_data_fields(config_id)
        if "pos_modifier_ok" not in fields_list:
            fields_list.append("pos_modifier_ok")
        return fields_list
