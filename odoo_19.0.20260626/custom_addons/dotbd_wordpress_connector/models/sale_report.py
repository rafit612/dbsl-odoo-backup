# -*- coding: utf-8 -*-
"""Sales Analysis by shop: the shop an order came from, as a report dimension."""
from odoo import fields, models


class SaleReport(models.Model):
    _inherit = 'sale.report'

    ecommerce_backend_id = fields.Many2one('dotbd.ecommerce.backend', string='Shop', readonly=True)

    def _select_additional_fields(self):
        res = super()._select_additional_fields()
        res['ecommerce_backend_id'] = 's.ecommerce_backend_id'
        return res

    def _group_by_sale(self):
        return super()._group_by_sale() + ',\n            s.ecommerce_backend_id'
