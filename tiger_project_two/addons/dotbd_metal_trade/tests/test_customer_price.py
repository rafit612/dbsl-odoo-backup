from odoo import Command, fields
from odoo.tests import Form, new_test_user, tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestCustomerPrice(MetalTradeCommon):
    """Each customer has their own price per product: the last one they paid. Quotations start from it, and a
    price below cost is warned about (client 2026-10-16)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Price = cls.env['metal.customer.price']
        cls.other = cls.env['res.partner'].create({'name': 'Another Customer', 'is_company': True})
        cls.seller = new_test_user(
            cls.env, login='mt_price_seller', groups='base.group_user,sales_team.group_sale_salesman,'
                                                     'dotbd_metal_trade.group_quick_quote,dotbd_metal_trade.group_quick_invoice')

    def _quote(self, product, partner=None, qty=10.0):
        """A quotation line made like the order form does: no price typed."""
        form = Form(self.env['sale.order'])
        form.partner_id = partner or self.customer
        with form.order_line.new() as line:
            line.product_id = product
            line.product_uom_qty = qty
        return form.save()

    def test_a_confirmed_sale_becomes_the_customers_price_and_the_next_quotation_starts_there(self):
        self.assertEqual(self._quote(self.coil).order_line.price_unit, 330.0)  # never sold: the product price
        first = self._sale([(self.coil, 100.0, 0, 310.0)])
        row = self.Price._mt_find(self.customer, self.coil, self.company)
        self.assertEqual((row.price_unit, row.sale_order_id, row.date), (310.0, first, first.date_order.date()))
        quote = self._quote(self.coil)
        self.assertEqual(quote.order_line.price_unit, 310.0)
        self.assertIn('310', quote.order_line.mt_last_price_text)
        self.assertIn(first.name, quote.order_line.mt_last_price_text)
        # another customer is not given this customer's price
        self.assertEqual(self._quote(self.coil, self.other).order_line.price_unit, 330.0)

    def test_a_newer_sale_replaces_the_price_and_keeps_the_one_before(self):
        first = self._sale([(self.coil, 100.0, 0, 310.0)])
        second = self._sale([(self.coil, 50.0, 0, 320.0)])
        row = self.Price._mt_find(self.customer, self.coil, self.company)
        self.assertEqual((row.price_unit, row.previous_price, row.previous_order_id), (320.0, 310.0, first))
        # the order itself shows what was paid before it, not its own price
        self.assertIn(first.name, second.order_line.mt_last_price_text)
        # an older invoice posted late does not replace the newer price
        journal = self.env['account.journal'].search([('type', '=', 'sale'), ('company_id', '=', self.company.id)], limit=1)
        self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.customer.id, 'journal_id': journal.id,
            'invoice_date': fields.Date.subtract(fields.Date.today(), days=30),
            'invoice_line_ids': [Command.create({'product_id': self.coil.id, 'quantity': 1.0, 'price_unit': 200.0,
                                                 'tax_ids': [Command.clear()]})],
        }).action_post()
        self.assertEqual(row.price_unit, 320.0)

    def test_switching_off_the_setting_keeps_the_product_price(self):
        self._sale([(self.coil, 100.0, 0, 310.0)])
        self.company.mt_use_customer_price = False
        self.assertEqual(self._quote(self.coil).order_line.price_unit, 330.0)

    def test_a_price_below_cost_is_warned_and_noted_on_the_order(self):
        order = self._sale([(self.mother, 100.0, 0, 250.0)], confirm=False)  # the mother coil costs 300
        line = order.order_line
        self.assertTrue(line.mt_below_cost)
        self.assertEqual(order.mt_below_cost_count, 1)
        self.assertIn('Below cost', line.mt_price_note)
        order.action_confirm()
        self.assertIn('Priced below cost', order.message_ids[:3].mapped('body').__str__())
        self.assertFalse(self._sale([(self.mother, 100.0, 0, 350.0)]).order_line.mt_below_cost)

    def test_the_cost_of_the_chosen_coils_counts_not_the_average(self):
        self.sheet.product_tmpl_id.lot_valuated = True  # each coil keeps its own cost
        Lot = self.env['stock.lot']
        cheap = Lot.create({'name': 'CHEAP', 'product_id': self.sheet.id, 'standard_price': 200.0})
        dear = Lot.create({'name': 'DEAR', 'product_id': self.sheet.id, 'standard_price': 400.0})
        self._add_stock(self.sheet, 100.0, self.stock, lot=cheap, price=200.0)  # Odoo 18 values the receipt at its price
        self._add_stock(self.sheet, 100.0, self.stock, lot=dear, price=400.0)
        self.assertAlmostEqual(self.sheet._mt_unit_cost(self.company, {dear: 50.0})[0], 400.0)
        self.assertAlmostEqual(self.sheet._mt_unit_cost(self.company, {cheap: 50.0, dear: 50.0})[0], 300.0)
        Quick = self.env['metal.quick.quote']
        self.assertTrue(Quick.price_check(self.sheet.id, self.customer.id, 350.0, [{'lot_id': dear.id, 'qty': 50.0}])['below_cost'])
        self.assertFalse(Quick.price_check(self.sheet.id, self.customer.id, 350.0, [{'lot_id': cheap.id, 'qty': 50.0}])['below_cost'])

    def test_quick_quotation_offers_the_customers_price_and_hides_the_cost_from_sellers(self):
        self._sale([(self.mother, 100.0, 0, 360.0)])
        Quick = self.env['metal.quick.quote'].with_user(self.seller)
        pricing = Quick.item_locations(self.mother.id, self.customer.id)['pricing']
        self.assertTrue(pricing['use_last'])
        self.assertEqual(pricing['last_price'], 360.0)
        self.assertEqual(pricing['cost_text'], '')  # the seller is warned, but does not see the figure
        self.assertTrue(Quick.price_check(self.mother.id, self.customer.id, 250.0)['below_cost'])
        self.assertTrue(self.env['metal.quick.quote'].price_check(self.mother.id, self.customer.id, 250.0)['cost_text'])
        self.assertFalse(Quick.item_locations(self.mother.id, self.other.id)['pricing']['use_last'])

    def test_product_price_going_up_is_shown(self):
        self._sale([(self.coil, 100.0, 0, 310.0)])
        self.coil.lst_price = 350.0
        line = self._quote(self.coil).order_line
        self.assertTrue(line.mt_price_went_up)
        self.assertIn('customer last paid', line.mt_price_note)
        self.assertTrue(self.Price._mt_find(self.customer, self.coil, self.company).price_went_up)

    def test_quick_invoice_shows_each_price_with_the_last_one_and_below_cost(self):
        self._sale([(self.mother, 10.0, 0, 360.0)])
        self._add_stock(self.mother, 100.0, self.stock, lot_name='CP-1')
        order = self._sale([(self.mother, 100.0, 0, 250.0)])
        self._validate(order.picking_ids)
        overview = self.env['metal.quick.invoice'].with_user(self.seller).customer_overview(self.customer.id)
        row = next(r for r in overview['to_invoice'] if r['id'] == order.id)
        self.assertTrue(row['prices'][0]['below_cost'])
        self.assertEqual(row['prices'][0]['note'], 'Below cost')  # no figure for the seller
        self.assertIn('360', row['prices'][0]['last_text'])

    def test_an_invoice_without_order_updates_the_price(self):
        journal = self.env['account.journal'].search([('type', '=', 'sale'), ('company_id', '=', self.company.id)], limit=1)
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.customer.id, 'journal_id': journal.id,
            'invoice_date': fields.Date.today(),
            'invoice_line_ids': [Command.create({'product_id': self.coil.id, 'quantity': 20.0, 'price_unit': 305.0,
                                                 'tax_ids': [Command.clear()]})],
        })
        invoice.action_post()
        row = self.Price._mt_find(self.customer, self.coil, self.company)
        self.assertEqual((row.price_unit, row.invoice_id), (305.0, invoice))
        # an invoice made from an order does not change it: the order already did
        order = self._sale([(self.coil, 10.0, 0, 315.0)])
        self._add_stock(self.coil, 10.0, self.stock, lot_name='CP-INV')
        self._validate(order.picking_ids)
        self._invoice(order)
        self.assertEqual((row.price_unit, row.sale_order_id), (315.0, order))

    def test_prices_are_rebuilt_from_past_sales(self):
        first = self._sale([(self.coil, 100.0, 0, 300.0)])
        second = self._sale([(self.coil, 100.0, 0, 305.0)])
        self.Price.search([]).unlink()
        self.Price._mt_rebuild()
        row = self.Price._mt_find(self.customer, self.coil, self.company)
        self.assertEqual((row.price_unit, row.sale_order_id), (305.0, second))
        self.assertEqual((row.previous_price, row.previous_order_id), (300.0, first))

    def test_price_changes_are_tracked_in_the_chatter(self):
        self._sale([(self.coil, 100.0, 0, 310.0)])
        self.env.cr.precommit.run()  # the price is made by one sale and changed by a later one, as in real use
        row = self.Price._mt_find(self.customer, self.coil, self.company)
        self.assertIn('Price from', ' '.join(row.message_ids.mapped('body')))
        order = self._sale([(self.coil, 10.0, 0, 310.0)], confirm=False)
        order.order_line.price_unit = 280.0
        note = order.message_ids[0].body
        self.assertIn('Unit price changed', note)
        self.assertIn('310', note)
        self.assertIn('280', note)
        order.action_confirm()
        self.env.cr.precommit.run()  # Odoo writes tracking values when the transaction commits
        row.invalidate_recordset(['message_ids'])
        # the new price is tracked on the customer price, old value → new value
        tracked = row.message_ids.tracking_value_ids.filtered(lambda t: t.field_id.name == 'price_unit')
        self.assertEqual((tracked[:1].old_value_float, tracked[:1].new_value_float), (310.0, 280.0))
