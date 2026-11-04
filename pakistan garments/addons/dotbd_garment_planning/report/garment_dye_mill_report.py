from odoo import fields, models
from odoo.tools.sql import SQL


class GarmentDyeMillReport(models.Model):
    """DYE-08 dye-mill vendor analysis: one row per dye-mill purchase line of a garment plan."""
    _name = 'garment.dye.mill.report'
    _description = 'Dye-Mill Vendor Analysis'
    _auto = False
    _order = 'date_order desc'

    dye_mill_id = fields.Many2one('res.partner', 'Dye Mill', readonly=True)
    plan_id = fields.Many2one('garment.plan', 'Garment Plan', readonly=True)
    dyeing_plan_id = fields.Many2one('garment.dyeing.plan', 'Dyeing Plan', readonly=True)
    purchase_id = fields.Many2one('purchase.order', 'Purchase Order', readonly=True)
    company_id = fields.Many2one('res.company', readonly=True)
    product_id = fields.Many2one('product.product', 'Dyed Fabric', readonly=True)
    colour_value_id = fields.Many2one('product.attribute.value', 'Colour', readonly=True)
    date_order = fields.Datetime('Order Date', readonly=True)
    date_planned = fields.Datetime('Expected', readonly=True)
    date_received = fields.Datetime('Arrival', readonly=True)
    grey_required_kg = fields.Float('Grey Required', readonly=True)
    sent_kg = fields.Float('Grey Sent', readonly=True)
    ordered_kg = fields.Float('Ordered', readonly=True)
    received_kg = fields.Float('Received', readonly=True)
    rejected_kg = fields.Float('Rejected', readonly=True)
    wastage_kg = fields.Float('Wastage', readonly=True)
    pending_kg = fields.Float('Pending', readonly=True)
    completion_days = fields.Float('Completion Days', readonly=True, aggregator='avg')
    order_count = fields.Integer('Orders', readonly=True, aggregator='sum')

    @property
    def _table_query(self):
        return SQL("""
            SELECT
                pol.id AS id,
                po.partner_id AS dye_mill_id,
                dp.plan_id AS plan_id,
                dp.id AS dyeing_plan_id,
                po.id AS purchase_id,
                po.company_id AS company_id,
                pol.product_id AS product_id,
                dl.colour_value_id AS colour_value_id,
                po.date_order AS date_order,
                pol.date_planned AS date_planned,
                po.effective_date AS date_received,
                dl.grey_required_kg AS grey_required_kg,
                pol.product_qty AS ordered_kg,
                pol.qty_received AS received_kg,
                COALESCE(dl.qty_rejected, 0) AS rejected_kg,
                COALESCE(dl.qty_sent_recorded, 0) AS sent_kg,
                CASE WHEN COALESCE(dl.wastage_entered_kg, 0) > 0 THEN dl.wastage_entered_kg
                     WHEN COALESCE(dl.qty_sent_recorded, 0) > 0 AND pol.qty_received > 0
                     THEN GREATEST(dl.qty_sent_recorded - pol.qty_received - COALESCE(dl.qty_rejected, 0), 0)
                     ELSE 0 END AS wastage_kg,
                GREATEST(pol.product_qty - pol.qty_received - COALESCE(dl.qty_rejected, 0), 0) AS pending_kg,
                CASE WHEN po.effective_date IS NOT NULL
                     THEN EXTRACT(EPOCH FROM (po.effective_date - po.date_order)) / 86400.0
                END AS completion_days,
                CASE WHEN pol.id = (SELECT MIN(p2.id) FROM purchase_order_line p2 WHERE p2.order_id = po.id
                                    AND p2.garment_dyeing_line_id IS NOT NULL) THEN 1 ELSE 0 END AS order_count
            FROM purchase_order_line pol
            JOIN purchase_order po ON po.id = pol.order_id
            JOIN garment_dyeing_plan_line dl ON dl.id = pol.garment_dyeing_line_id
            JOIN garment_dyeing_plan dp ON dp.id = dl.dyeing_plan_id
            WHERE po.state != 'cancel'
        """)
