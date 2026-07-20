# -*- coding: utf-8 -*-
################################################################################
#
#    Sys mates trading and solutions
#    Author: Rafiur Rahman Rafit
#
################################################################################
from odoo import api, fields, models


class PosOrderLine(models.Model):
    _inherit = "pos.order.line"

    pos_modifier_line_id = fields.Many2one(
        "pos.modifier.line", string="POS Modifier", ondelete="set null",
        help="Set on add-on lines created from a product's modifier.")

    @api.model
    def _load_pos_data_fields(self, config_id):
        fields_list = super()._load_pos_data_fields(config_id)
        if "pos_modifier_line_id" not in fields_list:
            fields_list.append("pos_modifier_line_id")
        return fields_list
