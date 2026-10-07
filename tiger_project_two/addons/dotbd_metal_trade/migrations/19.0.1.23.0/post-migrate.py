from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    # the shipment's invoice, B/L, containers and amount now follow its shipping lists, and its product lines carry
    # the kg of every coil of those lists: fill both once for shipments made before.
    env = api.Environment(cr, SUPERUSER_ID, {})
    shipments = env['metal.packing.list'].with_context(active_test=False).search(
        [('shipment_id', '!=', False)]).shipment_id
    if not shipments:
        return
    fnames = ['supplier_invoice_ref', 'bl_number', 'container_ref', 'amount']
    for fname in fnames:
        env.add_to_compute(shipments._fields[fname], shipments)
    shipments._recompute_recordset(fnames)
    shipments._mt_sync_lines_from_packing_lists()
