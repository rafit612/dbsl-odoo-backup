"""Analysis screens of the client blueprint: production tracking, wastage variance, vendor performance.

Points 61, 62 and 63. Each is a read-only SQL view over the documents that already hold the numbers,
so nothing is stored twice and the figures cannot drift from the documents they came from.
"""
from odoo import fields, models
from odoo.tools.sql import SQL

STAGE_ROWS = [
    ('yarn', 'Yarn', 'yarn_status', 10),
    ('fabric', 'Grey Fabric', 'fabric_status', 20),
    ('dyeing', 'Dyeing', 'dyeing_status', 30),
    ('bom', 'Final BOM', 'bom_status', 40),
    ('cutting', 'Cutting', 'cutting_status', 50),
    ('embroidery', 'Embroidery / Printing', 'embroidery_status', 60),
    ('production', 'Production', 'mo_status', 70),
    ('packing', 'Packing', 'packing_status', 80),
    ('delivery', 'Delivery', 'delivery_status', 90),
]


class GarmentTrackingReport(models.Model):
    """Point 61: one row per order and per stage — the complete production tracking sheet."""
    _name = 'garment.tracking.report'
    _description = 'Production Tracking'
    _auto = False
    _order = 'plan_id desc, sequence'

    plan_id = fields.Many2one('garment.plan', 'Garment Plan', readonly=True)
    company_id = fields.Many2one('res.company', readonly=True)
    sale_order_id = fields.Many2one('sale.order', 'Sales Order', readonly=True)
    partner_id = fields.Many2one('res.partner', 'Customer', readonly=True)
    style_id = fields.Many2one('garment.style', 'Style', readonly=True)
    season_id = fields.Many2one('garment.season', 'Season', readonly=True)
    stage = fields.Selection([(code, label) for code, label, _f, _s in STAGE_ROWS], readonly=True)
    sequence = fields.Integer(readonly=True)
    status = fields.Selection([
        ('none', 'Not Started'), ('progress', 'In Progress'), ('done', 'Completed'),
    ], readonly=True)
    current_stage = fields.Selection(
        selection=lambda self: self.env['garment.plan']._fields['current_stage'].selection, readonly=True)
    qty_pcs = fields.Float('Order Pieces', readonly=True)
    planned_completion_date = fields.Date('Planned', readonly=True)
    actual_completion_date = fields.Date('Actual', readonly=True)
    delay_days = fields.Integer('Delay (days)', readonly=True, aggregator='max')

    @property
    def _table_query(self):
        rows = ", ".join(
            f"('{code}', {sequence}, p.{field})" for code, _label, field, sequence in STAGE_ROWS)
        return SQL("""
            SELECT
                (p.id * 100 + s.sequence) AS id,
                p.id AS plan_id,
                p.company_id AS company_id,
                p.sale_order_id AS sale_order_id,
                p.partner_id AS partner_id,
                p.style_id AS style_id,
                p.season_id AS season_id,
                s.stage AS stage,
                s.sequence AS sequence,
                COALESCE(s.status, 'none') AS status,
                p.current_stage AS current_stage,
                p.qty_pcs AS qty_pcs,
                p.planned_completion_date AS planned_completion_date,
                p.actual_completion_date AS actual_completion_date,
                CASE WHEN p.planned_completion_date IS NOT NULL
                          AND COALESCE(p.actual_completion_date, CURRENT_DATE) > p.planned_completion_date
                     THEN COALESCE(p.actual_completion_date, CURRENT_DATE) - p.planned_completion_date
                     ELSE 0 END AS delay_days
            FROM garment_plan p
            CROSS JOIN LATERAL (VALUES %s) AS s(stage, sequence, status)
            WHERE p.state != 'cancelled'
        """, SQL(rows))


class GarmentWastageReport(models.Model):
    """Point 62: allowed wastage against the wastage that really happened, per process and vendor."""
    _name = 'garment.wastage.report'
    _description = 'Wastage Analysis'
    _auto = False
    _order = 'plan_id desc, process'

    plan_id = fields.Many2one('garment.plan', 'Garment Plan', readonly=True)
    company_id = fields.Many2one('res.company', readonly=True)
    partner_id = fields.Many2one('res.partner', 'Vendor', readonly=True)
    document = fields.Char('Document', readonly=True)
    process = fields.Selection([
        ('knitting', 'Knitting'), ('dyeing', 'Dyeing'), ('cutting', 'Cutting'),
    ], readonly=True)
    date = fields.Date(readonly=True)
    base_kg = fields.Float('Base Quantity', readonly=True)
    allowed_pct = fields.Float('Allowed (%)', readonly=True, aggregator='avg')
    expected_kg = fields.Float('Allowed Wastage', readonly=True)
    actual_kg = fields.Float('Actual Wastage', readonly=True)
    variance_kg = fields.Float('Variance', readonly=True)
    actual_pct = fields.Float('Actual (%)', readonly=True, aggregator='avg')

    @property
    def _table_query(self):
        return SQL("""
            SELECT
                (fp.id * 10 + 1) AS id, fp.plan_id, fp.company_id, fp.knitter_id AS partner_id,
                fp.name AS document, 'knitting' AS process, fp.planning_date AS date,
                fp.fabric_requirement_kg AS base_kg,
                COALESCE(fp.knitting_loss_pct, lf.knitting_loss_pct, 0) AS allowed_pct,
                fp.fabric_requirement_kg * COALESCE(fp.knitting_loss_pct, lf.knitting_loss_pct, 0) / 100.0 AS expected_kg,
                COALESCE(fp.wastage_qty, 0) AS actual_kg,
                COALESCE(fp.wastage_qty, 0) - fp.fabric_requirement_kg * COALESCE(fp.knitting_loss_pct, lf.knitting_loss_pct, 0) / 100.0
                    AS variance_kg,
                CASE WHEN fp.fabric_requirement_kg > 0
                     THEN COALESCE(fp.wastage_qty, 0) / fp.fabric_requirement_kg * 100.0 ELSE 0 END AS actual_pct
            FROM garment_fabric_plan fp
            LEFT JOIN garment_loss_formula lf ON lf.id = fp.loss_formula_id
            WHERE fp.state != 'cancel'

            UNION ALL

            SELECT
                (dp.id * 10 + 2) AS id, dp.plan_id, dp.company_id, dp.dye_mill_id AS partner_id,
                dp.name AS document, 'dyeing' AS process, dp.planning_date AS date,
                COALESCE(sent.qty, 0) AS base_kg,
                COALESCE(dp.dyeing_loss_pct, lf.dyeing_loss_pct, 0) AS allowed_pct,
                COALESCE(sent.qty, 0) * COALESCE(dp.dyeing_loss_pct, lf.dyeing_loss_pct, 0) / 100.0 AS expected_kg,
                (CASE WHEN COALESCE(sent.entered, 0) > 0 THEN sent.entered ELSE GREATEST(COALESCE(sent.qty, 0) - COALESCE(rec.qty, 0) - COALESCE(sent.rejected, 0), 0) END) AS actual_kg,
                (CASE WHEN COALESCE(sent.entered, 0) > 0 THEN sent.entered ELSE GREATEST(COALESCE(sent.qty, 0) - COALESCE(rec.qty, 0) - COALESCE(sent.rejected, 0), 0) END)
                    - COALESCE(sent.qty, 0) * COALESCE(dp.dyeing_loss_pct, lf.dyeing_loss_pct, 0) / 100.0 AS variance_kg,
                CASE WHEN COALESCE(sent.qty, 0) > 0
                     THEN (CASE WHEN COALESCE(sent.entered, 0) > 0 THEN sent.entered ELSE GREATEST(COALESCE(sent.qty, 0) - COALESCE(rec.qty, 0) - COALESCE(sent.rejected, 0), 0) END)
                          / sent.qty * 100.0 ELSE 0 END AS actual_pct
            FROM garment_dyeing_plan dp
            LEFT JOIN garment_loss_formula lf ON lf.id = dp.loss_formula_id
            LEFT JOIN (
                SELECT dyeing_plan_id, SUM(COALESCE(qty_sent_recorded, 0)) AS qty,
                       SUM(COALESCE(qty_rejected, 0)) AS rejected,
                       SUM(COALESCE(wastage_entered_kg, 0)) AS entered
                FROM garment_dyeing_plan_line GROUP BY dyeing_plan_id
            ) sent ON sent.dyeing_plan_id = dp.id
            LEFT JOIN (
                SELECT dl.dyeing_plan_id, SUM(COALESCE(pol.qty_received, 0)) AS qty
                FROM purchase_order_line pol
                JOIN garment_dyeing_plan_line dl ON dl.id = pol.garment_dyeing_line_id
                JOIN purchase_order po ON po.id = pol.order_id AND po.state != 'cancel'
                GROUP BY dl.dyeing_plan_id
            ) rec ON rec.dyeing_plan_id = dp.id
            WHERE dp.state != 'cancel'

            UNION ALL

            SELECT
                (cp.id * 10 + 3) AS id, cp.plan_id, cp.company_id, NULL AS partner_id,
                cp.name AS document, 'cutting' AS process, cp.cutting_date AS date,
                COALESCE(cp.issued_kg, 0) AS base_kg,
                COALESCE(cp.allowed_wastage_pct, lf.cutting_allowance_pct, 0) AS allowed_pct,
                COALESCE(cp.issued_kg, 0) * COALESCE(cp.allowed_wastage_pct, lf.cutting_allowance_pct, 0) / 100.0 AS expected_kg,
                COALESCE(cp.wastage_kg, 0) AS actual_kg,
                COALESCE(cp.wastage_kg, 0) - COALESCE(cp.issued_kg, 0) * COALESCE(cp.allowed_wastage_pct, lf.cutting_allowance_pct, 0) / 100.0
                    AS variance_kg,
                CASE WHEN COALESCE(cp.issued_kg, 0) > 0
                     THEN COALESCE(cp.wastage_kg, 0) / cp.issued_kg * 100.0 ELSE 0 END AS actual_pct
            FROM garment_cutting_plan cp
            LEFT JOIN res_company c ON c.id = cp.company_id
            LEFT JOIN garment_loss_formula lf ON lf.id = c.garment_loss_formula_id
            WHERE cp.state != 'cancel'
        """)


class GarmentVendorPerformanceReport(models.Model):
    """Point 63: on-time delivery, lead time and rejection per vendor, over every garment purchase."""
    _name = 'garment.vendor.performance'
    _description = 'Vendor Performance'
    _auto = False
    _order = 'date_order desc'

    partner_id = fields.Many2one('res.partner', 'Vendor', readonly=True)
    company_id = fields.Many2one('res.company', readonly=True)
    plan_id = fields.Many2one('garment.plan', 'Garment Plan', readonly=True)
    purchase_id = fields.Many2one('purchase.order', 'Purchase Order', readonly=True)
    product_id = fields.Many2one('product.product', 'Item', readonly=True)
    stage = fields.Selection(
        selection=lambda self: self.env['purchase.order']._fields['garment_stage'].selection, readonly=True)
    date_order = fields.Datetime('Order Date', readonly=True)
    date_planned = fields.Datetime('Promised', readonly=True)
    date_received = fields.Datetime('Receipt Date', readonly=True)
    qty_ordered = fields.Float('Ordered', readonly=True)
    qty_received = fields.Float('Received', readonly=True)
    qty_pending = fields.Float('Pending', readonly=True)
    lead_days = fields.Float('Lead Time (days)', readonly=True, aggregator='avg')
    days_late = fields.Float('Days Late', readonly=True, aggregator='avg')
    on_time = fields.Integer('On Time', readonly=True, aggregator='sum')
    line_count = fields.Integer('Lines', readonly=True, aggregator='sum')
    received_count = fields.Integer('Received Lines', readonly=True, aggregator='sum',
                                    help="Lines whose goods arrived; on-time % = On Time / Received Lines. "
                                         "Service orders without a receipt (embroidery, printing) are not counted.")
    amount = fields.Float('Amount', readonly=True)

    @property
    def _table_query(self):
        return SQL("""
            SELECT
                pol.id AS id,
                po.partner_id AS partner_id,
                po.company_id AS company_id,
                po.garment_plan_id AS plan_id,
                po.id AS purchase_id,
                pol.product_id AS product_id,
                po.garment_stage AS stage,
                po.date_order AS date_order,
                pol.date_planned AS date_planned,
                po.effective_date AS date_received,
                pol.product_qty AS qty_ordered,
                pol.qty_received AS qty_received,
                GREATEST(pol.product_qty - pol.qty_received, 0) AS qty_pending,
                CASE WHEN po.effective_date IS NOT NULL
                     THEN EXTRACT(EPOCH FROM (po.effective_date - po.date_order)) / 86400.0 END AS lead_days,
                CASE WHEN po.effective_date IS NOT NULL AND po.effective_date > pol.date_planned
                     THEN EXTRACT(EPOCH FROM (po.effective_date - pol.date_planned)) / 86400.0
                     ELSE 0 END AS days_late,
                CASE WHEN po.effective_date IS NOT NULL AND po.effective_date <= pol.date_planned
                     THEN 1 ELSE 0 END AS on_time,
                1 AS line_count,
                CASE WHEN po.effective_date IS NOT NULL THEN 1 ELSE 0 END AS received_count,
                pol.price_subtotal AS amount
            FROM purchase_order_line pol
            JOIN purchase_order po ON po.id = pol.order_id
            WHERE po.state != 'cancel' AND po.garment_plan_id IS NOT NULL
        """)
