"""19.0.3.59.0: mark the yarn lines Recalculate made, so it never removes a yarn added by hand."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    lines = env['garment.fabric.plan.yarn'].search([])
    generated = lines.filtered(lambda l: l.product_id in
                               l.fabric_plan_id.grey_product_id.product_tmpl_id.garment_yarn_composition_ids.product_id)
    generated.write({'from_composition': True})
