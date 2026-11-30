# -*- coding: utf-8 -*-
"""The nightly stock check is part of "automatic sync": switch it on wherever
the stock push already runs, so the shop does not show "Turn On Automatic
Sync" again after this update."""


def migrate(cr, version):
    cr.execute("""
        UPDATE ir_cron SET active = TRUE
         WHERE id = (SELECT res_id FROM ir_model_data
                      WHERE module = 'dotbd_wordpress_stock' AND name = 'ir_cron_ecommerce_reconcile_stock')
           AND EXISTS (SELECT 1 FROM ir_cron c JOIN ir_model_data d ON d.res_id = c.id AND d.model = 'ir.cron'
                        WHERE d.module = 'dotbd_wordpress_stock' AND d.name = 'ir_cron_ecommerce_push_stock'
                          AND c.active)
    """)
