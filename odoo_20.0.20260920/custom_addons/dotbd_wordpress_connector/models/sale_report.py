# -*- coding: utf-8 -*-
"""Sales Analysis by shop: the shop an order came from, as a report dimension."""
from odoo import fields, models


class SaleReport(models.Model):
    _inherit = 'sale.report'

    ecommerce_backend_id = fields.Many2one('dotbd.ecommerce.backend', string='Shop', readonly=True)

    def _select_dict(self, table):
        res = super()._select_dict(table)
        res['ecommerce_backend_id'] = table.order_id.ecommerce_backend_id
        return res

    def _groupby_list(self, table):
        return super()._groupby_list(table) + [table.order_id.ecommerce_backend_id]
