# -*- coding: utf-8 -*-
"""Keep the merchant's sync schedule across module updates.

The cron records used to be loaded without noupdate, so every module update
reset them to their defaults — inactive — silently stopping the shop sync.
Marked noupdate here, before this update loads data/ir_cron_data.xml.
"""


def migrate(cr, version):
    if not version:
        return
    cr.execute("""
        UPDATE ir_model_data SET noupdate = TRUE
         WHERE module = 'dotbd_wordpress_connector' AND model = 'ir.cron'
    """)
