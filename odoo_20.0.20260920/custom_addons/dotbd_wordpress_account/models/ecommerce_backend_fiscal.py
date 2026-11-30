# -*- coding: utf-8 -*-
"""Fiscal positions and profit by shop.

* **Fiscal position** — optionally applied to the mapped shop taxes of an
  imported order: a fixed one per shop, or Odoo's automatic one (by the
  customer's country, VAT number, …). Off by default, because WooCommerce
  already computed the taxes for the customer's address.
* **Analytic account per shop** — every line of a shop order carries the
  shop's analytic account, and so do its invoice and cost-of-goods lines:
  revenue, costs and profit per shop in the analytic reports.
"""
from odoo import _, fields, models


class EcommerceBackend(models.Model):
    _inherit = 'dotbd.ecommerce.backend'

    fiscal_position_mode = fields.Selection([
        ('none', 'Keep the shop taxes as they are'),
        ('auto', "Odoo's automatic fiscal position"),
        ('fixed', 'This fiscal position'),
    ], string='Fiscal Position', default='none', required=True,
        help="Applied to the mapped taxes of an imported order.")
    fiscal_position_id = fields.Many2one('account.fiscal.position', string='Fixed Fiscal Position')
    analytic_account_id = fields.Many2one(
        'account.analytic.account', string='Analytic Account',
        help="Put on every line of this shop's orders and invoices — profit by shop "
             "in Accounting → Reporting → Analytic.")

    def _woo_order_values(self, remote):
        values = super()._woo_order_values(remote)
        if values and self.fiscal_position_mode == 'fixed' and self.fiscal_position_id:
            values['fiscal_position_id'] = self.fiscal_position_id.id
        return values

    def _woo_order_created(self, order, remote):
        super()._woo_order_created(order, remote)
        if self.fiscal_position_mode == 'none':
            return
        if self.fiscal_position_mode == 'auto':
            order._compute_fiscal_position_id()
        fpos = order.fiscal_position_id
        if not fpos:
            return
        for line in order.order_line.filtered('tax_ids'):
            mapped = fpos.map_tax(line.tax_ids)
            if mapped != line.tax_ids:
                line.tax_ids = mapped
        order.message_post(body=_('Fiscal position %s applied to the shop taxes.', fpos.display_name))

    def _woo_analytic(self, values):
        if self.analytic_account_id:
            values['analytic_distribution'] = {str(self.analytic_account_id.id): 100}
        return values

    def _woo_product_order_line_values(self, line, product):
        return self._woo_analytic(super()._woo_product_order_line_values(line, product))

    def _woo_shipping_order_line_values(self, shipping, amount):
        return self._woo_analytic(super()._woo_shipping_order_line_values(shipping, amount))

    def _woo_fee_order_line_values(self, fee, amount):
        return self._woo_analytic(super()._woo_fee_order_line_values(fee, amount))

    def action_view_shop_profit(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': _('Profit: %s', self.name),
            'res_model': 'account.analytic.line', 'view_mode': 'pivot,list,graph',
            'domain': [('auto_account_id', '=', self.analytic_account_id.id)],
            'context': {'pivot_row_groupby': ['general_account_id'], 'pivot_column_groupby': ['date:month']},
        }

    def _auto_setup_steps(self):
        steps = super()._auto_setup_steps()
        return [(_('Load shop taxes'), self.action_load_shop_taxes),
                (_('Load payment gateways'), self.action_load_payment_gateways)] + steps
