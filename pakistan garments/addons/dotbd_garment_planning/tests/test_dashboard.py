from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged
from .common import GarmentCommon


@tagged('post_install', '-at_install')
class TestManagementDashboard(GarmentCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.order, cls.plan = cls.confirmed_plan()
        cls.user = cls.create_user('dashboard_operator', 'dotbd_garment_planning.group_garment_user')

    def test_cohort_totals_and_empty_filter(self):
        filters = {'partner_id': self.customer.id}
        data = self.env['garment.plan'].get_management_dashboard(filters)
        self.assertEqual(data['count'], 1)
        self.assertEqual(data['totals']['ordered'], self.plan.qty_pcs)
        self.assertEqual(data['totals']['wip'], self.plan.qty_pcs)
        self.assertEqual(data['totals']['produced'], 0)
        self.assertEqual(data['totals']['delivered'], 0)
        self.assertEqual(data['groups'][0]['ids'], self.plan.ids)
        data = self.env['garment.plan'].get_management_dashboard({'partner_id': -1})
        self.assertEqual(data['count'], 0)
        self.assertEqual(data['totals']['ordered'], 0)
        self.assertIsNone(data['correlation'])

    def test_date_filter_and_validation(self):
        self.order.commitment_date = '2026-09-18 12:00:00'
        data = self.env['garment.plan'].with_context(tz='UTC').get_management_dashboard({
            'date_basis': 'commitment_date', 'date_from': '2026-09-18', 'date_to': '2026-09-18', 'partner_id': self.customer.id})
        self.assertEqual(data['count'], 1)
        self.assertEqual(self.env['garment.plan'].get_management_dashboard({
            'date_basis': 'commitment_date', 'date_from': '2026-09-19', 'partner_id': self.customer.id})['count'], 0)
        with self.assertRaises(ValidationError):
            self.env['garment.plan'].get_management_dashboard({'date_from': '2026-09-19', 'date_to': '2026-09-18'})
        with self.assertRaises(ValidationError):
            self.env['garment.plan'].get_management_dashboard({'group_by': 'company_id.name'})

    def test_commercial_security(self):
        data = self.env['garment.plan'].with_user(self.user).get_management_dashboard()
        self.assertFalse(data['can_cost'])
        self.assertEqual(data['commercial'], [])
        outsider = self.create_user('dashboard_outsider', 'base.group_user')
        with self.assertRaises(AccessError):
            self.env['garment.plan'].with_user(outsider).get_management_dashboard()

    def test_margin_says_when_no_cost_is_known(self):
        """Margin repeats the order value when the products have no cost; the screen must not call that profit."""
        data = self.env['garment.plan'].get_management_dashboard({'partner_id': self.customer.id})
        row = data['commercial'][0]
        self.assertFalse(row['costed'], "no standard price on the demo garments")
        self.assertAlmostEqual(row['margin'], row['untaxed'], places=2)
        self.order.order_line[0].purchase_price = 2.0
        row = self.env['garment.plan'].get_management_dashboard({'partner_id': self.customer.id})['commercial'][0]
        self.assertTrue(row['costed'])
        self.assertLess(row['margin'], row['untaxed'])

    def test_order_status_board_pipeline_matches_the_plan(self):
        """Each dashboard row carries the same 9-stage status pipeline as the order's own stage strip,
        so the board's pills and the order's form never disagree."""
        data = self.env['garment.plan'].get_management_dashboard({'partner_id': self.customer.id})
        # the columns are the stages of current_stage itself, minus its terminal 'Delivered' marker,
        # so the board can never name a stage differently from the rest of the module
        stages = dict(self.env['garment.plan'].fields_get(['current_stage'])['current_stage']['selection'])
        self.assertEqual(data['pipeline_stages'], [label for key, label in stages.items() if key != 'done'])
        self.assertNotIn(stages['done'], data['pipeline_stages'])
        row = data['rows'][0]
        self.assertEqual(len(row['pipeline']), 9, "packing is a stage of its own (client, 27 October)")
        self.assertEqual(row['pipeline'][-2]['key'], 'packing', "packing comes before delivery")
        by_key = {cell['key']: cell for cell in row['pipeline']}
        self.assertEqual(by_key['yarn']['status'], self.plan.yarn_status)
        self.assertEqual(by_key['delivery']['status'], self.plan.delivery_status)
        for cell in row['pipeline']:
            self.assertTrue(cell['status_label'])

    def test_sidebar_navigation_has_a_menu_tree_to_read(self):
        """The dashboard sidebar is built from the web client's menu tree, keyed on the app's xmlid.
        Rename that menu and the sidebar would silently come up empty, so hold the contract here:
        the app exists, it has categories, and its screens are real actions."""
        app = self.env.ref('dotbd_garment_planning.menu_garment_root')
        categories = self.env['ir.ui.menu'].search([('parent_id', '=', app.id)])
        self.assertGreaterEqual(len(categories), 10, 'the sidebar groups screens by these categories')
        screens = self.env['ir.ui.menu'].search([('id', 'child_of', app.id), ('action', '!=', False)])
        self.assertGreaterEqual(len(screens), 30)
        self.assertTrue(all(screen.action.exists() for screen in screens),
                        'every sidebar entry must open a real action')
        # a user with only the base garments role still gets a usable menu, never an empty sidebar
        visible = self.env['ir.ui.menu'].with_user(self.user).search([('id', 'child_of', app.id), ('action', '!=', False)])
        self.assertTrue(visible, 'the sidebar would be empty for a plain garments user')

    def test_both_colour_schemes_compile_and_use_tokens(self):
        """Odoo Enterprise ships a light and a dark scheme; the dashboard must be readable in both.

        The dark bundle only redefines the tokens, so what this holds is: every colour in the dashboard
        stylesheet is a token, the dark file is part of web.assets_web_dark and both bundles compile.
        """
        import re
        from pathlib import Path
        static = Path(__file__).resolve().parent.parent / 'static' / 'src' / 'dashboard'
        light = (static / 'dashboard.scss').read_text()
        dark = (static / 'dashboard.dark.scss').read_text()
        rules = light.split('.gp-dashboard {', 1)[1]        # past the token block
        hard_coded = [line.strip() for line in rules.splitlines()
                      if re.search(r'(#[0-9a-fA-F]{3,8}\b|(?<![\w-])(?:white|black)(?![\w-]))', line)
                      and not line.strip().startswith('//')]
        self.assertFalse(hard_coded, "colours below the token block must use var(--gp-*): %s" % hard_coded)
        for token in re.findall(r'--gp-[a-z0-9-]+', light.split('.gp-dashboard {', 1)[0]):
            self.assertIn(token, dark, "%s has no dark value" % token)

        for bundle in ('web.assets_backend', 'web.assets_web_dark'):
            assets = self.env['ir.qweb']._get_asset_bundle(bundle, css=True, js=False)
            self.assertTrue(assets.css(), "%s does not compile" % bundle)
        dark_files = [f for f in self.env['ir.qweb']._get_asset_bundle(
            'web.assets_web_dark', css=True, js=False).stylesheets if 'dotbd_garment_planning' in f.url]
        self.assertTrue(any('dashboard.dark.scss' in f.url for f in dark_files),
                        "the dark tokens are not in the dark bundle")
        light_files = self.env['ir.qweb']._get_asset_bundle('web.assets_backend', css=True, js=False).stylesheets
        self.assertFalse([f for f in light_files if 'dark.scss' in f.url and 'dotbd_garment_planning' in f.url],
                         "light mode must not load the dark tokens")

    def test_closed_revision_excluded_and_pdf_scope(self):
        self.plan.state = 'superseded'
        self.assertEqual(self.env['garment.plan'].get_management_dashboard({'partner_id': self.customer.id})['count'], 0)
        values = self.env['report.dotbd_garment_planning.report_management_overview']._get_report_values([], {'filters': {'partner_id': -1}})
        self.assertEqual(values['overview']['count'], 0)
        html, _ = self.env['ir.actions.report']._render_qweb_html(
            'dotbd_garment_planning.action_report_management_overview', [], data={'filters': {'partner_id': -1}})
        self.assertIn(b'Management Overview', html)
