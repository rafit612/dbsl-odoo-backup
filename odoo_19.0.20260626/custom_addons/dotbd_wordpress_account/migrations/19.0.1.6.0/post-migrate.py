# -*- coding: utf-8 -*-
"""Net Profit by Shop takes the cost of goods from each shop order line's
cost when the order came in. Orders imported before this version have none:
give them the product's current cost, the best figure there is, so the
report does not show their revenue without any cost."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    lines = env['sale.order.line'].search([
        ('order_id.ecommerce_backend_id', '!=', False), ('product_id', '!=', False),
        ('ecommerce_unit_cost', '=', 0)])
    for company in lines.company_id:
        for line in lines.filtered(lambda l: l.company_id == company):
            cost = line.product_id.with_company(company).standard_price
            if cost:
                line.ecommerce_unit_cost = cost
