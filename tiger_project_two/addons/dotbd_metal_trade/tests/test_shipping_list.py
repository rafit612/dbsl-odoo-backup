import re

from odoo import Command, fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestShippingList(MetalTradeCommon):
    """The supplier ships part of an order: a shipping list T038A, T038B...; the LC comes at the port (client 2026-10-05)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.uom_crate = cls.env.ref('dotbd_metal_trade.uom_crate')
        cls.coil = cls._product('SS Mother Coil (ship)', [(cls.uom_mother, 0.0)], cost=300.0, price=330.0)
        cls.crate = cls._product('SS Crate (ship)', [(cls.uom_crate, 0.0)], cost=300.0, price=330.0)
        cls.crate.mt_form_ids.write({'piece_count': 12})
        cls.lc = cls.env['metal.lc'].create({
            'name': 'LC-SL-001', 'partner_id': cls.vendor.id, 'currency_id': cls.company.currency_id.id,
            'amount': 5000000.0})
        cls.lc.action_open()
        cls.lc2 = cls.env['metal.lc'].create({
            'name': 'LC-SL-002', 'partner_id': cls.vendor.id, 'currency_id': cls.company.currency_id.id,
            'amount': 5000000.0})
        cls.po1 = cls._po(cls, [(cls.coil, 10000.0), (cls.crate, 600.0)])
        cls.po2 = cls._po(cls, [(cls.coil, 6000.0)])

    def _po(self, lines, vendor=None):
        order = self.env['purchase.order'].create({
            'partner_id': (vendor or self.vendor).id,
            'order_line': [Command.create({'product_id': p.id, 'product_qty': q, 'price_unit': 300.0}) for p, q in lines]})
        order.button_confirm()
        return order

    def _wizard(self, orders, send=None):
        """Create a shipping list through the wizard; send = {order line: kg}, others are left out."""
        wizard = self.env['metal.shipping.wizard'].with_context(
            active_model='purchase.order', active_ids=orders.ids).create({})
        for row in wizard.line_ids:
            if send is None:
                continue
            if row.purchase_line_id in send:
                row.qty = send[row.purchase_line_id]
            else:
                row.selected = False
        action = wizard.action_create()
        return self.env['metal.packing.list'].browse(action['res_id'])

    def _coils(self, packing, goods, weights):
        return self.env['metal.packing.list.line'].create([{
            'packing_id': packing.id, 'goods_id': goods.id, 'net_weight': w, 'gross_weight': w + 25.0}
            for w in weights])

    def test_the_number_is_the_order_number_and_a_letter(self):
        first_line = self.po1.order_line[0]
        first = self._wizard(self.po1, {first_line: 6000.0})
        self.assertEqual(first.name, '%sA' % self.po1.name)
        self.assertEqual(first.goods_ids.sent_qty, 6000.0)
        self.assertEqual(first.state, 'draft')
        # the rest of the order goes later: the wizard only offers what is left, and the letter moves on
        wizard = self.env['metal.shipping.wizard'].with_context(
            active_model='purchase.order', active_ids=self.po1.ids).create({})
        left = {row.purchase_line_id: (row.sent_qty, row.qty) for row in wizard.line_ids}
        self.assertEqual(left[first_line], (6000.0, 4000.0))
        self.assertEqual(left[self.po1.order_line[1]], (0.0, 600.0))
        second = self._wizard(self.po1)
        self.assertEqual(second.name, '%sB' % self.po1.name)
        self.assertEqual(second.goods_ids.mapped('sent_qty'), [4000.0, 600.0])

    def test_goods_of_two_orders_give_a_combined_number_with_each_orders_own_letter(self):
        self._wizard(self.po1, {self.po1.order_line[0]: 6000.0})  # po1 -> A
        both = self._wizard(self.po1 | self.po2, {self.po1.order_line[0]: 4000.0, self.po2.order_line: 6000.0})
        self.assertEqual(both.name, '%sB%sA' % (self.po1.name, self.po2.name))
        self.assertEqual(sorted(both.purchase_ids.mapped('name')), sorted([self.po1.name, self.po2.name]))

    def test_a_quality_follows_the_number_after_a_dash(self):
        packing = self._wizard(self.po1 | self.po2)
        self.assertEqual(packing.name, '%sA%sA' % (self.po1.name, self.po2.name))
        packing.quality = '7K'
        self.assertEqual(packing.name, '%sA%sA-7K' % (self.po1.name, self.po2.name))
        self.assertEqual(self.env['metal.packing.list.goods'].search([('packing_id', '=', packing.id)])[:1].letter, 'A')

    def test_one_supplier_per_list_and_only_confirmed_orders(self):
        other_vendor = self.env['res.partner'].create({'name': 'Other Vendor', 'is_company': True})
        other = self._po([(self.coil, 100.0)], vendor=other_vendor)
        with self.assertRaises(UserError):
            self.env['metal.shipping.wizard'].with_context(
                active_model='purchase.order', active_ids=(self.po1 | other).ids).create({})
        draft = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'order_line': [Command.create({
                'product_id': self.coil.id, 'product_qty': 10.0, 'price_unit': 1.0})]})
        with self.assertRaises(UserError):
            draft.action_mt_new_packing_list()

    def test_every_coil_gets_its_label_from_its_own_order(self):
        packing = self._wizard(self.po1 | self.po2, {self.po1.order_line[0]: 6000.0, self.po2.order_line: 6000.0})
        goods1 = packing.goods_ids.filtered(lambda g: g.purchase_id == self.po1)
        goods2 = packing.goods_ids.filtered(lambda g: g.purchase_id == self.po2)
        rows1 = self._coils(packing, goods1, [3010.0, 2990.0])
        rows2 = self._coils(packing, goods2, [6000.0])
        self.assertEqual(rows1.mapped('label_no'), ['%sA.01' % self.po1.name, '%sA.02' % self.po1.name])
        self.assertEqual(rows2.label_no, '%sA.01' % self.po2.name)
        self.assertEqual((rows1[0].product_id, rows1[0].purchase_line_id), (self.coil, self.po1.order_line[0]))
        self.assertEqual(rows1.mapped('item_ref'), ['Coil 1', 'Coil 2'])
        self.assertEqual(goods1.entered_qty, 6000.0)

    def test_the_delivery_cannot_be_validated_without_the_lc_or_the_coils(self):
        packing = self._wizard(self.po1, {self.po1.order_line[0]: 6000.0})
        self._coils(packing, packing.goods_ids, [3010.0])
        with self.assertRaises(UserError):  # no LC yet
            packing.action_validate_delivery()
        packing.lc_id = self.lc
        empty = self._wizard(self.po2)
        empty.lc_id = self.lc
        with self.assertRaises(UserError):  # no coils entered
            empty.action_validate_delivery()

    def test_validating_puts_the_goods_under_the_lc_and_names_each_lot_after_its_label(self):
        packing = self._wizard(self.po1, {self.po1.order_line[0]: 6000.0, self.po1.order_line[1]: 600.0})
        coil_goods, crate_goods = packing.goods_ids.sorted('sequence')
        self._coils(packing, coil_goods, [3010.0, 2990.0])
        self._coils(packing, crate_goods, [600.0])
        packing.write({'lc_id': self.lc.id, 'bl_number': 'BL-5521'})
        self.assertFalse(self.po1.mt_lc_id)
        packing.action_validate_delivery()
        prefix = '%sA' % self.po1.name
        self.assertEqual(packing.state, 'done')
        self.assertEqual(self.po1.mt_lc_id, self.lc)
        lots = self.env['stock.lot'].search([('mt_lc_id', '=', self.lc.id)])
        self.assertEqual(sorted(lots.mapped('name')), ['%s.01' % prefix, '%s.02' % prefix, '%s.03' % prefix])
        self.assertEqual(set(lots.mapped('mt_shipment_id')), {packing.shipment_id})
        # every coil knows its order and list, so the stock groups by them
        self.assertEqual((lots.mt_purchase_id, lots.mt_packing_id), (self.po1, packing))
        groups = self.env['stock.quant']._read_group(
            [('lot_id', 'in', lots.ids), ('location_id.usage', '=', 'internal')],
            ['mt_purchase_id', 'mt_packing_id', 'mt_shipment_id', 'mt_lc_id'], ['quantity:sum'])
        self.assertEqual(groups, [(self.po1, packing, packing.shipment_id, self.lc, 6600.0)])
        report = self.env['metal.stock.count.report']._read_group(
            [('lot_id', 'in', lots.ids)], ['packing_id', 'purchase_id'], ['weight_qty:sum'])
        self.assertEqual(report, [(packing, self.po1, 6600.0)])
        # a shipment was made for the LC, with the B/L and one line per order line
        self.assertEqual((packing.shipment_id.lc_id, packing.shipment_id.bl_number), (self.lc, 'BL-5521'))
        self.assertEqual(sorted(packing.shipment_id.line_ids.mapped('qty')), [600.0, 6000.0])
        self.assertEqual(packing.shipment_id.state, 'received')  # the delivery moves the shipment on by itself
        # 6,000 of 10,000 kg came: the rest waits on a backorder receipt for the next shipment
        receipt = self.po1.picking_ids.filtered(lambda p: p.state == 'done')
        self.assertEqual(sum(receipt.move_ids.filtered(lambda m: m.product_id == self.coil).mapped('quantity')), 6000.0)
        backorder = self.po1.picking_ids - receipt
        self.assertEqual(backorder.move_ids.product_uom_qty, 4000.0)

    def test_the_next_shipment_of_the_order_comes_under_its_own_lc(self):
        """The first shipment came under one LC; the rest of the order comes under a NEW one (client 2026-10-06)."""
        first = self._wizard(self.po1, {self.po1.order_line[0]: 6000.0})
        self._coils(first, first.goods_ids, [6000.0])
        first.lc_id = self.lc
        first.action_validate_delivery()
        second = self._wizard(self.po1, {self.po1.order_line[0]: 4000.0})
        self.assertEqual(second.name, '%sB' % self.po1.name)
        self._coils(second, second.goods_ids, [4000.0])
        second.lc_id = self.lc2
        second.action_validate_delivery()
        self.assertEqual(second.state, 'done')
        self.assertEqual(second.line_ids.label_no, '%sB.01' % self.po1.name)
        # each coil carries the LC of its own shipment
        self.assertEqual(first.line_ids.lot_id.mt_lc_id, self.lc)
        self.assertEqual(second.line_ids.lot_id.mt_lc_id, self.lc2)
        self.assertEqual(self.po1.mt_lc_ids, self.lc | self.lc2)
        # each LC counts only what came under it
        (self.lc | self.lc2).invalidate_recordset()
        self.assertEqual((self.lc.purchased_qty, self.lc2.purchased_qty), (6000.0, 4000.0))
        self.assertEqual((self.lc.purchase_count, self.lc2.purchase_count), (1, 1))
        self.assertEqual((self.lc.shipment_count, self.lc2.shipment_count), (1, 1))
        self.assertEqual(self.lc.receipt_count + self.lc2.receipt_count, 2)
        self.assertEqual(self.lc2._mt_receipts(), second.shipment_id.picking_ids)

    def test_the_next_shipment_can_also_go_under_the_old_lc(self):
        first = self._wizard(self.po1, {self.po1.order_line[0]: 6000.0})
        self._coils(first, first.goods_ids, [6000.0])
        first.lc_id = self.lc
        first.action_validate_delivery()
        second = self._wizard(self.po1, {self.po1.order_line[0]: 4000.0})
        self._coils(second, second.goods_ids, [4000.0])
        second.lc_id = self.lc
        second.action_validate_delivery()
        self.assertEqual(set((first | second).line_ids.lot_id.mt_lc_id.ids), {self.lc.id})
        self.lc.invalidate_recordset()
        self.assertEqual(self.lc.purchased_qty, 10000.0)

    def test_the_goods_have_a_readable_name_and_can_be_searched(self):
        packing = self._wizard(self.po1, {self.po1.order_line[0]: 6000.0})
        goods = packing.goods_ids
        self.assertEqual(goods.display_name, '%s · %s' % (self.po1.name, self.coil.display_name))
        Goods = self.env['metal.packing.list.goods']
        self.assertIn(goods, Goods.name_search_records('SS Mother', limit=10) if hasattr(Goods, 'name_search_records')
                      else Goods.browse([r[0] for r in Goods.name_search('SS Mother')]))
        self.assertIn(goods.id, [r[0] for r in Goods.name_search(self.po1.name)])

    def test_the_order_says_coil_or_crate_and_the_list_follows(self):
        """A product with only a Mother Coil form can still be bought by the crate: the purchase line says so."""
        line = self.po1.order_line[0]
        self.assertEqual(line.mt_count_uom_id, self.uom_mother)
        self.assertIn(self.uom_crate, line.mt_allowed_count_uom_ids)
        crate_order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'order_line': [Command.create({
                'product_id': self.coil.id, 'product_qty': 600.0, 'price_unit': 300.0,
                'mt_count_uom_id': self.uom_crate.id, 'tax_ids': [Command.clear()]})]})
        crate_order.button_confirm()
        packing = self._wizard(crate_order)
        rows = self._coils(packing, packing.goods_ids, [300.0, 300.0])
        self.assertEqual(rows.mapped('item_ref'), ['Crate 1', 'Crate 2'])
        self.assertEqual(rows.mapped('pieces'), [12, 12])
        packing.lc_id = self.lc
        packing.action_validate_delivery()
        self.assertEqual(packing.line_ids.move_line_id.mt_count_uom_id, self.uom_crate)

    def test_the_coils_are_numbered_one_two_three(self):
        packing = self._wizard(self.po1, {self.po1.order_line[0]: 6000.0})
        rows = self._coils(packing, packing.goods_ids, [2000.0, 2000.0, 2000.0])
        self.assertEqual(rows.mapped('number'), [1, 2, 3])
        self.assertIn('0 of 3 coils and crates received', packing.progress_text)

    def test_a_list_is_partly_received_until_what_was_sent_is_weighed(self):
        packing = self._wizard(self.po1, {self.po1.order_line[0]: 6000.0})
        packing.lc_id = self.lc
        self._coils(packing, packing.goods_ids, [3010.0])
        packing.action_validate_delivery()
        self.assertEqual(packing.state, 'partial')  # 3,010 of 6,000 kg
        self.assertIn('3,010 of 6,000 kg', packing.progress_text)
        self.assertEqual(packing.shipment_id.state, 'arrived')
        self._coils(packing, packing.goods_ids, [2990.0])
        packing.action_validate_delivery()
        self.assertEqual((packing.state, packing.shipment_id.state), ('done', 'received'))
        # a short of 2% still counts as received
        second = self._wizard(self.po2, {self.po2.order_line: 6000.0})
        second.lc_id = self.lc
        self._coils(second, second.goods_ids, [5900.0])
        second.action_validate_delivery()
        self.assertEqual(second.state, 'done')

    def test_a_cancelled_list_frees_its_goods(self):
        packing = self._wizard(self.po2)
        self.assertEqual(packing.goods_ids.sent_qty, 6000.0)
        packing.active = False
        wizard = self.env['metal.shipping.wizard'].with_context(
            active_model='purchase.order', active_ids=self.po2.ids).create({})
        self.assertEqual(wizard.line_ids.qty, 6000.0)
        self.assertEqual(self._wizard(self.po2).name, '%sA' % self.po2.name)

    def test_the_order_counts_its_shipping_lists(self):
        self._wizard(self.po1, {self.po1.order_line[0]: 6000.0})
        self._wizard(self.po1)
        self.po1.invalidate_recordset()
        self.assertEqual(self.po1.mt_packing_count, 2)
        action = self.po1.action_mt_view_packing_lists()
        self.assertEqual(len(self.env['metal.packing.list'].search(action['domain'])), 2)

    def test_the_form_gives_the_label_while_the_coil_is_typed(self):
        packing = self._wizard(self.po1, {self.po1.order_line[0]: 6000.0})
        with Form(packing) as form:
            for number, weight in ((1, 3010.0), (2, 2990.0)):
                with form.line_ids.new() as line:
                    line.goods_id = packing.goods_ids
                    self.assertEqual(line.label_no, '%sA.%02d' % (self.po1.name, number))
                    line.net_weight = weight
        self.assertEqual(packing.line_ids.mapped('label_no'), ['%sA.01' % self.po1.name, '%sA.02' % self.po1.name])


@tagged('post_install', '-at_install')
class TestShippingListPayments(MetalTradeCommon):
    """The vendor bill is paid by the LC and by TT, each at its own rate; together they are the cost (client 2026-10-05)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.eur = cls.env.ref('base.EUR')
        if cls.eur == cls.company.currency_id:
            cls.eur = cls.env.ref('base.GBP')
        cls.eur.active = True
        cls.env['res.currency.rate'].create({
            'currency_id': cls.eur.id, 'name': '2026-01-01', 'rate': 0.8, 'company_id': cls.company.id})
        cls.coil = cls._product('SS Mother Coil (pay)', [(cls.uom_mother, 0.0)], cost=300.0, price=330.0)
        cls.coil.lot_valuated = True  # the cost stays on the coils of the delivery, not on the whole product
        cls.lc = cls.env['metal.lc'].create({
            'name': 'LC-PAY-001', 'partner_id': cls.vendor.id, 'currency_id': cls.company.currency_id.id,
            'amount': 9000000.0})
        cls.lc.action_open()

    def _received(self):
        """A shipping list of 10,000 kg at 300 in a foreign currency, delivered under the LC."""
        order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'currency_id': self.eur.id, 'date_order': '2026-06-01 10:00:00',
            'order_line': [Command.create({'product_id': self.coil.id, 'product_qty': 10000.0, 'price_unit': 300.0,
                                           'tax_ids': [Command.clear()]})]})  # a foreign invoice has no tax
        order.button_confirm()
        wizard = self.env['metal.shipping.wizard'].with_context(
            active_model='purchase.order', active_ids=order.ids).create({})
        packing = self.env['metal.packing.list'].browse(wizard.action_create()['res_id'])
        self.env['metal.packing.list.line'].create([
            {'packing_id': packing.id, 'goods_id': packing.goods_ids.id, 'net_weight': 5000.0} for _ in range(2)])
        packing.lc_id = self.lc
        packing.action_validate_delivery()
        return packing

    def _billed(self):
        packing = self._received()
        packing.invoice_no = 'INV-T038A-7K'
        packing.action_create_bill()
        packing.bill_id.action_post()
        return packing

    def _pay(self, packing, kind, amount_fc, rate=None):
        """Register a payment on the bill the way the user does: LC or TT, and the rate."""
        wizard = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=packing.bill_id.ids).create({
                'amount': amount_fc, 'mt_payment_kind': kind})
        if rate is not None:
            wizard.mt_rate = rate
        payments = wizard._create_payments()
        packing.invalidate_recordset()
        return payments

    def test_the_bill_opens_its_shipping_list_and_its_lc(self):
        packing = self._received()
        packing.action_create_bill()
        bill = packing.bill_id
        self.assertEqual(bill.mt_lc_link_id, self.lc)
        self.assertEqual(bill.action_mt_open_packing_list()['res_id'], packing.id)
        self.assertEqual(bill.action_mt_open_lc()['res_id'], self.lc.id)
        view = self.env['account.move'].get_view(self.env.ref('account.view_move_form').id)['arch']
        self.assertIn('action_mt_open_packing_list', view)
        self.assertIn('action_mt_open_lc', view)

    def test_the_shipping_list_and_the_lc_print_like_the_suppliers_documents(self):
        packing = self._billed()
        packing.line_ids[0].container = 'FCIU1234567'
        packing.line_ids[1].container = 'FCIU7654321'
        self._pay(packing, 'lc', 1170000.0)
        def text_of(report, ids):
            html = self.env['ir.actions.report']._render_qweb_html(report, ids)[0].decode()
            return ' '.join(re.sub(r'<[^>]+>', ' ', html).split())

        invoice = text_of('dotbd_metal_trade.action_report_metal_commercial_invoice', packing.ids)
        for text in ('COMMERCIAL INVOICE', packing.name, '10.000', '300,000.00', 'TOTAL 2FCL', 'LC PAYMENT', 'TT BALANCE'):
            self.assertIn(text, invoice)
        packing_list = text_of('dotbd_metal_trade.action_report_metal_packing_list', packing.ids)
        for text in ('PACKING LIST', 'CONTAINER 1 NO.: FCIU1234567', 'CONTAINER 2', 'TOTAL 2FCL', '10,000.00',
                     packing.line_ids[0].label_no):
            self.assertIn(text, packing_list)
        tracking = text_of('dotbd_metal_trade.action_report_metal_lc_tracking', self.lc.ids)
        for text in ('ORDER TRACKING', packing.name, 'TOTAL SHIPPED', '2FCL'):
            self.assertIn(text, tracking)
        for text in ('TT PAID', 'TOTAL PAID', 'N.W/KG: 10,000.00'):
            self.assertIn(text, invoice)
        self.assertIn('TOTAL PAID', packing_list)
        sheet = text_of('dotbd_metal_trade.action_report_metal_shipment_cost_sheet', packing.shipment_id.ids)
        for text in ('SHIPMENT COST SHEET', packing.shipment_id.name, 'COSTS OF THIS SHIPMENT', 'COST PER KG'):
            self.assertIn(text, sheet)
        labels = text_of('dotbd_metal_trade.action_report_metal_coil_labels', packing.line_ids.ids)
        for text in (packing.line_ids[0].label_no, 'LC-PAY-001', packing.name, packing.shipment_id.name,
                     'On Hand (kg)', 'Cost / kg', self.vendor.name):
            self.assertIn(text, labels)
        self.assertIn(self.vendor.name, packing.line_ids[0]._mt_label_data()['qr'])
        html = self.env['ir.actions.report']._render_qweb_html(
            'dotbd_metal_trade.action_report_metal_coil_labels', packing.line_ids.ids)[0].decode()
        self.assertEqual(html.count('<img'), 4)  # a QR code and a barcode on each of the two stickers
        for record in (packing, packing.shipment_id, self.lc):
            action = record.with_context(discard_logo_check=True).action_mt_print_labels()
            self.assertEqual(action['context']['active_ids'], packing.line_ids.ids)
        action = self.lc.with_context(discard_logo_check=True).action_mt_print_packing_lists()
        self.assertEqual((action['report_name'], action['context']['active_ids']),
                         ('dotbd_metal_trade.report_metal_packing_list', packing.ids))
        form = self.env['metal.packing.list'].get_view(view_type='form')['arch']
        self.assertIn(str(self.env.ref('dotbd_metal_trade.action_report_metal_packing_list').id), form)

    def test_the_lc_the_shipment_and_the_list_open_everything_linked_to_their_coils(self):
        packing = self._billed()
        shipment = packing.shipment_id
        self.assertEqual(shipment.state, 'received')
        for record in (packing, shipment, self.lc):
            self.assertEqual((record.mt_link_product_count, record.mt_link_purchase_count, record.mt_link_lc_count,
                              record.mt_link_shipment_count, record.mt_link_packing_count, record.mt_link_bill_count),
                             (1, 1, 1, 1, 1, 1), record._name)
            self.assertEqual(record.mt_link_move_count, 2, record._name)  # the two coils received
            self.assertEqual(record.mt_link_valuation_count, 1, record._name)
            for method in ('action_mt_link_products', 'action_mt_link_stock', 'action_mt_link_moves',
                           'action_mt_link_valuation', 'action_mt_link_cost_history', 'action_mt_link_sales',
                           'action_mt_link_purchases', 'action_mt_link_bills', 'action_mt_link_landed',
                           'action_mt_link_lcs', 'action_mt_link_shipments', 'action_mt_link_packings'):
                action = getattr(record, method)()
                self.assertTrue(action.get('res_model'), '%s %s' % (record._name, method))
        stock = shipment.action_mt_link_stock()
        self.assertEqual(self.env['stock.quant'].search(stock['domain']).filtered(
            lambda q: q.location_id.usage == 'internal').mapped('quantity'), [5000.0, 5000.0])
        # the charges of the shipment become one bill per supplier
        cost_type = self.env['metal.lc.cost.type'].search([('capitalize', '=', True)], limit=1)
        agent = self.env['res.partner'].create({'name': 'Port Agent'})
        self.env['metal.lc.cost.line'].create([{
            'lc_id': self.lc.id, 'shipment_id': shipment.id, 'cost_type_id': cost_type.id,
            'partner_id': agent.id if amount == 30000.0 else False,  # Paid To typed on the first line only
            'currency_id': self.company.currency_id.id, 'amount_fc': amount} for amount in (30000.0, 2000.0, 1000.0)])
        shipment.action_mt_bill_costs()
        self.assertEqual(shipment.cost_line_ids.filtered(lambda l: l.amount_fc > 0).partner_id, agent)
        self.assertEqual(len(shipment.cost_line_ids.bill_id), 1)
        self.assertEqual(shipment.cost_line_ids.bill_id.amount_total, 33000.0)
        self.assertEqual(shipment.mt_link_bill_count, 2)
        # with no Paid To at all, the message names the charges
        charge = self.env['metal.lc.cost.line'].create({
            'lc_id': self.lc.id, 'shipment_id': shipment.id, 'cost_type_id': cost_type.id,
            'currency_id': self.company.currency_id.id, 'amount_fc': 750.0})
        with self.assertRaisesRegex(UserError, 'Missing on: .*750'):
            shipment.action_mt_bill_costs()
        self.assertFalse(charge.bill_id)

    def test_a_charge_of_the_lc_goes_into_the_coils_of_the_lc_when_all_goods_are_in(self):
        packing = self._received()
        lots = packing.line_ids.lot_id
        before = sum(lots.mapped('total_value'))
        commission = self.env.ref('dotbd_metal_trade.cost_type_bank_charge')
        charge = self.env['metal.lc.cost.line'].create({
            'lc_id': self.lc.id, 'cost_type_id': commission.id, 'capitalize': True,
            'currency_id': self.company.currency_id.id, 'amount_fc': 20000.0})
        charge.action_confirm()
        self.assertFalse(charge.landed_cost_id)  # the LC still waits for its goods
        self.lc.action_received()
        self.assertEqual(charge.state, 'capitalized')
        lots.invalidate_recordset()
        self.assertAlmostEqual(sum(lots.mapped('total_value')) - before, 20000.0, places=2)
        # a charge kept as an expense never touches the goods
        expense = self.env['metal.lc.cost.line'].create({
            'lc_id': self.lc.id, 'cost_type_id': commission.id, 'capitalize': False,
            'currency_id': self.company.currency_id.id, 'amount_fc': 500.0})
        expense.action_confirm()
        with self.assertRaises(UserError):
            self.lc.action_mt_land_lc_charges()

    def test_the_tt_paid_on_the_bills_shows_on_the_lc_as_paid_outside_the_lc(self):
        packing = self._billed()  # invoice 3,000,000 in the foreign currency
        self._pay(packing, 'lc', 1000000.0)
        self._pay(packing, 'tt', 500000.0, rate=1.30)
        self.lc.invalidate_recordset()
        self.assertEqual(self.lc.mt_tt_payment_ids.mt_payment_kind, 'tt')
        # in the bill's own currency, so balance, paid and due add up
        self.assertEqual(self.lc.mt_tt_currency_id, self.eur)
        self.assertEqual((self.lc.mt_tt_balance, self.lc.mt_tt_paid, self.lc.mt_tt_due),
                         (2000000.0, 500000.0, 1500000.0))
        self.assertAlmostEqual(self.lc.mt_tt_paid_company, 650000.0, places=2)
        self.assertAlmostEqual(self.lc.mt_tt_rate, 1.30, places=4)
        # an LC user without accounting sees the totals, not the payments
        clerk = self.env['res.users'].create({
            'name': 'LC clerk', 'login': 'lc_clerk_tt', 'company_id': self.company.id,
            'company_ids': [Command.link(self.company.id)],
            'group_ids': [Command.link(self.env.ref('base.group_user').id),
                          Command.link(self.env.ref('dotbd_metal_trade.group_lc_user').id)]})
        self.assertFalse(clerk.has_group('account.group_account_invoice'))
        lc = self.lc.with_user(clerk)
        self.assertAlmostEqual(lc.mt_tt_paid_company, 650000.0, places=2)
        lc.get_view(view_type='form')

    def test_the_list_the_shipment_the_lc_the_order_and_the_bill_point_to_each_other(self):
        order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'currency_id': self.eur.id, 'date_order': '2026-06-01 10:00:00',
            'order_line': [Command.create({'product_id': self.coil.id, 'product_qty': 10000.0, 'price_unit': 300.0,
                                           'tax_ids': [Command.clear()]})]})
        order.button_confirm()
        wizard = self.env['metal.shipping.wizard'].with_context(
            active_model='purchase.order', active_ids=order.ids).create({})
        packing = self.env['metal.packing.list'].browse(wizard.action_create()['res_id'])
        packing.write({'lc_id': self.lc.id, 'invoice_no': 'CI-777', 'invoice_date': '2026-06-10',
                       'bl_number': 'BL-9'})
        self.env['metal.packing.list.line'].create({
            'packing_id': packing.id, 'goods_id': packing.goods_ids.id, 'net_weight': 5000.0, 'container': 'FCIU1'})
        packing.action_validate_delivery()  # half of it: the shipment starts
        shipment = packing.shipment_id
        self.assertEqual(shipment.packing_ids, packing)
        self.assertEqual((shipment.supplier_invoice_ref, shipment.bl_number, shipment.container_ref),
                         ('CI-777', 'BL-9', 'FCIU1'))
        self.assertAlmostEqual(shipment.amount, self.eur._convert(3000000.0, self.lc.currency_id, self.company,
                                                                  packing.invoice_date), places=2)
        self.assertEqual(shipment.line_ids.qty, 5000.0)
        # the rest of the coils arrive later on the same list: the shipment follows
        self.env['metal.packing.list.line'].create({
            'packing_id': packing.id, 'goods_id': packing.goods_ids.id, 'net_weight': 5000.0, 'container': 'FCIU2'})
        packing.action_validate_delivery()
        self.assertEqual(shipment.line_ids.qty, 10000.0)
        self.assertEqual(shipment.container_ref, 'FCIU1, FCIU2')
        self.assertEqual(shipment.state, 'received')
        # the order opens its LC and shipment; the bill opens its list, shipment, LC and order
        self.assertEqual((order.mt_lc_count, order.mt_shipment_count), (1, 1))
        self.assertEqual(order.action_mt_view_lcs()['res_id'], self.lc.id)
        self.assertEqual(order.action_mt_view_shipments()['res_id'], shipment.id)
        packing.action_create_bill()
        bill = packing.bill_id
        self.assertEqual((bill.mt_shipment_link_id, bill.mt_lc_link_id), (shipment, self.lc))
        self.assertEqual(bill.action_mt_open_shipment()['res_id'], shipment.id)
        self.assertEqual(bill.invoice_line_ids.purchase_line_id.order_id, order)
        self.assertIn(bill, order.invoice_ids)

    def test_the_bill_and_the_list_share_the_invoice_and_the_lc_follows_its_goods(self):
        self.assertEqual(self.lc.state, 'open')
        packing = self._received()
        self.assertEqual(self.lc.state, 'shipped')  # its first goods are in
        packing.action_create_bill()
        packing.bill_id.write({'ref': 'CI-2026-55', 'invoice_date': '2026-06-20'})
        self.assertEqual((packing.invoice_no, str(packing.invoice_date)), ('CI-2026-55', '2026-06-20'))
        self.assertEqual(packing.shipment_id.supplier_invoice_ref, 'CI-2026-55')
        # an LC of another beneficiary does not pay this supplier
        other = self.env['metal.lc'].create({
            'name': 'LC-OTHER', 'partner_id': self.env['res.partner'].create({'name': 'Other Mill'}).id,
            'currency_id': self.company.currency_id.id, 'amount': 1000.0})
        with self.assertRaises(ValidationError):
            packing.lc_id = other

    def test_the_cost_of_a_product_on_a_date_is_shown_coil_by_coil(self):
        packing = self._billed()
        self._pay(packing, 'lc', 3000000.0, rate=1.25)  # paid in full: the cost goes into the coils
        lots = packing.line_ids.lot_id
        history = self.env['metal.cost.history'].create({'product_tmpl_id': self.coil.product_tmpl_id.id})
        self.assertEqual(set(history.line_ids.lot_id.ids), set(lots.ids))
        line = history.line_ids[0]
        self.assertEqual((line.lc_id, line.purchase_id, line.shipment_id, line.packing_id),
                         (self.lc, packing.goods_ids.purchase_id, packing.shipment_id, packing))
        self.assertAlmostEqual(history.total_qty, 10000.0)
        self.assertAlmostEqual(history.total_value, sum(lots.mapped('total_value')), places=2)
        self.assertAlmostEqual(history.avg_cost, 375.0, places=2)  # 3,000,000 at 1.25 over 10,000 kg
        # the day before the goods came, there was nothing
        history.date = fields.Date.subtract(fields.Date.context_today(history), days=1)
        history.action_refresh()
        self.assertFalse(history.line_ids)
        grouped = history.action_group_lines()
        self.assertEqual(grouped['res_model'], 'metal.cost.history.line')
        action = self.coil.product_tmpl_id.action_mt_cost_history()
        self.assertEqual(action['res_model'], 'metal.cost.history')

    def test_the_sold_coils_show_cost_sales_and_margin_per_lc_order_list_and_shipment(self):
        packing = self._billed()
        self._pay(packing, 'lc', 3000000.0, rate=1.25)  # cost 375 a kg
        coil = packing.line_ids.lot_id[:1]
        order = self._sale([(self.coil, 5000.0, 0, 420.0)])
        order.order_line.mt_lot_ids = coil  # this coil goes out
        order._mt_reserve_chosen_coils()
        self._validate(order.picking_ids)
        Report = self.env['metal.lot.sales.report']
        rows = Report.search([('sale_order_id', '=', order.id)])
        self.assertEqual(rows.lot_id, coil)
        self.assertEqual((rows.lc_id, rows.purchase_id, rows.packing_id, rows.shipment_id, rows.partner_id),
                         (self.lc, packing.goods_ids.purchase_id, packing, packing.shipment_id, self.customer))
        self.assertAlmostEqual(rows.qty, 5000.0)
        self.assertAlmostEqual(rows.cost, 5000.0 * 375.0, places=0)
        self.assertAlmostEqual(rows.revenue, 5000.0 * 420.0, places=0)
        self.assertAlmostEqual(rows.margin, 5000.0 * 45.0, places=0)
        # the LC, the shipment, the list and the order open them
        for record in (self.lc, packing.shipment_id, packing):
            record.invalidate_recordset()
            self.assertAlmostEqual(record.mt_link_sold_kg, 5000.0)
            action = record.action_mt_link_sold()
            self.assertEqual(Report.search(action['domain']), rows)
        purchase = packing.goods_ids.purchase_id
        self.assertAlmostEqual(purchase.mt_sold_kg, 5000.0)
        self.assertEqual(Report.search(purchase.action_mt_view_sold()['domain']), rows)
        # the PDF, grouped by LC
        html = self.env['ir.actions.report']._render_qweb_html(
            'dotbd_metal_trade.action_report_metal_lot_sales', rows.ids)[0].decode()
        text = ' '.join(re.sub(r'<[^>]+>', ' ', html).split())
        for word in ('SALES PER PRODUCT AND LOT', 'LETTER OF CREDIT: LC-PAY-001', coil.name, 'SUBTOTAL LC-PAY-001', 'MARGIN'):
            self.assertIn(word, text)
        self.assertEqual(self.lc.with_context(discard_logo_check=True).action_mt_print_sold()['context']['active_ids'],
                         rows.ids)
        # the order and the delivery say where the coil came from, and administrators open it from there
        note = order.picking_ids.message_ids.filtered(lambda m: 'Products delivered' in (m.body or ''))[:1].body or ''
        for word in (coil.name, 'LC-PAY-001', purchase.name, packing.name, packing.shipment_id.name):
            self.assertIn(word, note)
        # product first, then the lot
        self.assertLess(note.index('Product'), note.index('Lot'))
        self.assertLess(note.index(self.coil.display_name), note.index(coil.name))
        self.assertTrue(order.message_ids.filtered(lambda m: 'Products delivered' in (m.body or '')))
        for document in (order, order.picking_ids):
            document.invalidate_recordset()
            self.assertEqual((document.mt_origin_lot_count, document.mt_origin_lc_count, document.mt_origin_shipment_count,
                              document.mt_origin_packing_count, document.mt_origin_purchase_count), (1, 1, 1, 1, 1))
            self.assertEqual(document.action_mt_origin_lcs()['res_id'], self.lc.id)
            self.assertEqual(document.action_mt_origin_packings()['res_id'], packing.id)
        form = self.env['sale.order'].get_view(self.env.ref('sale.view_order_form').id)['arch']
        self.assertIn('action_mt_origin_lcs', form)
        # the dashboard counts it and opens it
        sold = {o['target']: o for o in self.env['metal.dashboard'].get_data({})['ops']['sold']}
        row = next(r for r in sold['sold_lc']['rows'] if r['id'] == self.lc.id)
        self.assertAlmostEqual(row['margin'], 5000.0 * 45.0, places=0)
        action = self.env['metal.dashboard'].open_operation('sold_lc', {}, self.lc.id)
        self.assertEqual(Report.search(action['domain']), rows)

    def test_the_bill_follows_the_goods_sent_and_not_the_receipt(self):
        packing = self._received()
        packing.invoice_no = 'INV-1'
        action = packing.action_create_bill()
        bill = packing.bill_ids
        self.assertEqual((action['res_id'], bill.move_type, bill.currency_id, bill.ref, bill.mt_packing_id),
                         (bill.id, 'in_invoice', self.eur, 'INV-1', packing))
        self.assertEqual((bill.invoice_line_ids.quantity, bill.invoice_line_ids.price_unit,
                          bill.invoice_line_ids.purchase_line_id), (10000.0, 300.0, packing.goods_ids.purchase_line_id))
        self.assertEqual(packing.invoice_amount, 3000000.0)
        with self.assertRaises(UserError):  # one bill per list
            packing.action_create_bill()

    def test_an_lc_payment_brings_the_rate_of_the_day_and_a_tt_asks_for_its_own(self):
        packing = self._billed()
        wizard = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=packing.bill_id.ids).create({
                'amount': 1800000.0, 'mt_payment_kind': 'lc', 'payment_date': '2026-09-01'})
        self.assertTrue(wizard.mt_is_shipping_bill and wizard.mt_needs_rate)
        self.assertAlmostEqual(wizard.mt_rate, 1.25)  # 1 / 0.8, from the daily rate
        wizard.mt_payment_kind = 'tt'
        self.assertEqual(wizard.mt_rate, 0.0)
        with self.assertRaises(UserError):  # nobody typed the rate of the transfer
            wizard._create_payments()

    def test_the_invoice_is_split_between_the_lc_and_the_tt_balance(self):
        packing = self._billed()
        self._pay(packing, 'lc', 1800000.0, 1.30)
        self.assertEqual((packing.lc_paid_fc, packing.tt_balance_fc, packing.due_fc), (1800000.0, 1200000.0, 1200000.0))
        self._pay(packing, 'tt', 1200000.0, 1.20)
        self.assertEqual((packing.due_fc, packing.paid_amount), (0.0, 3780000.0))
        self.assertAlmostEqual(packing.blended_rate, 1.26)
        self.assertEqual((round(packing.lc_rate, 4), round(packing.tt_rate, 4)), (1.3, 1.2))
        self.assertAlmostEqual(packing.rate_saving, 120000.0)
        self.assertEqual(sorted(packing.payment_ids.mapped('mt_payment_kind')), ['lc', 'tt'])
        self.assertEqual(packing.bill_id.payment_state in ('paid', 'in_payment'), True)

    def test_each_payment_is_booked_at_its_own_rate(self):
        packing = self._billed()
        lc = self._pay(packing, 'lc', 1800000.0, 1.30)
        tt = self._pay(packing, 'tt', 1200000.0, 1.20)
        self.assertAlmostEqual(abs(lc.move_id.line_ids.filtered(lambda l: l.account_id == lc.outstanding_account_id).balance), 2340000.0)
        self.assertAlmostEqual(abs(tt.move_id.line_ids.filtered(lambda l: l.account_id == tt.outstanding_account_id).balance), 1440000.0)

    def test_what_was_paid_becomes_the_cost_of_the_goods(self):
        packing = self._billed()
        self._pay(packing, 'lc', 1800000.0, 1.30)
        with self.assertRaises(UserError):  # the TT balance is still due
            packing.action_put_payments_in_goods()
        self.assertFalse(packing.cost_in_goods)
        value = packing._mt_receipt_value()
        self._pay(packing, 'tt', 1200000.0, 1.20)  # the last payment: the cost goes into the coils by itself
        shipment = packing.shipment_id
        self.assertTrue(packing.cost_in_goods)
        self.assertEqual(packing.cost_line_id.state, 'capitalized')
        self.assertAlmostEqual(packing.cost_line_id.amount, 3780000.0 - value)
        self.assertAlmostEqual(shipment.receipt_value + shipment.direct_cost_total, 3780000.0)
        self.assertAlmostEqual(shipment.cost_per_kg, 378.0)
        self.assertAlmostEqual(self.coil.standard_price, 378.0)  # and the stock really carries it
        with self.assertRaises(UserError):  # only once
            packing.action_put_payments_in_goods()

    def test_a_cheaper_tt_rate_lowers_the_cost_of_the_goods(self):
        packing = self._billed()
        self._pay(packing, 'lc', 1800000.0, 1.25)
        self._pay(packing, 'tt', 1200000.0, 1.10)
        self.assertLess(packing.cost_line_id.amount, 0.0)
        self.assertAlmostEqual(packing.shipment_id.cost_per_kg, 357.0)
        self.assertAlmostEqual(self.coil.standard_price, 357.0)

    def test_the_cost_stays_on_the_coils_of_the_delivery(self):
        """Average cost, valued by lot: old stock and other deliveries keep their own cost per kg."""
        self._add_stock(self.coil, 5000.0, self.stock, lot_name='OPENING', price=300.0)
        first, second = self._billed(), self._billed()
        self._pay(first, 'lc', 1800000.0, 1.30)
        self._pay(first, 'tt', 1200000.0, 1.30)
        self._pay(second, 'lc', 1800000.0, 1.10)
        self._pay(second, 'tt', 1200000.0, 1.10)

        def per_kg(lots):
            quants = self.env['stock.quant'].search([('lot_id', 'in', lots.ids), ('location_id.usage', '=', 'internal')])
            return sorted({round(q.value / q.quantity, 2) for q in quants})
        lots = self.env['stock.lot'].search([('product_id', '=', self.coil.id)])
        self.assertEqual(per_kg(lots.filtered(lambda l: l.name == 'OPENING')), [300.0])
        self.assertEqual(per_kg(lots.filtered(lambda l: l.name.startswith(first.name[:-1]))), [390.0])  # 1.30 x 300
        self.assertEqual(per_kg(lots.filtered(lambda l: l.name.startswith(second.name[:-1]))), [330.0])  # 1.10 x 300

    def test_a_sale_takes_the_cost_of_the_coil_that_goes(self):
        self._add_stock(self.coil, 5000.0, self.stock, lot_name='OPENING', price=300.0)
        packing = self._billed()
        self._pay(packing, 'lc', 1800000.0, 1.30)
        self._pay(packing, 'tt', 1200000.0, 1.30)
        lot = self.env['stock.lot'].search([('name', '=', packing.line_ids[0].label_no)])
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.wh.out_type_id.id, 'location_id': self.stock.id,
            'location_dest_id': self.env.ref('stock.stock_location_customers').id,
            'move_ids': [Command.create({
                'product_id': self.coil.id, 'product_uom_qty': 5000.0, 'product_uom': self.kg.id,
                'location_id': self.stock.id, 'location_dest_id': self.env.ref('stock.stock_location_customers').id})]})
        picking.action_confirm()
        picking.move_ids.move_line_ids.unlink()
        self.env['stock.move.line'].create({
            'move_id': picking.move_ids.id, 'picking_id': picking.id, 'product_id': self.coil.id, 'lot_id': lot.id,
            'quantity': 5000.0, 'location_id': self.stock.id,
            'location_dest_id': self.env.ref('stock.stock_location_customers').id, 'picked': True})
        picking.with_context(skip_backorder=True, skip_sms=True).button_validate()
        self.assertEqual(picking.state, 'done')
        self.assertAlmostEqual(abs(picking.move_ids.value), 5000.0 * 390.0)  # the coil's own cost, not an average

    def test_only_the_delivered_part_of_an_order_gets_the_cost(self):
        """6,000 of 10,000 kg arrive: what was paid goes on those coils; the 4,000 still to come are untouched."""
        order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'currency_id': self.eur.id, 'date_order': '2026-06-01 10:00:00',
            'order_line': [Command.create({'product_id': self.coil.id, 'product_qty': 10000.0, 'price_unit': 300.0,
                                           'tax_ids': [Command.clear()]})]})
        order.button_confirm()
        wizard = self.env['metal.shipping.wizard'].with_context(
            active_model='purchase.order', active_ids=order.ids).create({})
        wizard.line_ids.qty = 6000.0
        packing = self.env['metal.packing.list'].browse(wizard.action_create()['res_id'])
        self.env['metal.packing.list.line'].create([
            {'packing_id': packing.id, 'goods_id': packing.goods_ids.id, 'net_weight': 3000.0} for _ in range(2)])
        packing.lc_id = self.lc
        packing.action_validate_delivery()
        packing.invoice_no = 'INV-PART'
        packing.action_create_bill()
        packing.bill_id.action_post()
        self._pay(packing, 'lc', 1000000.0, 1.30)
        self._pay(packing, 'tt', 800000.0, 1.30)
        self.assertEqual(packing.invoice_amount, 1800000.0)  # 6,000 kg x 300
        lots = self.env['stock.lot'].search([('name', 'like', packing.name)])
        quants = self.env['stock.quant'].search([('lot_id', 'in', lots.ids), ('location_id.usage', '=', 'internal')])
        self.assertEqual({round(q.value / q.quantity, 2) for q in quants}, {390.0})
        waiting = order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel')).move_ids
        self.assertEqual(waiting.product_uom_qty, 4000.0)
        self.assertEqual(waiting.value, 0.0)  # nothing has reached the stock, nothing changed

    def _lc_wizard(self, amount, shares=None):
        wizard = self.env['metal.lc.payment'].with_context(active_id=self.lc.id, active_model='metal.lc').create(
            {'amount': amount})
        if shares:
            for line in wizard.line_ids:
                line.amount = shares[line.packing_id]
        return wizard

    def test_one_lc_payment_is_shared_over_the_bills_under_the_lc(self):
        first, second = self._billed(), self._billed()  # two deliveries under one LC, EUR 3,000,000 each
        wizard = self._lc_wizard(2400000.0)
        self.assertEqual(sorted(wizard.line_ids.mapped('amount')), [1200000.0, 1200000.0])  # by what each has to pay
        self.assertAlmostEqual(wizard.rate, 1.25)  # the rate of the day
        wizard.action_pay()
        for packing in (first, second):
            packing.invalidate_recordset()
            self.assertEqual((packing.lc_paid_fc, packing.due_fc), (1200000.0, 1800000.0))
            self.assertEqual(packing.payment_ids.mapped('mt_payment_kind'), ['lc'])
            self.assertEqual(packing.payment_ids.mt_lc_id, self.lc)
            self.assertAlmostEqual(packing.paid_amount, 1500000.0)  # at the rate of the LC payment
            self.assertFalse(packing.cost_in_goods)  # the TT balance is still to pay
        self.lc.invalidate_recordset()
        self.assertEqual(self.lc.payment_count, 2)
        # each delivery pays its TT balance at its own rate: then its own coils get their cost
        self._pay(first, 'tt', 1800000.0, 1.20)
        self._pay(second, 'tt', 1800000.0, 1.10)
        self.assertTrue(first.cost_in_goods and second.cost_in_goods)

        def per_kg(packing):
            quants = self.env['stock.quant'].search([
                ('lot_id', 'in', packing.line_ids.lot_id.ids), ('location_id.usage', '=', 'internal')])
            return {round(q.value / q.quantity, 2) for q in quants}
        self.assertEqual(per_kg(first), {366.0})   # 1,500,000 + 2,160,000 over 10,000 kg
        self.assertEqual(per_kg(second), {348.0})  # 1,500,000 + 1,980,000 over 10,000 kg

    def test_the_lc_can_be_paid_in_two_parts_from_two_places_and_after_the_tt(self):
        """The LC document comes last: part from the margin, the rest from the bank, entered when it is known."""
        first, second = self._billed(), self._billed()
        self._pay(first, 'tt', 1800000.0, 1.20)  # the TT was paid long before
        self._pay(second, 'tt', 1800000.0, 1.10)
        self._lc_wizard(1200000.0).action_pay()  # first part
        for packing in (first, second):
            packing.invalidate_recordset()
            self.assertEqual(packing.due_fc, 600000.0)
            self.assertFalse(packing.cost_in_goods)  # not fully paid yet
        cash = self.env['account.journal'].create({'name': 'LC Margin Account', 'type': 'bank', 'code': 'MTLM'})
        margin = self._lc_wizard(1200000.0)  # the second part: what is still to pay is shared again
        self.assertEqual(sorted(margin.line_ids.mapped('amount')), [600000.0, 600000.0])
        margin.journal_id = cash
        margin.action_pay()
        self.assertTrue(first.cost_in_goods and second.cost_in_goods)  # the last part completes both
        self.assertEqual(len(first.payment_ids.filtered(lambda p: p.mt_payment_kind == 'lc')), 2)
        self.assertEqual(set(first.payment_ids.journal_id.ids) >= {cash.id}, True)
        self.lc.invalidate_recordset()
        self.assertEqual(self.lc.payment_count, 4)

    def test_the_shares_of_an_lc_payment_can_be_changed_but_must_add_up(self):
        first, second = self._billed(), self._billed()
        wizard = self._lc_wizard(2400000.0, {first: 600000.0, second: 1800000.0})
        wizard.action_pay()
        first.invalidate_recordset()
        second.invalidate_recordset()
        self.assertEqual((first.lc_paid_fc, second.lc_paid_fc), (600000.0, 1800000.0))

    def test_an_lc_payment_that_does_not_add_up_or_overpays_a_bill_is_refused(self):
        first, second = self._billed(), self._billed()
        wizard = self._lc_wizard(2400000.0, {first: 600000.0, second: 1700000.0})
        with self.assertRaises(UserError):  # 2,300,000 shared of 2,400,000
            wizard.action_pay()
        over = self._lc_wizard(3500000.0, {first: 3500000.0, second: 0.0})
        with self.assertRaises(UserError):  # the first bill has only 3,000,000 to pay
            over.action_pay()

    def test_an_lc_without_a_posted_bill_has_nothing_to_pay(self):
        self._received()  # delivered under the LC but no bill yet
        with self.assertRaises(UserError):
            self.env['metal.lc.payment'].with_context(active_id=self.lc.id, active_model='metal.lc').create({'amount': 1.0})

    def test_without_valuation_by_lot_the_cost_does_not_go_in_by_itself(self):
        self.coil.lot_valuated = False
        packing = self._billed()
        self._pay(packing, 'lc', 1800000.0, 1.30)
        self._pay(packing, 'tt', 1200000.0, 1.30)  # fully paid, but the whole product would change
        self.assertFalse(packing.cost_in_goods or packing.cost_line_id)
        self.assertIn('Valuation by Lot', ' '.join(packing.message_ids.mapped('body')))
        with self.assertRaises(UserError):
            packing.action_put_payments_in_goods()
        self.coil.lot_valuated = True  # once fixed, the button does it
        packing.action_put_payments_in_goods()
        self.assertTrue(packing.cost_in_goods)
        self.assertEqual(packing.cost_line_id.state, 'capitalized')

    def test_paid_before_the_delivery_the_cost_goes_in_when_the_goods_are_received(self):
        order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'currency_id': self.eur.id, 'date_order': '2026-06-01 10:00:00',
            'order_line': [Command.create({'product_id': self.coil.id, 'product_qty': 10000.0, 'price_unit': 300.0,
                                           'tax_ids': [Command.clear()]})]})
        order.button_confirm()
        wizard = self.env['metal.shipping.wizard'].with_context(
            active_model='purchase.order', active_ids=order.ids).create({})
        packing = self.env['metal.packing.list'].browse(wizard.action_create()['res_id'])
        packing.action_create_bill()
        packing.bill_id.action_post()
        self._pay(packing, 'lc', 1800000.0, 1.30)
        self._pay(packing, 'tt', 1200000.0, 1.20)
        self.assertEqual(packing.due_fc, 0.0)
        self.assertFalse(packing.cost_in_goods)  # nothing received yet
        self.env['metal.packing.list.line'].create([
            {'packing_id': packing.id, 'goods_id': packing.goods_ids.id, 'net_weight': 5000.0} for _ in range(2)])
        packing.lc_id = self.lc
        packing.action_validate_delivery()  # now received: paid 3,780,000 is the cost
        self.assertTrue(packing.cost_in_goods)
        self.assertAlmostEqual(self.coil.standard_price, 378.0)

    def test_the_cost_waits_until_what_was_sent_is_weighed(self):
        """200 of 10,000 kg arrived and the whole invoice is paid: the cost must not land on those few coils."""
        order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'currency_id': self.eur.id, 'date_order': '2026-06-01 10:00:00',
            'order_line': [Command.create({'product_id': self.coil.id, 'product_qty': 10000.0, 'price_unit': 300.0,
                                           'tax_ids': [Command.clear()]})]})
        order.button_confirm()
        wizard = self.env['metal.shipping.wizard'].with_context(
            active_model='purchase.order', active_ids=order.ids).create({})
        packing = self.env['metal.packing.list'].browse(wizard.action_create()['res_id'])
        self.env['metal.packing.list.line'].create([
            {'packing_id': packing.id, 'goods_id': packing.goods_ids.id, 'net_weight': 100.0} for _ in range(2)])
        packing.lc_id = self.lc
        packing.action_validate_delivery()
        self.assertEqual(packing.state, 'partial')
        packing.action_create_bill()
        packing.bill_id.action_post()
        self._pay(packing, 'lc', 1800000.0, 1.30)
        self._pay(packing, 'tt', 1200000.0, 1.20)
        self.assertEqual(packing.due_fc, 0.0)
        self.assertFalse(packing.cost_in_goods)  # waits for the rest of the coils
        self.env['metal.packing.list.line'].create([
            {'packing_id': packing.id, 'goods_id': packing.goods_ids.id, 'net_weight': 4900.0} for _ in range(2)])
        packing.action_validate_delivery()
        self.assertEqual(packing.state, 'done')
        self.assertTrue(packing.cost_in_goods)
        self.assertAlmostEqual(self.coil.standard_price, 378.0)

    def test_paid_by_belongs_to_the_bills_of_shipping_lists_only(self):
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': self.vendor.id, 'currency_id': self.eur.id,
            'invoice_date': '2026-09-01',
            'invoice_line_ids': [Command.create({'name': 'A charge', 'quantity': 1.0, 'price_unit': 1000.0})]})
        bill.action_post()
        wizard = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=bill.ids).create({'amount': 1000.0})
        self.assertFalse(wizard.mt_is_shipping_bill or wizard.mt_needs_rate)
        payment = wizard._create_payments()
        self.assertFalse(payment.mt_payment_kind or payment.mt_rate)

    def test_the_payment_list_shows_a_plain_cost_and_the_real_rate(self):
        packing = self._billed()
        payment = self._pay(packing, 'lc', 1800000.0, 1.30)
        self.assertAlmostEqual(payment.mt_cost_amount, 2340000.0)
        self.assertAlmostEqual(payment.mt_effective_rate, 1.30)

    def test_nothing_to_put_in_before_the_goods_are_received(self):
        order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'order_line': [Command.create({
                'product_id': self.coil.id, 'product_qty': 100.0, 'price_unit': 300.0})]})
        order.button_confirm()
        wizard = self.env['metal.shipping.wizard'].with_context(
            active_model='purchase.order', active_ids=order.ids).create({})
        packing = self.env['metal.packing.list'].browse(wizard.action_create()['res_id'])
        with self.assertRaises(UserError):
            packing.action_put_payments_in_goods()


@tagged('post_install', '-at_install')
class TestShippingListPaymentsAutomaticValuation(TestShippingListPayments):
    """The same, with stock valued automatically in accounting: stock carries what was paid, profit is untouched."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.category.property_valuation = 'real_time'

    def _balance(self, account):
        lines = self.env['account.move.line'].search([('account_id', '=', account.id), ('parent_state', '=', 'posted')])
        return sum(lines.mapped('balance'))

    def test_the_stock_account_carries_what_was_paid_and_profit_is_untouched(self):
        valuation = self.category.property_stock_valuation_account_id
        gain = self.company.income_currency_exchange_account_id
        loss = self.company.expense_currency_exchange_account_id
        before = (self._balance(valuation), self._balance(gain) + self._balance(loss))
        packing = self._billed()
        self._pay(packing, 'lc', 1800000.0, 1.30)
        self._pay(packing, 'tt', 1200000.0, 1.20)
        self.assertAlmostEqual(self._balance(valuation) - before[0], 3780000.0, places=0)
        self.assertAlmostEqual(self._balance(gain) + self._balance(loss) - before[1], 0.0, places=0)

    def test_a_cheaper_tt_rate_takes_cost_out_of_the_stock_account_and_profit_is_untouched(self):
        valuation = self.category.property_stock_valuation_account_id
        gain = self.company.income_currency_exchange_account_id
        loss = self.company.expense_currency_exchange_account_id
        before = (self._balance(valuation), self._balance(gain) + self._balance(loss))
        packing = self._billed()
        self._pay(packing, 'lc', 1800000.0, 1.25)
        self._pay(packing, 'tt', 1200000.0, 1.10)
        self.assertAlmostEqual(self._balance(valuation) - before[0], 3570000.0, places=0)
        self.assertAlmostEqual(self._balance(gain) + self._balance(loss) - before[1], 0.0, places=0)


@tagged('post_install', '-at_install')
class TestPurchasePiAndTtAdvance(TestShippingListPayments):
    """Mother PO → the supplier's PI → TT advance against it → LCs and their shipments (client 2026-10-29): the advance
    waits with the supplier and pays the shipping lists' bills, as TT; only what each bill used counts on it."""

    def _order(self):
        order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'currency_id': self.eur.id, 'date_order': '2026-06-01 10:00:00',
            'mt_pi_number': 'PI-2026-077', 'mt_pi_date': '2026-05-28',
            'order_line': [Command.create({'product_id': self.coil.id, 'product_qty': 10000.0, 'price_unit': 300.0,
                                           'tax_ids': [Command.clear()]})]})
        order.button_confirm()
        return order

    def _advance(self, order, amount, rate=1.25):
        action = order.action_mt_pay_tt_advance()
        self.assertEqual(action['context']['default_amount'], 3000000.0)  # the PI (= order) not paid yet
        payment = self.env['account.payment'].with_context(action['context']).create({'amount': amount, 'mt_rate': rate})
        payment.action_post()
        return payment

    def _ship(self, order):
        wizard = self.env['metal.shipping.wizard'].with_context(
            active_model='purchase.order', active_ids=order.ids).create({})
        packing = self.env['metal.packing.list'].browse(wizard.action_create()['res_id'])
        self.env['metal.packing.list.line'].create([
            {'packing_id': packing.id, 'goods_id': packing.goods_ids.id, 'net_weight': 5000.0} for _ in range(2)])
        packing.lc_id = self.lc
        packing.action_validate_delivery()
        packing.invoice_no = 'INV-PI-077'
        packing.action_create_bill()
        return packing

    def test_the_tt_advance_against_the_pi_pays_the_shipping_list_bill(self):
        order = self._order()
        advance = self._advance(order, 1000000.0)
        self.assertEqual((advance.mt_purchase_id, advance.mt_payment_kind), (order, 'tt'))
        self.assertEqual((order.mt_advance_paid, order.mt_advance_left), (1000000.0, 1000000.0))
        packing = self._ship(order)
        self.assertEqual(packing.pi_numbers, 'PI-2026-077')
        packing.bill_id.action_post()  # the advance is used on the bill by itself
        packing.invalidate_recordset()
        order.invalidate_recordset()
        self.assertEqual((packing.tt_paid_fc, packing.due_fc), (1000000.0, 2000000.0))
        self.assertAlmostEqual(packing.tt_rate, 1.25)
        self.assertEqual((order.mt_advance_used, order.mt_advance_left), (1000000.0, 0.0))
        self.assertIn('TT advance', packing.bill_id.message_ids[0].body)
        self.assertAlmostEqual(self.lc.mt_tt_paid, 1000000.0)

    def test_an_advance_paid_after_the_bill_pays_it_and_the_rest_waits(self):
        order = self._order()
        packing = self._ship(order)
        packing.bill_id.action_post()
        self._advance(order, 3500000.0)  # more than this bill: the rest waits for the next shipment
        packing.invalidate_recordset()
        order.invalidate_recordset()
        self.assertEqual(packing.tt_paid_fc, 3000000.0)  # not the whole 3.5 million
        self.assertEqual(packing.bill_id.payment_state in ('paid', 'in_payment'), True)
        self.assertEqual((order.mt_advance_used, order.mt_advance_left), (3000000.0, 500000.0))
