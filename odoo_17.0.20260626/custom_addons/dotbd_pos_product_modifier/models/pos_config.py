# -*- coding: utf-8 -*-
################################################################################
#
#    Sys mates trading and solutions
#    Author: Rafiur Rahman Rafit
#
################################################################################
from odoo import models


class PosConfig(models.Model):
    _inherit = "pos.config"

    def get_limited_products_loading(self, fields):
        """Also load the modifier add-on products (like combo does for its
        items) so their product_id relation resolves in the POS."""
        res = super().get_limited_products_loading(fields)
        loaded_ids = {p["id"] for p in res}
        loaded_tmpl_ids = {p.get("product_tmpl_id") for p in res if p.get("product_tmpl_id")}
        if loaded_tmpl_ids:
            lines = self.env["pos.modifier.line"].search(
                [("product_tmpl_id", "in", list(loaded_tmpl_ids))])
            addons = lines.product_id.filtered(
                lambda p: p.active and p.id not in loaded_ids)
            if addons:
                res += addons.read(fields, load=False)
        return res
