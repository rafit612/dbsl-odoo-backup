# -*- coding: utf-8 -*-
################################################################################
#
#    Sys mates trading and solutions
#    Author: Rafiur Rahman Rafit
#
################################################################################
from odoo import api, models


class ProductProduct(models.Model):
    _inherit = "product.product"

    @api.model
    def _load_pos_data_fields(self, config_id):
        # pos_modifier_ok is delegated from product.template (_inherits)
        fields_list = super()._load_pos_data_fields(config_id)
        if "pos_modifier_ok" not in fields_list:
            fields_list.append("pos_modifier_ok")
        return fields_list
