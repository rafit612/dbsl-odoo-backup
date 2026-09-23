# -*- coding: utf-8 -*-
"""Odoo 20.0 removed the stock.scrap model.

A scrap is now an ordinary stock.move carrying is_scrap=True, created against
the company's scrap location and validated with _action_scrap(). Field names
change with it: scrap_qty -> quantity, product_uom_id -> uom_id, lot_id ->
lot_ids, and action_validate()/do_scrap() -> _action_scrap().
"""


def scrap_move_vals(record_env, product, qty, uom, company, origin,
                    location=None, lot=None, extra=None):
    """Values for a scrap stock.move on Odoo 20.0 (stock.scrap is gone)."""
    src = location or company.internal_transit_location_id
    if not src:
        src = record_env['stock.location'].search(
            [('usage', '=', 'internal'), ('company_id', 'in', (False, company.id))], limit=1)
    vals = {
        'product_id': product.id,
        'uom_id': (uom or product.uom_id).id,
        'product_uom_qty': qty,
        'quantity': qty,
        'location_id': src.id,
        'location_dest_id': company.scrap_location_id.id,
        'company_id': company.id,
        'origin': origin,
        'name': origin or product.display_name,
    }
    if lot:
        vals['lot_ids'] = [(6, 0, lot.ids)]
    if extra:
        vals.update(extra)
    return vals
