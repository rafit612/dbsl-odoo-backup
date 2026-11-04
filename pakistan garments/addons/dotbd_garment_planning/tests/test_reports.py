from ast import literal_eval

from odoo.tests import tagged

from .common import GarmentCommon

REPORTS = {
    'dotbd_garment_planning.action_report_garment_production_planning': 'plan_lines',
    'dotbd_garment_planning.action_report_garment_yarn_requirement': 'yarn_lines',
    'dotbd_garment_planning.action_report_garment_fabric_planning': 'fabric',
    'dotbd_garment_planning.action_report_garment_yarn_procurement': 'fabric',
    'dotbd_garment_planning.action_report_garment_tna': 'plan',
    'dotbd_garment_planning.action_report_garment_dyeing': 'dyeing',
    'dotbd_garment_planning.action_report_garment_dye_mill': 'dye_mill',
    'dotbd_garment_planning.action_report_garment_cutting': 'cutting',
    'dotbd_garment_planning.action_report_garment_bom_cost': 'final_bom',
    'dotbd_garment_planning.action_report_garment_order_status': 'plan',
    'dotbd_garment_planning.action_report_garment_plan': 'plan',
    # these three carry the challan number, so they have to be rendered, not only eyeballed
    'dotbd_garment_planning.action_report_garment_bag_register': 'fabric',
    'dotbd_garment_planning.action_report_garment_yarn_allocation': 'allocation',
    'dotbd_garment_planning.action_report_garment_roll': 'rolls',
}

# Most layouts quote the sales order, which is the handle everyone uses. The three registers quote
# the plan they belong to instead, so each is checked for the challan number it was extended to
# print — the thing that would silently vanish if a column were mis-wired.
EXPECTED_TEXT = {
    'dotbd_garment_planning.action_report_garment_bag_register': 'RPT-SP-001',
    'dotbd_garment_planning.action_report_garment_yarn_allocation': 'RPT-SP-001',
    'dotbd_garment_planning.action_report_garment_roll': 'RPT-SP-001',
}


@tagged('post_install', '-at_install')
class TestReports(GarmentCommon):
    """RPT-1..8: every PDF layout renders with a plan that has gone through the stages."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.order, cls.plan = cls.confirmed_plan()
        plan = cls.plan
        plan.action_generate_stage_plans()
        cls.env['stock.quant']._update_available_quantity(cls.cotton, cls.stock_location, 100.0)
        plan.fabric_plan_ids.action_submit()
        plan.fabric_plan_ids.action_approve()
        dyeing = plan.dyeing_plan_ids
        dyeing.dye_mill_id = cls.dye_mill
        for line in dyeing.line_ids:
            line.lab_dip_id = cls.lab_dip_black if line.colour_value_id == cls.black else cls.lab_dip_white
        dyeing.action_approve()
        dyeing.action_create_po()
        cutting = plan.cutting_plan_ids
        cutting.action_approve()
        cutting.line_ids[:1].write({'actual_cut_qty': 102, 'rejected_qty': 1})
        final_bom = plan.final_bom_ids
        final_bom.action_generate_bom()
        final_bom.action_compute_cost()
        # a challan, the bags and rolls registered against it, and the allocation that issued the yarn
        picking_type = cls.env['stock.picking.type'].search(
            [('code', '=', 'incoming'), ('company_id', '=', cls.company.id)], limit=1)
        cls.challan_picking = cls.env['stock.picking'].create({
            'picking_type_id': picking_type.id,
            'partner_id': cls.yarn_vendor.id,
            'location_id': picking_type.default_location_src_id.id,
            'location_dest_id': picking_type.default_location_dest_id.id,
            'garment_challan_no': 'RPT-SP-001',
            'garment_challan_date': '2026-10-01',
        })
        plan.fabric_plan_ids.action_generate_bag_register()
        plan.fabric_plan_ids.bag_ids.picking_id = cls.challan_picking
        plan.fabric_plan_ids.action_generate_rolls()
        plan.fabric_plan_ids.roll_ids.picking_id = cls.challan_picking
        allocation = cls.env['garment.yarn.allocation'].browse(
            plan.fabric_plan_ids.action_create_allocation()['res_id'])
        allocation.picking_id = cls.env['stock.picking'].create({
            'picking_type_id': picking_type.id,
            'partner_id': cls.knitter.id,
            'location_id': picking_type.default_location_src_id.id,
            'location_dest_id': picking_type.default_location_dest_id.id,
            # no number typed: yarn sent on carries the challan it arrived on
            'garment_source_picking_id': cls.challan_picking.id,
        })
        cls.records = {
            'plan': plan,
            'allocation': allocation,
            'rolls': plan.fabric_plan_ids.roll_ids,
            'plan_lines': plan.line_ids,
            'yarn_lines': plan.fabric_plan_ids.yarn_line_ids,
            'fabric': plan.fabric_plan_ids,
            'dyeing': dyeing,
            'dye_mill': cls.env['garment.dye.mill.report'].search([('plan_id', '=', plan.id)]),
            'cutting': cutting,
            'final_bom': final_bom,
        }

    def test_all_reports_render(self):
        Report = self.env['ir.actions.report']
        for xmlid, key in REPORTS.items():
            with self.subTest(report=xmlid):
                records = self.records[key]
                self.assertTrue(records, key)
                html, _type = Report._render_qweb_html(xmlid, records.ids)
                expected = EXPECTED_TEXT.get(
                    xmlid, self.dye_mill.name if key == 'dye_mill' else self.order.name)
                self.assertIn(expected, html.decode())

    def test_the_production_menus_open_the_garment_orders(self):
        """Garments → Production had only Final BOMs, so nobody could find the manufacturing orders
        (asked from a live database, 17 September 2026)."""
        _order, plan = self.confirmed_plan()
        plan.action_generate_stage_plans()
        bom = plan.final_bom_ids
        bom.action_generate_bom()
        bom.action_submit()
        bom.action_approve()
        bom.action_release()
        action = self.env.ref('dotbd_garment_planning.action_garment_productions')
        productions = self.env['mrp.production'].search(literal_eval(action.domain))
        self.assertTrue(productions & plan.production_ids, "the menu lists this order's manufacturing orders")
        work_action = self.env.ref('dotbd_garment_planning.action_garment_workorders')
        work_orders = self.env['mrp.workorder'].search(literal_eval(work_action.domain))
        self.assertTrue(work_orders, "and the work orders of those production orders")

    def test_every_reporting_menu_can_print(self):
        """A report only appears in Print on the model it is bound to, so every Reporting menu's model
        must have one — the client could not find the PDFs when the menu listed lines (2026-09-16)."""
        menus = self.env['ir.ui.menu'].search([('parent_id.name', '=', 'Reporting'),
                                               ('parent_id.parent_id.name', '=', 'Garments')])
        self.assertTrue(menus, "the Garments > Reporting menus exist")
        bound = self.env['ir.actions.report'].search([('binding_model_id', '!=', False)])
        bound_models = set(bound.mapped('binding_model_id.model'))
        for menu in menus:
            with self.subTest(menu=menu.name):
                model = menu.action.res_model
                self.assertIn(model, bound_models,
                              "%s lists %s but no report is bound to it: no Print entry" % (menu.name, model))

    def test_reports_print_from_the_line_menus(self):
        Report = self.env['ir.actions.report']
        cases = [
            ('dotbd_garment_planning.action_report_garment_dyeing_lines', self.records['dyeing'].line_ids),
            ('dotbd_garment_planning.action_report_garment_cutting_lines', self.records['cutting'].line_ids),
            ('dotbd_garment_planning.action_report_garment_bom_cost_lines', self.records['final_bom'].cost_line_ids),
            ('dotbd_garment_planning.action_report_garment_tna_tasks',
             self.plan.project_id.task_ids.filtered('is_tna_activity')[:3]),
            ('dotbd_garment_planning.action_report_garment_yarn_procurement_lines',
             self.records['fabric'].purchase_order_ids.order_line),
        ]
        for xmlid, records in cases:
            with self.subTest(report=xmlid):
                self.assertTrue(records, xmlid)
                html = Report._render_qweb_html(xmlid, records.ids)[0].decode()
                self.assertIn(self.order.name, html)

    def test_pdf_buttons_on_the_documents(self):
        """Every garment document offers its PDF from a button, not only from Odoo's Print menu."""
        cases = [
            (self.plan, 'action_print_pdf', 'dotbd_garment_planning.report_garment_plan'),
            (self.plan, 'action_print_tna_pdf', 'dotbd_garment_planning.report_gp_tna'),
            (self.records['fabric'], 'action_print_pdf', 'dotbd_garment_planning.report_gp_fabric_planning'),
            (self.records['dyeing'], 'action_print_pdf', 'dotbd_garment_planning.report_gp_dyeing'),
            (self.records['cutting'], 'action_print_pdf', 'dotbd_garment_planning.report_gp_cutting'),
            (self.records['final_bom'], 'action_print_pdf', 'dotbd_garment_planning.report_gp_bom_cost'),
        ]
        for record, method, report_name in cases:
            with self.subTest(document=record._name, button=method):
                # discard_logo_check: on a company without a document layout Odoo answers any print with the
                # "configure your layout" wizard first (ir_actions_report.report_action), admin only
                action = getattr(record.with_context(discard_logo_check=True), method)()
                self.assertEqual(action['type'], 'ir.actions.report')
                self.assertEqual(action['report_name'], report_name)
                self.assertEqual(action['context']['active_ids'], record.ids)

    def test_report_content(self):
        Report = self.env['ir.actions.report']
        html = Report._render_qweb_html('dotbd_garment_planning.action_report_garment_yarn_requirement',
                                        self.records['yarn_lines'].ids)[0].decode()
        self.assertIn('Cotton 30/1 Combed', html)
        self.assertIn('315.21', html)      # procurement kg after 100 kg stock (covers the BOM rounding)
        html = Report._render_qweb_html('dotbd_garment_planning.action_report_garment_cutting',
                                        self.records['cutting'].ids)[0].decode()
        self.assertIn('Fabric Reconciliation', html)
        html = Report._render_qweb_html('dotbd_garment_planning.action_report_garment_order_status',
                                        self.plan.ids)[0].decode()
        self.assertIn('Yarn', html)
