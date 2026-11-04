"""Put part-deliveries back on their garment plan.

Until 19.0.3.38.0 a backorder lost its garment plan, because the field is copy=False and Odoo makes a
backorder by copying the transfer. Every delivery after the first was therefore missing from the plan's
Transfers. New backorders keep the link; this repairs the ones already made.

A backorder takes the plan its parent has *now*: when an order is re-planned its transfers move to the
new revision, and the orphaned backorders should follow them there, not point at a superseded plan.
"""
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    repaired = 0
    while True:      # a chain of backorders: each pass reaches one level further down
        cr.execute("""
            UPDATE stock_picking child
               SET garment_plan_id = parent.garment_plan_id
              FROM stock_picking parent
             WHERE child.backorder_id = parent.id
               AND child.garment_plan_id IS NULL
               AND parent.garment_plan_id IS NOT NULL
        """)
        if not cr.rowcount:
            break
        repaired += cr.rowcount
    if repaired:
        _logger.info("dotbd_garment_planning: %s part-deliveries put back on their garment plan.", repaired)
