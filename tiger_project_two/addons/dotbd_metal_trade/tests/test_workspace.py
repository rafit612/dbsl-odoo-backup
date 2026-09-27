from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, tagged
from odoo.tests.common import new_test_user

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestWorkspace(MetalTradeCommon):
    def setUp(self):
        super().setUp()
        self.workspace = self.env['metal.trade.workspace']

    def _query(self, qty=100):
        result = self.workspace.create_query(self.customer.id, self.wh.id,
            [{'product_id': self.piece.id, 'qty': qty}])
        return self.env['metal.order.query'].browse(result['id'])

    def test_live_code_search_and_exact_stock_locations(self):
        self.piece.default_code = 'WS-COIL-99'
        self._add_stock(self.piece, 75, self.stock, count=15, uom=self.uom_piece)
        self._add_stock(self.piece, 25, self.stock2, count=5, uom=self.uom_piece)
        result = self.workspace.search_products('WS-COIL-99', self.wh.id)
        self.assertEqual(len(result['products']), 1)
        product = result['products'][0]
        self.assertEqual(product['free'], 75)
        self.assertEqual(product['total_free'], 100)
        self.assertEqual({r['id'] for r in product['locations']}, {self.stock.id, self.stock2.id})
        self.assertFalse(self.workspace.search_products('DOES-NOT-EXIST')['products'])

    def test_query_links_requests_quotes_and_shortage_without_duplicates(self):
        self._add_stock(self.piece, 75, self.stock, count=15, uom=self.uom_piece)
        query = self._query(100)
        requests = self.env['metal.demand.request'].search([('query_id', '=', query.id)])
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests.quantity, 100)
        self.assertEqual(self.workspace.query_detail(query.id)['stage'], 'checking')
        detail = self.workspace.apply_decision(query.id, 'quote_available')
        self.assertEqual(query.sale_order_id.order_line.product_uom_qty, 75)
        self.assertEqual(detail['shortages'][0]['short'], 25)
        self.assertEqual(requests.sale_order_id, query.sale_order_id)
        self.assertEqual(detail['stage'], 'quotation')
        with self.assertRaises(UserError):
            self.workspace.apply_decision(query.id, 'full_demand')
        self.assertEqual(len(query.shortage_ids), 1)
        order = query.sale_order_id
        order.action_confirm()
        self.assertEqual(self.workspace.query_detail(query.id)['stage'], 'to_deliver')
        self._validate(order.picking_ids)
        self.assertEqual(self.workspace.query_detail(query.id)['stage'], 'to_invoice')
        invoice = order._create_invoices()
        detail = self.workspace.query_detail(query.id)
        self.assertEqual(detail['stage'], 'closed_short')
        self.assertEqual(detail['invoices'][0]['id'], invoice.id)
        self.assertEqual(detail['lines'][0]['delivered'], 75)
        self.assertEqual(detail['deliveries'][0]['state'], 'done')

    def test_filters_groups_and_pdf(self):
        query = self._query(45)
        self.workspace.apply_decision(query.id, 'pre_order')
        filters = {'search': query.name, 'warehouse_id': self.wh.id}
        overview = self.workspace.overview(filters)
        self.assertEqual(overview['stats']['queries'], 1)
        self.assertEqual(overview['stats']['requests'], 0)  # query-name search is not request reference search
        self.assertEqual(overview['stats']['short_kg'], 45)
        product_filters = {'search': self.piece.name, 'customer_id': self.customer.id}
        grouped = self.workspace.overview(product_filters, 'shortages', 1, 'product')
        self.assertEqual(grouped['groups'][0]['short'], 45)
        action = self.workspace.export_queries(query_id=query.id)
        html, _ = self.env['ir.actions.report']._render_qweb_html(action['report_name'], query.ids)
        self.assertIn(query.name.encode(), html)
        self.assertIn(b'45.0', html)

    def test_invalid_input_and_cross_company(self):
        for quantity in (0, -1, float('nan'), float('inf'), 'invalid'):
            with self.assertRaises(UserError):
                self.workspace.create_query(self.customer.id, self.wh.id,
                    [{'product_id': self.piece.id, 'qty': quantity}])
        with self.assertRaises(UserError):
            self.workspace.create_query(self.customer.id, False, [{'product_id': self.piece.id, 'qty': 1}])
        company = self.env['res.company'].create({'name': 'Workspace Other Company'})
        other = self.env['stock.warehouse'].search([('company_id', '=', company.id)], limit=1)
        with self.assertRaises(UserError):
            self.workspace.search_products('', other.id)
        query = self.env['metal.order.query'].with_company(company).create({})
        with self.assertRaises(UserError):
            self.workspace.query_detail(query.id)

    def test_feature_and_document_access(self):
        user = new_test_user(self.env, login='workspace_user', groups='base.group_user')
        user.group_ids = [Command.set(self.env.ref('base.group_user').ids)]
        workspace = self.workspace.with_user(user)
        with self.assertRaises(AccessError):
            workspace.bootstrap()
        user.group_ids = [Command.link(self.env.ref('dotbd_metal_trade.group_order_query').id)]
        query = self._query(10)
        self.workspace.apply_decision(query.id, 'full_demand')
        detail = workspace.query_detail(query.id)
        self.assertFalse(detail['order'])
        self.assertEqual(detail['stage'], 'restricted')
        self.assertFalse(detail['invoices'])
        self.assertFalse(detail['can_quote'])


@tagged('post_install', '-at_install')
class TestWorkspaceUi(HttpCase):
    """Real browser: the page mounts, live search finds a product by short code, Add to List fills the basket."""

    def test_workspace_search_and_add_to_list(self):
        self.env['product.product'].create({
            'name': 'Workspace UI Coil', 'default_code': 'WSUI0001', 'type': 'consu', 'is_storable': True,
            'uom_id': self.env.ref('uom.product_uom_kgm').id})
        code = """
            const wait = async (check) => {
                for (let i = 0; i < 100; i++) {
                    const found = check();
                    if (found) return found;
                    await new Promise((r) => setTimeout(r, 100));
                }
                throw new Error('workspace: element never appeared');
            };
            if (document.querySelector('.mtw-error')) throw new Error('workspace shows an error');
            const input = document.querySelector('#mtw-product');
            input.value = 'WSUI0001';
            input.dispatchEvent(new Event('input', {bubbles: true}));
            const row = await wait(() => [...document.querySelectorAll('.mtw-product')]
                .find((el) => el.innerText.includes('WSUI0001')));
            row.querySelector('.mtw-add').click();
            await wait(() => [...document.querySelectorAll('.mtw-basket-line')]
                .find((el) => el.innerText.includes('Workspace UI Coil')));
            console.log('test successful');
        """
        self.browser_js(
            '/odoo/action-dotbd_metal_trade.action_metal_workspace',
            "(async () => { try { %s } catch (e) { console.error(e.message); } })();" % code,
            ready="!!(document.querySelector('.mtw .mtw-header h1') && document.querySelector('.mtw-kpis'))",
            login='admin',
        )
