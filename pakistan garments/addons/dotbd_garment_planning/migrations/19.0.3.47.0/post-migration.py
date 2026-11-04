"""Move yarn allotments, returns, rolls, rejections and yarn moves of superseded plans to the revision.

Until 19.0.3.46.0 a revision carried the stage plans, transfers and purchases to the new plan but left
these records on the plan it replaced, so the revision's "Yarn Allotted to Knitter" tab missed the yarn
already sent. Each one now goes to the plan its sales order uses today.
"""
import logging

_logger = logging.getLogger(__name__)

TABLES = ('garment_yarn_allocation', 'garment_yarn_return', 'garment_fabric_roll', 'garment_rejection',
          'garment_yarn_reassignment')


def migrate(cr, version):
    if not version:
        return
    moved = {}
    for table in TABLES:
        # rolls registered after a revision restarted at 001, so an old roll can share its number with a
        # new one; such a roll stays where it is (and is reported) rather than be renumbered after its
        # label was printed
        extra = """AND NOT EXISTS (SELECT 1 FROM garment_fabric_roll twin
                                   WHERE twin.plan_id = so.garment_plan_id AND twin.stage = rec.stage
                                     AND twin.product_id = rec.product_id AND twin.roll_no = rec.roll_no)""" \
            if table == 'garment_fabric_roll' else ''
        cr.execute(f"""
            UPDATE {table} rec
               SET plan_id = so.garment_plan_id
              FROM garment_plan old
              JOIN sale_order so ON so.id = old.sale_order_id
             WHERE rec.plan_id = old.id
               AND old.state = 'superseded'
               AND so.garment_plan_id IS NOT NULL
               AND so.garment_plan_id != old.id
               {extra}
        """)
        moved[table] = cr.rowcount
    cr.execute("""
        UPDATE garment_yarn_reassignment rec
           SET target_plan_id = so.garment_plan_id
          FROM garment_plan old
          JOIN sale_order so ON so.id = old.sale_order_id
         WHERE rec.target_plan_id = old.id
           AND old.state = 'superseded'
           AND so.garment_plan_id IS NOT NULL
           AND so.garment_plan_id != old.id
    """)
    moved['garment_yarn_reassignment (target)'] = cr.rowcount
    cr.execute("""
        SELECT count(*) FROM garment_fabric_roll rec
          JOIN garment_plan old ON old.id = rec.plan_id AND old.state = 'superseded'
    """)
    left = cr.fetchone()[0]
    if left:
        _logger.warning("dotbd_garment_planning: %s roll(s) stay on a superseded plan because a roll "
                        "registered after the revision already uses the same number", left)
    _logger.info("dotbd_garment_planning: records moved from superseded plans to the current revision: %s", moved)
