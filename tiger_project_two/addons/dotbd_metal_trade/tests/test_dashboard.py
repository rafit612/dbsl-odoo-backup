from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, tagged
from odoo.tests.common import new_test_user

from ..models.metal_access import FEATURE_GROUPS
from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestDashboard(MetalTradeCommon):
    """Metal Dashboard: one call returns every section the user may see, with the filters applied."""

    def setUp(self):
        super().setUp()
        self.board = self.env['metal.dashboard']
        self._add_stock(self.piece, 200.0, self.stock, count=40, uom=self.uom_piece)
        self._add_stock(self.piece, 100.0, self.stock2, count=20, uom=self.uom_piece)
        order = self._sale([(self.piece, 50.0, 10, 340.0, self.uom_piece)])
        self._validate(order.picking_ids)
        self.env['metal.stock.alert'].create({'product_id': self.piece.id, 'min_weight': 1000.0})._mt_check()
        ticket = self.env['metal.weighbridge.ticket'].create({'vehicle': 'TRK-1', 'weight_in': 9000.0})
        self.ticket = ticket

    def test_every_section_is_filled(self):
        data = self.board.get_data({})
        k = data['kpis']
        self.assertEqual(k['revenue'], 17000.0)
        self.assertEqual(k['sold_kg'], 50.0)
        self.assertEqual(k['delivered_kg'], 50.0)
        self.assertEqual(k['delivered_count'], 10.0)
        self.assertEqual(k['stock_kg'], 250.0)
        self.assertEqual(k['stock_count'], 50.0)
        self.assertIn('stock_value', k, 'the administrator is an inventory manager')
        self.assertEqual(k['alerts_low'], 1)
        self.assertEqual(k['lorries_on_site'], 1)
        self.assertIn('lc_running', k)
        self.assertIn('cut_kg', k)
        self.assertIn('short_kg', k)
        self.assertEqual({r['label'] for r in data['charts']['stock_warehouse']}, {self.wh.name, self.wh2.name})
        self.assertEqual(data['charts']['top_products'][0]['id'], self.piece.id)
        self.assertEqual(data['lists']['lorries'][0]['id'], self.ticket.id)
        row = next(r for r in data['analysis']['rows'] if r['key'] == self.piece.id)
        self.assertEqual((row['sold_kg'], row['delivered_kg'], row['revenue']), (50.0, 50.0, 17000.0))

    def test_filters_and_grouping(self):
        only_second = self.board.get_data({'warehouse_id': self.wh2.id})
        self.assertEqual(only_second['kpis']['stock_kg'], 100.0)
        self.assertEqual(only_second['kpis']['sold_kg'], 0.0, 'the order was sold from the main warehouse')
        other = self.env['res.partner'].create({'name': 'Somebody Else'})
        self.assertEqual(self.board.get_data({'partner_id': other.id})['kpis']['revenue'], 0.0)
        by_customer = self.board.get_data({'group_by': 'customer'})['analysis']
        self.assertEqual(by_customer['rows'][0]['key'], self.customer.id)
        by_month = self.board.get_data({'group_by': 'month'})['analysis']
        self.assertTrue(by_month['rows'][0]['label'])
        product = self.board.suggest('product', self.piece.name[:6])
        self.assertIn(self.piece.id, [p['id'] for p in product])

    def test_drill_down_actions(self):
        for target in ('sales', 'deliveries', 'stock', 'lcs', 'shipments', 'cuttings', 'shortages', 'demand',
                       'alerts', 'weighbridge'):
            action = self.board.open_records(target, {'warehouse_id': self.wh.id})
            self.env[action['res_model']].search(action['domain'], limit=1)

    def test_operations_count_the_import_and_sales_desk_and_open_each_number(self):
        lc = self.env['metal.lc'].create({'name': 'LC-DASH-1', 'partner_id': self.vendor.id,
                                          'currency_id': self.company.currency_id.id, 'amount': 1000.0})
        lc.action_open()
        ops = self.board.get_data({})['ops']
        self.assertEqual({link['target'] for link in ops['links']} >= {
            'link_packing', 'link_shipment', 'link_purchase', 'link_quotation', 'link_quick_quote',
            'link_quick_invoice', 'link_quick_delivery'}, True)
        status = {entry['kind']: entry for entry in ops['status']}
        self.assertEqual(set(status), {'lc', 'packing', 'shipment', 'purchase'})
        lc_open = next(row for row in status['lc']['rows'] if row['target'] == 'lc_open')
        self.assertGreaterEqual(lc_open['count'], 1)
        forms = {form['label']: form for form in ops['forms']}
        self.assertEqual((forms['Piece']['count'], forms['Piece']['kg']), (50.0, 250.0))
        self.assertEqual([o['target'] for o in ops['origins']],
                         ['stock_lc', 'stock_purchase', 'stock_packing', 'stock_shipment'])
        self.assertEqual({d['target'] for d in ops['desk']},
                         {'desk_queries', 'desk_quoted', 'desk_left', 'desk_requests', 'desk_short'})
        # every number opens its records
        targets = [link['target'] for link in ops['links']] + [row['target'] for e in ops['status'] for row in e['rows']]
        targets += [d['target'] for d in ops['desk']] + [o['target'] for o in ops['origins']]
        for target in targets:
            action = self.board.open_operation(target, {})
            if action.get('res_model'):
                self.env[action['res_model']].search(action.get('domain') or [], limit=1)
        action = self.board.open_operation('lc_open', {})
        self.assertIn(lc, self.env['metal.lc'].search(action['domain']))
        action = self.board.open_operation('stock_form', {}, forms['Piece']['id'])
        self.assertEqual(sum(self.env['metal.stock.count.report'].search(action['domain']).mapped('count_qty')), 50.0)

    def test_the_dashboard_is_for_administrators_and_the_people_they_choose(self):
        self.assertNotIn('group_dashboard', FEATURE_GROUPS)
        admin = new_test_user(self.env, login='dash_admin', groups='base.group_user,base.group_system')
        self.assertTrue(admin.has_group('dotbd_metal_trade.group_dashboard'))
        clerk = new_test_user(self.env, login='dash_clerk', groups='base.group_user')
        self.env['res.groups']._mt_grant_all_users()  # every feature to every user: still not the dashboard
        self.assertFalse(clerk.has_group('dotbd_metal_trade.group_dashboard'))
        clerk.group_ids = [Command.link(self.env.ref('dotbd_metal_trade.group_dashboard').id)]
        self.assertTrue(self.board.with_user(clerk).get_data({}))

    def test_sections_follow_the_user_rights(self):
        user = new_test_user(self.env, login='dash_user', groups='base.group_user')
        user.group_ids = [Command.set(self.env.ref('base.group_user').ids)]
        with self.assertRaises(AccessError):
            self.board.with_user(user).get_data({})
        user.group_ids = [Command.link(self.env.ref('dotbd_metal_trade.group_dashboard').id),
                          Command.link(self.env.ref('stock.group_stock_user').id)]
        data = self.board.with_user(user).get_data({})
        self.assertIn('stock_kg', data['kpis'])
        self.assertNotIn('stock_value', data['kpis'], 'values only for inventory managers')
        self.assertNotIn('lc_running', data['kpis'])
        self.assertNotIn('revenue', data['kpis'])


@tagged('post_install', '-at_install')
class TestDashboardUi(HttpCase):

    def test_dashboard_renders_charts_and_filters(self):
        product = self.env['product.product'].create({
            'name': 'Dashboard UI Coil', 'default_code': 'DASH0001', 'is_storable': True,
            'uom_id': self.env.ref('uom.product_uom_kgm').id})
        stock = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1).lot_stock_id
        self.env['stock.quant'].create({'product_id': product.id, 'location_id': stock.id,
                                        'inventory_quantity': 500.0}).action_apply_inventory()
        code = """
            const wait = async (step, check) => {
                for (let i = 0; i < 100; i++) { const x = check(); if (x) return x; await new Promise((r) => setTimeout(r, 100)); }
                throw new Error('dashboard: never saw ' + step);
            };
            if (document.querySelector('.mtd-error')) throw new Error('dashboard shows an error');
            await wait('kpi cards', () => document.querySelectorAll('.mtd-kpi').length >= 4);
            await wait('a chart', () => document.querySelector('.mtd-card canvas'));
            const drawer = document.querySelector('.mtd-picker').closest('details');
            if (drawer) drawer.open = true;  // the filters sit in a collapsible panel
            const input = document.querySelector('.mtd-picker input');
            input.focus();
            input.value = 'DASH0001';
            input.dispatchEvent(new Event('input', {bubbles: true}));
            const pick = await wait('the product suggestion', () => [...document.querySelectorAll('.mtd-suggest button')].find((b) => b.innerText.includes('Dashboard UI Coil')));
            pick.dispatchEvent(new MouseEvent('mousedown', {bubbles: true}));
            await wait('the filter chip', () => [...document.querySelectorAll('.mtd-chips .mtd-chip')].find((c) => c.innerText.includes('Dashboard UI Coil')));
            await wait('the reload', () => !document.querySelector('.mtd-btn .fa-spin'));
            if (document.querySelector('.mtd-error')) throw new Error('filtering failed');
            console.log('test successful');
        """
        self.browser_js(
            '/odoo/action-dotbd_metal_trade.action_metal_dashboard',
            "(async () => { try { %s } catch (e) { console.error(e.message); } })();" % code,
            ready="!!(document.querySelector('.o_metal_dashboard h1') && document.querySelector('.mtd-kpis'))",
            login='admin',
        )
        self.assertTrue(product)
