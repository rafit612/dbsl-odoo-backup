# -*- coding: utf-8 -*-
"""Sales Analysis by shop: the shop an order came from, and whether a line
was bought from an upsell / cross-sell offer, as report dimensions."""
from odoo import fields, models


class SaleReport(models.Model):
    _inherit = 'sale.report'

    ecommerce_backend_id = fields.Many2one('dotbd.ecommerce.backend', string='Shop', readonly=True)
    ecommerce_offer_type = fields.Selection(
        [('upsell', 'Upsell'), ('cross_sell', 'Cross-sell')], string='Shop Offer', readonly=True)

    def _select_additional_fields(self):
        res = super()._select_additional_fields()
        res['ecommerce_backend_id'] = 's.ecommerce_backend_id'
        res['ecommerce_offer_type'] = 'l.ecommerce_offer_type'
        return res

    def _group_by_sale(self):
        return super()._group_by_sale() + ',\n            s.ecommerce_backend_id,\n            l.ecommerce_offer_type'
