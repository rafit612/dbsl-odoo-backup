# -*- coding: utf-8 -*-
"""Kit products on the shop. Odoo's mrp computes a kit's quantities from its
components (product._compute_quantities_dict), so the stock push already sends
"kits that can be made"; a kit is usually not storable itself, so it also has
to be marked stock-managed when it is created on the shop."""
from odoo import models


class EcommerceBackend(models.Model):
    _inherit = 'dotbd.ecommerce.backend'

    def _woo_export_payload(self, template, status=None, client=None):
        payload = super()._woo_export_payload(template, status=status, client=client)
        variant = template.product_variant_id
        if len(template.product_variant_ids) == 1 and variant.is_kits and 'stock_quantity' not in payload:
            payload.update(manage_stock=True, stock_quantity=self._woo_stock_quantity(variant))
        return payload

    def _woo_export_variation_values(self, variant):
        values = super()._woo_export_variation_values(variant)
        if variant.is_kits and 'stock_quantity' not in values:
            values.update(manage_stock=True, stock_quantity=self._woo_stock_quantity(variant))
        return values
