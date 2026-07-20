# -*- coding: utf-8 -*-
################################################################################
#
#    Sys mates trading and solutions
#    Author: Rafiur Rahman Rafit
#
################################################################################
from odoo import api, fields, models


class PosModifierLine(models.Model):
    """One add-on a product can offer in the POS: an existing inventory
    product + the extra price it costs."""
    _name = "pos.modifier.line"
    _description = "POS Product Modifier (Add-on)"
    _inherit = ["pos.load.mixin"]
    _order = "sequence, id"

    product_tmpl_id = fields.Many2one(
        "product.template", string="Main Product", required=True,
        ondelete="cascade", index=True)
    product_id = fields.Many2one(
        "product.product", string="Add-on Product", required=True,
        ondelete="restrict",
        help="An existing inventory product used as the add-on (Extra Cheese…).")
    extra_price = fields.Float(string="Extra Price", digits="Product Price")
    sequence = fields.Integer(default=10)

    @api.onchange("product_id")
    def _onchange_product_id(self):
        """Auto-fill the extra price from the add-on product's sale price."""
        for line in self:
            if line.product_id:
                line.extra_price = line.product_id.lst_price

    # ── load into POS ────────────────────────────────────────────────────
    @api.model
    def _load_pos_data_domain(self, data, config):
        # Odoo 19: data[model] is a flat list of dicts (no nested "data" key)
        tmpl_ids = [
            p["product_tmpl_id"]
            for p in data.get("product.product", [])
            if p.get("product_tmpl_id")
        ]
        return [("product_tmpl_id", "in", tmpl_ids)]

    @api.model
    def _load_pos_data_fields(self, config):
        return ["id", "product_tmpl_id", "product_id", "extra_price", "sequence"]

    # ── make sure add-on products are available in the POS ────────────────
    def _ensure_pos_available(self):
        prods = self.product_id.filtered(lambda p: not p.available_in_pos)
        if prods:
            prods.write({"available_in_pos": True})

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._ensure_pos_available()
        return lines

    def write(self, vals):
        res = super().write(vals)
        if vals.get("product_id"):
            self._ensure_pos_available()
        return res
