# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit
#
################################################################################
from odoo import models


class PosSession(models.Model):
    """Odoo 15/16/17 POS data loading (loader-params architecture — the
    pos.load.mixin framework only exists in 18+)."""
    _inherit = "pos.session"

    def _pos_ui_models_to_load(self):
        res = super()._pos_ui_models_to_load()
        if "pos.modifier.line" not in res:
            res.append("pos.modifier.line")
        return res

    def _loader_params_pos_modifier_line(self):
        return {
            "search_params": {
                "domain": [],
                "fields": ["product_tmpl_id", "product_id",
                           "extra_price", "sequence"],
            },
        }

    def _get_pos_ui_pos_modifier_line(self, params):
        return self.env["pos.modifier.line"].search_read(
            **params["search_params"])

    def _loader_params_product_product(self):
        res = super()._loader_params_product_product()
        fields_list = res["search_params"]["fields"]
        for fname in ("pos_modifier_ok", "product_tmpl_id"):
            if fname not in fields_list:
                fields_list.append(fname)
        return res
