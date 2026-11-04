"""19.0.3.68.0: Odoo's own BOM and production order cost match the garment cost.

Minutes per piece become minutes per work-centre cycle on the generated BOMs, order-level components go
on the BOMs (skipped by production orders) and garment materials are valued at average cost."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['res.company'].search([])._garment_apply_average_cost()
    final_boms = env['garment.final.bom'].search([('bom_id', '!=', False), ('state', '!=', 'cancel')])
    # only where the minutes were typed on the final BOM: older operations timed by hand are left alone
    final_boms.filtered(lambda r: any(r[f] for _x, f in r._garment_minute_fields))._garment_sync_minutes()
    for record in final_boms.filtered('order_extra_ids'):
        record._garment_put_order_extras_on_bom()
