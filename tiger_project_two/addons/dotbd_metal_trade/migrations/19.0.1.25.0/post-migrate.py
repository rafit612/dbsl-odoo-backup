def migrate(cr, version):
    # every coil remembers its shipping list and purchase order, so the stock can be grouped by them
    cr.execute("""
        UPDATE stock_lot lot SET mt_packing_id = pl.packing_id
          FROM metal_packing_list_line pl
         WHERE pl.lot_id = lot.id AND lot.mt_packing_id IS NULL
    """)
    cr.execute("""
        UPDATE stock_lot lot SET mt_purchase_id = sub.order_id
          FROM (SELECT DISTINCT ON (ml.lot_id) ml.lot_id, pol.order_id
                  FROM stock_move_line ml
                  JOIN stock_move m ON m.id = ml.move_id
                  JOIN purchase_order_line pol ON pol.id = m.purchase_line_id
                 WHERE ml.lot_id IS NOT NULL AND ml.state = 'done'
              ORDER BY ml.lot_id, ml.id) sub
         WHERE sub.lot_id = lot.id AND lot.mt_purchase_id IS NULL
    """)
    cr.execute("""
        UPDATE stock_quant q
           SET mt_lc_id = lot.mt_lc_id, mt_shipment_id = lot.mt_shipment_id,
               mt_packing_id = lot.mt_packing_id, mt_purchase_id = lot.mt_purchase_id
          FROM stock_lot lot
         WHERE lot.id = q.lot_id
    """)

    # the Metal Dashboard: administrators and the people they choose, no longer every user
    from odoo import SUPERUSER_ID, Command, api
    env = api.Environment(cr, SUPERUSER_ID, {})
    dashboard = env.ref('dotbd_metal_trade.group_dashboard')
    others = dashboard.user_ids.filtered(lambda u: not u.has_group('base.group_system') and not u._is_superuser())
    if others:
        dashboard.write({'user_ids': [Command.unlink(u.id) for u in others]})
    default_group = env.ref('base.default_user_group', raise_if_not_found=False)
    if default_group and dashboard in default_group.implied_ids:
        default_group.write({'implied_ids': [Command.unlink(dashboard.id)]})
