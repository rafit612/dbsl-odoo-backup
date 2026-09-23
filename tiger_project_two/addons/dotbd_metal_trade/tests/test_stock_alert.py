from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestStockAlert(MetalTradeCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.factory = cls.env['stock.location'].create({
            'name': 'Factory Floor', 'usage': 'internal', 'location_id': cls.stock.id})
        cls.keeper = cls.env['res.users'].create({
            'name': 'Factory Manager', 'login': 'factory_manager', 'email': 'factory@example.com',
            'group_ids': [(6, 0, [cls.env.ref('stock.group_stock_user').id])]})

    def _alert(self, **vals):
        return self.env['metal.stock.alert'].create(dict({'user_ids': [(6, 0, self.keeper.ids)]}, **vals))

    def _warnings(self, alert):
        return alert.message_ids.filtered(lambda m: self.keeper.partner_id in m.partner_ids)

    def test_factory_without_mother_coil_is_warned_although_the_store_is_full(self):
        """The client's case: the godown holds plenty, the factory floor has no mother coil."""
        self._add_stock(self.alu, 2500.0, self.stock, count=30, uom=self.uom_coil)  # small coils in the godown
        self._add_stock(self.alu, 1000.0, self.factory, count=1, uom=self.uom_mother)
        alert = self._alert(product_id=self.alu.id, location_id=self.factory.id, count_uom_id=self.uom_mother.id,
                            min_count=2)
        self.assertEqual(alert.free_count, 1.0)
        warned = alert._mt_check()
        self.assertEqual(warned, alert)
        self.assertEqual(alert.state, 'low')
        self.assertEqual(len(self._warnings(alert)), 1)

        alert._mt_check()
        self.assertEqual(len(self._warnings(alert)), 1, "told once, not on every run")

        self._add_stock(self.alu, 1000.0, self.factory, count=1, uom=self.uom_mother)
        alert._mt_check()
        self.assertEqual(alert.state, 'ok')

    def test_reserved_stock_is_not_free(self):
        self._add_stock(self.piece, 200.0, self.stock, count=40, uom=self.uom_piece)
        alert = self._alert(product_id=self.piece.id, warehouse_id=self.wh.id, min_weight=150.0)
        alert._mt_check()
        self.assertEqual(alert.state, 'ok')
        order = self._sale([(self.piece, 100.0, 20, 340.0, self.uom_piece)])
        order.picking_ids.action_assign()
        alert._mt_check()
        self.assertEqual(alert.free_weight, 100.0)
        self.assertEqual(alert.state, 'low')

    def test_store_rule_ignores_the_other_warehouse(self):
        self._add_stock(self.piece, 500.0, self.stock2, count=100, uom=self.uom_piece)
        alert = self._alert(product_id=self.piece.id, warehouse_id=self.wh.id, min_weight=10.0)
        alert._mt_check()
        self.assertEqual(alert.state, 'low')
        company_wide = self._alert(product_id=self.piece.id, min_weight=10.0)
        company_wide._mt_check()
        self.assertEqual(company_wide.state, 'ok')

    def test_category_rule_adds_products(self):
        self._add_stock(self.piece, 60.0, self.stock, count=12, uom=self.uom_piece)
        self._add_stock(self.coil, 82.5, self.stock, count=1, uom=self.uom_coil)
        alert = self._alert(categ_id=self.category.id, warehouse_id=self.wh.id, min_weight=100.0)
        self.assertEqual(alert.free_weight, 142.5)

    def test_rule_needs_what_and_minimum(self):
        with self.assertRaises(ValidationError):
            self._alert(warehouse_id=self.wh.id, min_weight=10.0)
        with self.assertRaises(ValidationError):
            self._alert(product_id=self.piece.id)

    def test_cron_runs(self):
        alert = self._alert(product_id=self.piece.id, min_weight=10.0)
        self.env['metal.stock.alert']._cron_check()
        self.assertEqual(alert.state, 'low')
