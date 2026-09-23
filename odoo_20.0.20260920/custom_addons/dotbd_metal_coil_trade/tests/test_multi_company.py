from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestMultiCompany(MetalTradeCommon):
    """Two independent companies and a branch of the first one (03 AD-14)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_b = cls.env['res.company'].create({'name': 'Metal Trade Company B'})
        cls.branch = cls.env['res.company'].create({'name': 'Main Company Branch', 'parent_id': cls.company.id})
        cls.env.user.company_ids = [Command.link(cls.company_b.id), Command.link(cls.branch.id)]
        cls.wh_b = cls.env['stock.warehouse'].search([('company_id', '=', cls.company_b.id)], limit=1)
        cls.wh_branch = cls.env['stock.warehouse'].create({
            'name': 'Branch Store', 'code': 'BRN', 'company_id': cls.branch.id})
        # record rules do not apply to the superuser, so the visibility tests need a real user
        cls.group_user = cls.env['res.users'].create({
            'name': 'Metal Group User', 'login': 'metal_group_user',
            'company_id': cls.company.id,
            'company_ids': [Command.set([cls.company.id, cls.company_b.id, cls.branch.id])],
            'group_ids': [Command.link(cls.env.ref('base.group_user').id),
                          Command.link(cls.env.ref('stock.group_stock_user').id),
                          Command.link(cls.env.ref('dotbd_metal_coil_trade.group_lc_user').id)],
        })

    # ------------------------------------------------------------------ stock stays per company

    def test_stock_and_reports_are_separate_per_company(self):
        self._add_stock(self.alu, 1000.0, self.stock, count=1, uom=self.uom_mother)
        self._add_stock(self.alu, 500.0, self.wh_b.lot_stock_id, count=5, lot_name='B-OPEN', uom=self.uom_coil,
                        company=self.company_b)
        self.env['metal.stock.form.report'].invalidate_model()

        def rows(company):
            return {(row['warehouse_id'][0] if row['warehouse_id'] else False, row['count_uom_id'][0]): row['on_hand_weight']
                    for row in self.env['metal.stock.form.report'].with_company(company).search_read(
                        [('product_id', '=', self.alu.id), ('company_id', 'in', company.ids)],
                        ['warehouse_id', 'count_uom_id', 'on_hand_weight'])}

        rows_a = rows(self.company)
        rows_b = rows(self.company_b)
        self.assertEqual(rows_a.get((self.wh.id, self.uom_mother.id)), 1000.0)
        self.assertNotIn((self.wh_b.id, self.uom_coil.id), rows_a, "company B stock must not show in company A")
        self.assertEqual(rows_b.get((self.wh_b.id, self.uom_coil.id)), 500.0)
        self.assertNotIn((self.wh.id, self.uom_mother.id), rows_b, "company A stock must not show in company B")

    def test_record_rule_hides_other_company_documents(self):
        lc_b = self.env['metal.lc'].create({
            'name': 'LC-B-001', 'company_id': self.company_b.id, 'partner_id': self.vendor.id,
            'currency_id': self.company_b.currency_id.id})
        visible = self.env['metal.lc'].with_user(self.group_user).with_context(
            allowed_company_ids=self.company.ids).search([('name', '=', 'LC-B-001')])
        self.assertFalse(visible, "an LC of another company must not be visible")
        self.assertTrue(lc_b.with_context(allowed_company_ids=self.company_b.ids).exists())

    # ------------------------------------------------------------------ branches

    def test_branch_uses_the_parent_company_lc(self):
        """A branch purchase order may use an LC opened by its parent company (account.journal pattern)."""
        lc = self.env['metal.lc'].create({
            'name': 'LC-PARENT-001', 'company_id': self.company.id, 'partner_id': self.vendor.id,
            'currency_id': self.company.currency_id.id})
        order = self.env['purchase.order'].with_company(self.branch).create({
            'partner_id': self.vendor.id, 'company_id': self.branch.id, 'mt_lc_id': lc.id,
            'order_line': [Command.create({
                'product_id': self.alu.id, 'product_qty': 100.0, 'price_unit': 300.0,
                'mt_count_uom_id': self.uom_coil.id, 'mt_count_qty': 1.0})],
        })
        order.button_confirm()  # company check runs here; no error = the branch may use the parent LC
        self.assertEqual(order.mt_lc_id, lc)
        self.assertIn(order, lc.purchase_ids)

    def test_branch_lc_is_visible_from_the_parent_but_not_sideways(self):
        lc = self.env['metal.lc'].create({
            'name': 'LC-PARENT-002', 'company_id': self.company.id, 'partner_id': self.vendor.id,
            'currency_id': self.company.currency_id.id})
        as_user = self.env['metal.lc'].with_user(self.group_user)
        found = as_user.with_context(allowed_company_ids=self.branch.ids).search([('id', '=', lc.id)])
        self.assertTrue(found, "a branch must see the LCs of its parent company")
        other = as_user.with_context(allowed_company_ids=self.company_b.ids).search([('id', '=', lc.id)])
        self.assertFalse(other, "an unrelated company must not see them")

    def test_processing_order_follows_the_warehouse_company(self):
        order = self.env['metal.process.order'].with_company(self.company).create({
            'warehouse_id': self.wh_branch.id, 'product_id': self.alu.id,
            'count_uom_id': self.uom_mother.id,
        })
        self.assertEqual(order.company_id, self.branch, "the order belongs to the company owning the warehouse")
        self.assertEqual(order.location_id, self.wh_branch.lot_stock_id)

    def test_count_adjustment_rejects_a_location_of_another_company(self):
        with self.assertRaises(UserError):
            self.env['metal.count.adjustment'].create({
                'name': 'Wrong company', 'company_id': self.company.id, 'product_id': self.alu.id,
                'count_uom_id': self.uom_coil.id, 'location_id': self.wh_b.lot_stock_id.id, 'new_count': 3.0,
            })
