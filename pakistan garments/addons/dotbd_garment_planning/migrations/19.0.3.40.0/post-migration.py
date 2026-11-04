"""One challan per transfer: a transfer sent onward carries the challan of the receipt it came from.

19.0.3.30.0 to 19.0.3.39.0 gave an onward transfer its own challan number plus a list of source
receipts. The client's rule is simpler and is what their register shows: the same number follows the
goods. The list becomes a single receipt, and the transfer takes that receipt's number.

Only databases that were on one of those versions have the old list; anything else has nothing to do.
"""
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    cr.execute("SELECT to_regclass('garment_challan_source_rel')")
    if not cr.fetchone()[0]:
        return
    # the first receipt in the list becomes the one the transfer carries
    cr.execute("""
        UPDATE stock_picking p
           SET garment_source_picking_id = rel.source_picking_id
          FROM (SELECT picking_id, MIN(source_picking_id) AS source_picking_id
                  FROM garment_challan_source_rel GROUP BY picking_id) rel
         WHERE p.id = rel.picking_id AND p.garment_source_picking_id IS NULL
    """)
    moved = cr.rowcount
    # and the same number follows the goods
    cr.execute("""
        UPDATE stock_picking p
           SET garment_challan_no = src.garment_challan_no
          FROM stock_picking src
         WHERE p.garment_source_picking_id = src.id
           AND src.garment_challan_no IS NOT NULL
           AND p.garment_challan_no IS DISTINCT FROM src.garment_challan_no
    """)
    _logger.info("dotbd_garment_planning: %s onward transfers now carry one receipt; %s took its "
                 "challan number.", moved, cr.rowcount)
