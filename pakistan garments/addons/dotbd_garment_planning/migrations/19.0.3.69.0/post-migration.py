"""19.0.3.69.0: one piece per work-centre cycle, so an order is timed by its pieces. Ratio cartons hold one colour by default. Packing lists already numbered with every colour in
one carton keep that, so Apply Ratio to Cartons keeps filling their cartons the way they were made."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    plans = env['garment.packing.carton'].search([('from_ratio', '=', True)]).packing_plan_id
    plans.write({'ratio_mix': 'mixed'})
    # the garment work centres now make one piece per cycle: the operations get the minutes per piece again
    env['res.company']._garment_ensure_piece_capacity()
    final_boms = env['garment.final.bom'].search([('bom_id', '!=', False), ('state', '!=', 'cancel')])
    final_boms.filtered(lambda r: any(r[f] for _x, f in r._garment_minute_fields))._garment_sync_minutes()
