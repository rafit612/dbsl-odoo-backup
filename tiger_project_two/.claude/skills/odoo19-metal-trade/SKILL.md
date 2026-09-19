---
name: odoo19-metal-trade
description: Playbook for dotbd_metal_trade on Odoo 19 — pieces/coils + kg (catch-weight style) quantities, coil cutting processing orders with valuation, Letter of Credit lots and LC profit, previous due on sales/invoices, sourcing deliveries from other warehouses, return adjustment and OWL kiosks, with greps to verify each against Odoo's source. Load when writing or reviewing code for this module.
---

# Odoo 19 Metal Trade — playbook

Source of truth: `/home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-19.0+e.20260626/odoo/addons` (`$A`).

## 1. Count next to kg
- Fields `mt_count_qty` on `sale.order.line`, `purchase.order.line`, `stock.move`, `stock.move.line`, `account.move.line`.
- SO → move: override `sale.order.line._prepare_procurement_values` to pass `mt_count_qty` share, and
  `stock.rule._get_stock_move_values` / `_get_custom_move_fields` to copy it (grep `_get_custom_move_fields` in `$A/stock/models/stock_rule.py`).
- PO → move: `purchase.order.line._prepare_stock_move_vals`.
- Invoice: `sale.order.line._prepare_invoice_line` gets count = delivered count − invoiced count (policy delivery) or ordered − invoiced.
- Spread at validation: in `stock.move._action_done` before super, fill empty move-line counts by kg share.
- Ledger SQL view: done move lines, `+count` where `location_dest_id` internal, `−count` where `location_id` internal.

## 2. Processing order valuation
```python
def _get_value_from_production(self, quantity, at_date=None):
    self.ensure_one()
    if not self.mt_process_id or not self.mt_process_unit_cost:
        return super()._get_value_from_production(quantity, at_date)
    value = quantity * self.mt_process_unit_cost
    return {'value': value, 'quantity': quantity, 'description': ...}
```
Verify: `grep -n "_get_value_from_production" -A12 $A/mrp_account/models/stock_move.py`.
Validate consume moves first (`_action_confirm`, `_action_assign`, set `quantity`/`picked`, `_action_done`), read their
`value`, then set the unit cost on output moves and validate them.
Production location: `product.with_company(company).property_stock_production`.

## 3. LC lot naming
`stock.move.line._prepare_new_lot_vals` (`$A/stock/models/stock_move_line.py:744`) → add `mt_lc_id`.
Fill `lot_name` before super `_action_done` for incoming move lines of LC purchases.

## 4. Due amounts
Receivable residual: `account.move.line` domain
`[('partner_id', 'child_of', commercial.id), ('account_id.account_type', '=', 'asset_receivable'), ('parent_state', '=', 'posted'), ('reconciled', '=', False)]`.
Exclude the document's own invoices.

## 5. Delivery sourcing
Transfer: internal move with `move_dest_ids=[Command.link(delivery_move.id)]`, then the delivery move `procure_method`
stays; after transfer done the delivery `action_assign()` picks it up. Direct: new picking with the other warehouse
`out_type_id`, moves with `sale_line_id`, `reference_ids`; reduce original move `product_uom_qty`.

## 6. Returns
Exchange: `order.order_line.filtered(...)._action_launch_stock_rule()`. Credit: reduce qty, `order._create_invoices(final=True)`.

## 7. Kiosk (OWL, Odoo 19)
```js
import { Component, onWillStart, onWillUnmount, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
class SalesKiosk extends Component {
    static template = "dotbd_metal_trade.SalesKiosk";
    static props = ["*"];
    setup() { this.orm = useService("orm"); this.action = useService("action"); ... }
}
registry.category("actions").add("metal_sales_kiosk", SalesKiosk);
```
No `String()/Math` in templates. Assets in `web.assets_backend`.

## 8. Traps
- `sale.order.invoice_ids` is not stored → searchable computes, not stored fields.
- Stock availability per warehouse: `product.with_context(warehouse_id=wh.id).free_qty`.
- `stock.quant` count column is non-stored; never make it searchable per row.
- `uom.compare()` / `float_is_zero` on quantities; never `==`.
- New stored field → bump version. Enterprise depends forbidden (AD-1).
