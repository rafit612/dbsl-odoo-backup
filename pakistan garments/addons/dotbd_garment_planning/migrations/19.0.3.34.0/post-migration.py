"""Refresh Actual Fabric on existing allocations from the receipts they now follow.

Until 19.0.3.33.0 `garment.yarn.allocation.line.actual_output_kg` was a plain typed field. It is now
computed from the fabric the knitter actually sent back (client update requirement 2).

Odoo does not recompute a stored column just because a compute was added to it — existing rows keep
whatever was typed. Without this, a factory upgrading would open an allocation, see the figure it
typed months ago, and conclude the feature does not work.

The values being replaced were typed only because the feature did not exist, and the client's request
was precisely to stop maintaining them by hand. Anything corrected after this upgrade still sticks,
because the field stays editable.

The recompute goes through the ORM rather than SQL on purpose: the rule shares received fabric over
the yarns in proportion to the kilos issued, and writing that twice is how the two copies drift apart.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    lines = env['garment.yarn.allocation.line'].search([])
    if not lines:
        return
    before = sum(lines.mapped('actual_output_kg'))
    env.add_to_compute(lines._fields['actual_output_kg'], lines)
    env.flush_all()
    # add_to_compute fills the field but does not tell its dependents, so the allocation's own stored
    # total, the wastage and the variance would all keep the figures that were typed in. modified()
    # is what marks those for recomputation.
    lines.modified(['actual_output_kg'])
    env.flush_all()
    lines.invalidate_recordset()
    allocations = lines.allocation_id
    allocations.invalidate_recordset()
    after = sum(lines.mapped('actual_output_kg'))
    _logger.info(
        "dotbd_garment_planning: Actual Fabric recomputed from the knitters' receipts on %s "
        "allocation lines across %s allocations (%.2f kg typed in before, %.2f kg from receipts now).",
        len(lines), len(allocations), before, after)
