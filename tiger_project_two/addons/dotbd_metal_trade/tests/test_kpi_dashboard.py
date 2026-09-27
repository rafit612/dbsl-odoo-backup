from odoo.tests import tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestKpiDashboard(MetalTradeCommon):

    def _request(self, partner, qty, party_type='customer', end_customer=None):
        return self.env['metal.demand.request'].create({
            'partner_id': partner.id, 'party_type': party_type, 'product_id': self.piece.id, 'quantity': qty,
            'end_customer_id': (end_customer or partner).id})

    def test_figures_follow_the_client_list(self):
        rival = self.env['res.partner'].create({'name': 'Rival Traders'})
        builder = self.env['res.partner'].create({'name': 'Tower Builder'})
        first = self._request(self.customer, 1000.0, end_customer=builder)
        echo = self._request(rival, 1000.0, party_type='competitor', end_customer=builder)
        self.assertEqual(echo.demand_id, first.demand_id, "same metal for the same end customer is one demand")

        board = self.env['metal.kpi.dashboard'].create({'product_id': self.piece.id})
        self.assertEqual(board.request_count, 2)
        self.assertEqual(board.asked_qty, 2000.0)
        self.assertEqual(board.demand_count, 1)
        self.assertEqual(board.demand_qty, 1000.0, "the echo is not counted twice")
        self.assertEqual(board.end_customer_count, 1)
        self.assertEqual(board.direct_qty, 1000.0)
        self.assertEqual(board.competitor_qty, 1000.0)
        self.assertEqual(board.duplicate_count, 2)
        self.assertEqual(board.unfulfilled_count, 1)

        action = board.action_view_competitor()
        self.assertEqual(self.env['metal.demand.request'].search(action['domain']), echo)

    def test_served_and_stock_figures(self):
        self._add_stock(self.piece, 200.0, self.stock, count=40, uom=self.uom_piece)
        order = self._sale([(self.piece, 50.0, 10, 340.0, self.uom_piece)])
        self._validate(order.picking_ids)
        self.env['metal.stock.alert'].create({'product_id': self.piece.id, 'min_weight': 500.0})._mt_check()
        board = self.env['metal.kpi.dashboard'].create({'product_id': self.piece.id})
        self.assertEqual(board.delivered_qty, 50.0)
        self.assertEqual(board.low_alert_count, 1)

    def test_menu_opens(self):
        action = self.env['metal.kpi.dashboard'].action_open()
        self.assertEqual(action['res_model'], 'metal.kpi.dashboard')

    def test_customer_code_grouping_and_drilldowns(self):
        self.piece.default_code = 'KPI-SS-001'
        rival = self.env['res.partner'].create({'name': 'Chart Rival'})
        builder = self.env['res.partner'].create({'name': 'Chart Builder'})
        first = self._request(self.customer, 250.0, end_customer=builder)
        echo = self._request(rival, 250.0, party_type='competitor', end_customer=builder)
        self._request(rival, 100.0)
        board = self.env['metal.kpi.dashboard'].create({
            'customer_id': builder.id, 'search_text': 'KPI-SS', 'analysis_source': 'request'})
        self.assertEqual(set(board.request_ids.ids), {first.id, echo.id})
        self.assertEqual(board.request_count, 2)
        self.assertEqual(board.demand_count, 1)
        rows = board._analysis_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['qty'], 500.0)
        self.assertEqual(rows[0]['code'], 'KPI-SS-001')
        self.assertIn('KPI-SS-001', board.analysis_html)
        for method, mode in [('action_analysis_graph', 'graph'), ('action_analysis_table', 'pivot'),
                             ('action_analysis_list', 'list')]:
            action = getattr(board, method)()
            self.assertEqual(action['views'][0], (False, mode))
            self.assertEqual(set(self.env[action['res_model']].search(action['domain']).ids), {first.id, echo.id})
        board.group_by = 'customer'
        self.assertEqual(len(board._analysis_rows()), 2)
        board.analysis_source = 'demand'
        self.assertEqual(board._analysis_rows()[0]['qty'], 250.0)
        board.search_text = 'missing-code'
        self.assertFalse(board._analysis_rows())
        self.assertFalse(board.request_ids)
        self.assertEqual(board.request_count, 0)
        self.assertIn('No matching records', board.analysis_html)

    def test_order_analysis_and_pdf(self):
        order = self._sale([(self.piece, 50.0, 10, 340.0, self.uom_piece)])
        self.env.flush_all()
        board = self.env['metal.kpi.dashboard'].create({
            'product_id': self.piece.id, 'customer_id': order.partner_id.id, 'analysis_source': 'order'})
        self.assertEqual(board.order_count, 1)
        self.assertEqual(board.ordered_qty, 50.0)
        self.assertEqual(board._analysis_rows()[0]['qty'], 50.0)
        action = board.action_view_orders()
        self.assertEqual(self.env['sale.order'].search(action['domain']), order)
        for grouping in ('product', 'customer', 'month', 'state'):
            board.group_by = grouping
            self.assertEqual(sum(row['qty'] for row in board._analysis_rows()), 50.0)
        report = board.action_download_pdf()
        self.assertEqual(report['report_type'], 'qweb-pdf')
        html, _ = self.env['ir.actions.report']._render_qweb_html(report['report_name'], board.ids)
        self.assertIn(b'Metal Trade KPI Dashboard', html)
        self.assertIn(b'50.00', html)
        board.date_to = board.date_from
        self.assertEqual(board.order_count, 0)

    def test_invalid_dates(self):
        from odoo.exceptions import ValidationError
        from odoo import fields
        from dateutil.relativedelta import relativedelta
        today = fields.Date.context_today(self.env.user)
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env['metal.kpi.dashboard'].create({
                'date_from': today, 'date_to': today - relativedelta(days=1)})

    def test_category_and_product_filters_intersect(self):
        self._request(self.customer, 100.0)
        unrelated = self.env['product.category'].create({'name': 'Unrelated KPI Category'})
        board = self.env['metal.kpi.dashboard'].create({
            'product_id': self.piece.id, 'categ_id': unrelated.id})
        self.assertEqual(board.request_count, 0)
        self.assertFalse(board._analysis_rows())

    def test_dashboard_access_and_company_selection(self):
        from odoo import Command
        from odoo.exceptions import AccessError, ValidationError
        from odoo.tests.common import new_test_user
        user = new_test_user(self.env, login='kpi_reader', groups='base.group_user')
        user.group_ids = [Command.set(self.env.ref('base.group_user').ids)]
        with self.assertRaises(AccessError):
            self.env['metal.kpi.dashboard'].with_user(user).action_open()
        user.group_ids = [Command.link(self.env.ref('dotbd_metal_trade.group_order_query').id)]
        board = self.env['metal.kpi.dashboard'].with_user(user).create({'search_text': 'NONEXISTENT-KPI-CODE'})
        self.assertIn('No matching records', board.analysis_html)
        self.assertEqual(board.order_count, 0)
        other_company = self.env['res.company'].create({'name': 'Other KPI Company'})
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env['metal.kpi.dashboard'].with_context(allowed_company_ids=self.company.ids).create(
                {'company_id': other_company.id})
