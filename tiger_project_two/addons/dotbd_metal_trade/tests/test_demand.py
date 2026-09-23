from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestOrderQueryAndDemand(MetalTradeCommon):
    """The counter checks availability, decides, and whatever is missed lands in the demand report."""

    def _query(self, lines, warehouse=None):
        return self.env['metal.order.query'].create({
            'warehouse_id': (warehouse or self.wh).id,
            'line_ids': [Command.create({
                'product_id': product.id, 'asked_qty': qty,
                'count_uom_id': form.id if form else False, 'asked_count': count,
            }) for product, qty, count, form in lines],
        })

    def _decide(self, query, decision, partner=None, new_name=None, phone=None):
        action = getattr(query, {
            'quote_available': 'action_mt_quote_available', 'full_demand': 'action_mt_quote_full',
            'pre_order': 'action_mt_pre_order', 'cancelled': 'action_mt_cancel'}[decision])()
        self.assertEqual(action['res_model'], 'metal.query.customer', 'the customer window opens first')
        wizard = self.env['metal.query.customer'].with_context(action['context']).create({
            'mode': 'new' if new_name else 'existing',
            'partner_id': (partner or self.customer).id if not new_name else False,
            'name': new_name, 'phone': phone,
        })
        return wizard.action_confirm()

    # ------------------------------------------------------------------ availability

    def test_query_shows_free_stock_and_shortage(self):
        self._add_stock(self.alu, 300.0, self.stock, count=3, uom=self.uom_coil)
        query = self._query([(self.alu, 500.0, 6, self.uom_coil)])
        line = query.line_ids
        self.assertAlmostEqual(line.available_qty, 300.0, places=2)
        self.assertAlmostEqual(line.short_qty, 200.0, places=2)
        self.assertIn('Partly available', line.state_text)
        self.assertIn(self.stock.complete_name, line.location_text)

    def test_query_without_stock_says_so(self):
        query = self._query([(self.alu, 500.0, 6, self.uom_coil)])
        self.assertEqual(query.line_ids.available_qty, 0.0)
        self.assertEqual(query.line_ids.state_text, 'Not in stock')

    # ------------------------------------------------------------------ the four decisions

    def test_quote_available_quotes_stock_and_records_the_rest(self):
        self._add_stock(self.alu, 300.0, self.stock, count=3, uom=self.uom_coil)
        query = self._query([(self.alu, 500.0, 6, self.uom_coil)])
        self._decide(query, 'quote_available')
        self.assertEqual(query.state, 'quoted')
        order = query.sale_order_id
        self.assertAlmostEqual(order.order_line.product_uom_qty, 300.0, places=2)
        shortage = query.shortage_ids
        self.assertEqual(len(shortage), 1)
        self.assertAlmostEqual(shortage.short_qty, 200.0, places=2)
        self.assertEqual(shortage.source, 'quote_available')
        self.assertEqual(shortage.partner_id, self.customer)

    def test_quote_full_demand_quotes_everything(self):
        self._add_stock(self.alu, 300.0, self.stock, count=3, uom=self.uom_coil)
        query = self._query([(self.alu, 500.0, 6, self.uom_coil)])
        self._decide(query, 'full_demand')
        self.assertAlmostEqual(query.sale_order_id.order_line.product_uom_qty, 500.0, places=2)
        self.assertAlmostEqual(query.shortage_ids.short_qty, 200.0, places=2, msg='we still could not serve 200 kg')

    def test_pre_order_records_the_whole_demand(self):
        query = self._query([(self.alu, 500.0, 6, self.uom_coil)])
        self._decide(query, 'pre_order')
        self.assertEqual(query.state, 'pre_order')
        self.assertAlmostEqual(query.shortage_ids.short_qty, 500.0, places=2)
        self.assertEqual(query.shortage_ids.source, 'pre_order')

    def test_cancel_keeps_the_demand_without_a_quotation(self):
        self._add_stock(self.alu, 300.0, self.stock, count=3, uom=self.uom_coil)
        query = self._query([(self.alu, 500.0, 6, self.uom_coil)])
        self._decide(query, 'cancelled')
        self.assertEqual(query.state, 'cancel')
        self.assertFalse(query.sale_order_id)
        self.assertAlmostEqual(query.shortage_ids.short_qty, 500.0, places=2, msg='nothing was served at all')

    def test_new_customer_is_created_and_phone_filled_on_an_existing_one(self):
        query = self._query([(self.alu, 100.0, 1, self.uom_coil)])
        self._decide(query, 'pre_order', new_name='Walk-in Steel House', phone='+000 999 111')
        partner = query.partner_id
        self.assertEqual(partner.name, 'Walk-in Steel House')
        self.assertEqual(partner.phone, '+000 999 111')

        self.customer.phone = False
        second = self._query([(self.alu, 100.0, 1, self.uom_coil)])
        self._decide(second, 'pre_order', phone='+000 222 333')
        self.assertEqual(self.customer.phone, '+000 222 333', 'a missing mobile is completed from the query')

    # ------------------------------------------------------------------ short delivery

    def test_short_delivery_is_recorded_as_lost_demand(self):
        self._add_stock(self.coil, 500.0, self.stock, count=6, uom=self.uom_coil)
        order = self._sale([(self.coil, 500.0, 6, 330.0, self.uom_coil)])
        delivery = order.picking_ids
        self._validate(delivery, {self.coil: 400.0}, backorder=False)
        order._mt_sync_to_delivered()
        shortage = self.env['metal.demand.shortage'].search([('sale_order_id', '=', order.id)])
        self.assertEqual(len(shortage), 1)
        self.assertAlmostEqual(shortage.short_qty, 100.0, places=2)
        self.assertEqual(shortage.source, 'short_delivery')

    # ------------------------------------------------------------------ short code

    def test_short_code_is_generated_and_must_stay_unique(self):
        self.alu.categ_id.mt_code_prefix = 'ALU'
        self.alu.default_code = False
        self.alu.action_mt_generate_short_code()
        self.assertEqual(self.alu.default_code, 'ALU0001')
        self.coil.categ_id = self.alu.categ_id
        self.coil.default_code = False
        self.coil.action_mt_generate_short_code()
        self.assertEqual(self.coil.default_code, 'ALU0002', 'the number continues')
        with self.assertRaises(ValidationError):
            self.piece.default_code = 'ALU0001'
        # the button on the template form and the list action work on the template too
        self.piece.categ_id = self.alu.categ_id
        self.piece.default_code = False
        self.piece.product_tmpl_id.action_mt_generate_short_code()
        self.assertEqual(self.piece.default_code, 'ALU0003')

    def test_shortage_carries_the_short_code_of_the_moment(self):
        self.alu.default_code = 'ALU9999'
        query = self._query([(self.alu, 100.0, 1, self.uom_coil)])
        self._decide(query, 'cancelled')
        self.assertEqual(query.shortage_ids.product_code, 'ALU9999')


@tagged('post_install', '-at_install')
class TestLeftoverCoil(MetalTradeCommon):
    """What is left on the mother coil after cutting is its own kind of stock (client 2026-09-21)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.uom_leftover = cls.env['uom.uom'].create({
            'name': 'Leftover Coil', 'relative_factor': 1.0,
            'relative_uom_id': cls.env.ref('uom.product_uom_unit').id,
        })
        cls.alu.product_tmpl_id.write({'mt_form_ids': [Command.create({
            'count_uom_id': cls.uom_leftover.id, 'weight': 300.0, 'sequence': 9})]})

    def test_partly_cut_coil_becomes_a_leftover(self):
        lot = self._add_stock(self.alu, 1000.0, self.stock, count=1, lot_name='MC-LEFT', uom=self.uom_mother)
        process = self.env['metal.process.order'].create({
            'warehouse_id': self.wh.id, 'product_id': self.alu.id, 'lot_id': lot.id,
            'count_uom_id': self.uom_mother.id, 'leftover_count_uom_id': self.uom_leftover.id,
            'output_ids': [Command.create({
                'product_id': self.alu.id, 'count_uom_id': self.uom_coil.id,
                'count_qty': 6, 'weight_qty': 600.0})],
        })
        process.action_process()
        self.env['metal.stock.count.report'].invalidate_model()
        counts = {}
        for uom, qty in self.env['metal.stock.count.report']._read_group(
                [('product_id', '=', self.alu.id), ('count_uom_id', '!=', False)],
                ['count_uom_id'], ['count_qty:sum']):
            counts[uom.name] = qty
        self.assertEqual(counts.get('Mother Coil', 0), 0, 'the coil is no longer a full mother coil')
        self.assertEqual(counts.get('Leftover Coil', 0), 1, 'the 400 kg rest is one leftover coil')
        self.assertEqual(counts.get('Coil', 0), 6)

    def test_fully_used_coil_leaves_no_leftover(self):
        lot = self._add_stock(self.alu, 1000.0, self.stock, count=1, lot_name='MC-FULL', uom=self.uom_mother)
        process = self.env['metal.process.order'].create({
            'warehouse_id': self.wh.id, 'product_id': self.alu.id, 'lot_id': lot.id,
            'count_uom_id': self.uom_mother.id, 'leftover_count_uom_id': self.uom_leftover.id,
            'finish_input': True, 'input_count': 1,
            'output_ids': [Command.create({
                'product_id': self.alu.id, 'count_uom_id': self.uom_coil.id,
                'count_qty': 10, 'weight_qty': 990.0})],
        })
        process.action_process()
        self.env['metal.stock.count.report'].invalidate_model()
        leftover = sum(self.env['metal.stock.count.report'].search([
            ('product_id', '=', self.alu.id), ('count_uom_id', '=', self.uom_leftover.id)]).mapped('count_qty'))
        self.assertEqual(leftover, 0, 'nothing is left when the coil is fully used')
