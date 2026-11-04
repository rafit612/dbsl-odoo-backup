"""Repair two faults reported on 13 October 2026.

1. A dyed fabric with no colour variants (one product for every colour) was planned for the last colour
   of the order only. Running plans whose dyeing lines are fewer than their fabric x colour combinations
   are re-sized, so their fabric and yarn requirement cover every colour.
2. A yarn allotment kept the whole yarn requirement although only some bags were ticked for it, and the
   next allotment then opened at zero. Open allotments that have bags take the weight of those bags.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    resized = env['garment.plan']
    for plan in env['garment.plan'].search([('state', '=', 'running')]):
        dyeing = plan.dyeing_plan_ids.filtered(lambda d: d.state != 'cancel')[:1]
        if not dyeing:
            continue
        try:
            requirements = plan._garment_fabric_requirements()
            wanted = plan._garment_dyeing_line_values(requirements)
        except Exception as error:                      # a plan whose products are incomplete: leave it
            _logger.warning("dotbd_garment_planning: %s not checked (%s)", plan.name, error)
            continue
        if len(wanted) <= len(dyeing.line_ids):
            continue
        before = sum(plan.fabric_plan_ids.filtered(lambda f: f.state != 'cancel').mapped('fabric_requirement_kg'))
        plan._garment_resync_stage_plans(requirements)
        after = sum(plan.fabric_plan_ids.filtered(lambda f: f.state != 'cancel').mapped('fabric_requirement_kg'))
        plan.message_post(body=(
            "Requirement corrected by the upgrade: this order's dyed fabric has no colour variants, and "
            "only its last colour had been planned. Grey fabric %.2f kg → %.2f kg; the yarn follows. "
            "Buy Extra Yarn shows what is still to buy." % (before, after)))
        resized |= plan
    allocations = env['garment.yarn.allocation'].search([('state', 'in', ('draft', 'issued')), ('bag_ids', '!=', False)])
    totals = {a.id: a.allocated_kg for a in allocations}
    allocations._garment_allocated_from_bags()
    changed = allocations.filtered(lambda a: abs(a.allocated_kg - totals[a.id]) > 0.005)
    _logger.info(
        "dotbd_garment_planning: %s plan(s) re-sized for fabrics without colour variants (%s); "
        "%s allotment(s) set to the weight of their bags (%s)",
        len(resized), ", ".join(resized.mapped('name')) or "-",
        len(changed), ", ".join(changed.mapped('name')) or "-")
