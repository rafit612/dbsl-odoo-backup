import re

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestSameProductForms(MetalTradeCommon):
    """QTY-07: one product stocked as mother coil, coils, pieces and loose kg at the same time."""

    def test_cut_sell_coils_and_pieces_of_one_product(self):
        lot = self._add_stock(self.alu, 2000.0, self.stock, count=2, lot_name='LC-X', uom=self.uom_mother)
        process = self.env['metal.process.order'].create({
            'warehouse_id': self.wh.id, 'product_id': self.alu.id, 'lot_id': lot.id, 'wastage_qty': 10.0,
            'output_ids': [
                Command.create({'product_id': self.alu.id, 'count_uom_id': self.uom_coil.id, 'count_qty': 8, 'weight_qty': 660.0}),
                Command.create({'product_id': self.alu.id, 'count_uom_id': self.uom_piece.id, 'count_qty': 50, 'weight_qty': 250.0}),
            ],
        })
        self.assertEqual(process.count_uom_id, self.uom_mother)
        self.assertEqual(process.available_count, 2)
        process.action_process()
        self.assertAlmostEqual(self.alu.qty_available, 1990.0)
        self.assertEqual(process.output_ids.lot_id, lot, "same product and lot: the outputs stay in the input lot")

        stock = self._form_report(self.alu, self.wh)
        self.assertEqual((stock[self.uom_mother]['on_hand_count'], stock[self.uom_mother]['on_hand_weight']), (2, 1080.0))
        self.assertEqual((stock[self.uom_coil]['on_hand_count'], stock[self.uom_coil]['on_hand_weight']), (8, 660.0))
        self.assertEqual((stock[self.uom_piece]['on_hand_count'], stock[self.uom_piece]['on_hand_weight']), (50, 250.0))
        self.assertEqual(self.alu.mt_stock_on_hand_text, '8 Coil · 2 Mother Coil · 50 Piece')
        self.assertEqual(self.alu.mt_loose_weight, 0.0)

        # one order, same product, sold as coils and as pieces
        order = self._sale([(self.alu, 330.0, 4, 330.0, self.uom_coil), (self.alu, 100.0, 20, 340.0, self.uom_piece)])
        delivery = order.picking_ids
        self.assertEqual(len(delivery.move_ids), 2, "coil and piece lines are not merged")
        self.assertEqual(set(delivery.move_ids.mapped('mt_count_uom_id').ids), {self.uom_coil.id, self.uom_piece.id})
        delivery.action_assign()
        stock = self._form_report(self.alu, self.wh)
        self.assertEqual((stock[self.uom_coil]['outgoing_count'], stock[self.uom_coil]['reserved_count'],
                          stock[self.uom_coil]['free_count'], stock[self.uom_coil]['forecast_count']), (4, 4, 4, 4))
        self.assertEqual((stock[self.uom_piece]['outgoing_count'], stock[self.uom_piece]['free_count']), (20, 30))
        self.alu.invalidate_recordset()
        self.assertEqual(self.alu.mt_stock_free_text, '4 Coil · 2 Mother Coil · 30 Piece')
        self.assertEqual(self.alu.mt_stock_outgoing_text, '4 Coil · 20 Piece')
        self.assertEqual(order.mt_count_summary, '4 Coil · 20 Piece')

        self._validate(delivery)
        stock = self._form_report(self.alu, self.wh)
        self.assertEqual((stock[self.uom_coil]['on_hand_count'], stock[self.uom_piece]['on_hand_count']), (4, 30))
        self.assertEqual(order.order_line.mapped('mt_count_delivered'), [4.0, 20.0])
        invoice = self._invoice(order)
        self.assertEqual(invoice.invoice_line_ids.mapped('mt_count_uom_id'), self.uom_coil | self.uom_piece)

        # incoming: another mother coil on a purchase order
        purchase = self.env['purchase.order'].create({
            'partner_id': self.vendor.id,
            'order_line': [Command.create({'product_id': self.alu.id, 'product_qty': 1000.0, 'mt_count_qty': 1,
                                           'price_unit': 300.0})],
        })
        purchase.button_confirm()
        self.assertEqual(purchase.order_line.mt_count_uom_id, self.uom_mother)
        self.alu.invalidate_recordset()
        self.assertEqual(self.alu.with_context(warehouse_id=self.wh.id).mt_stock_incoming_text, '1 Mother Coil')
        self.assertEqual(self.alu.with_context(warehouse_id=self.wh2.id).mt_stock_incoming_text, '')

    def test_loose_weight(self):
        self._add_stock(self.alu, 500.0, self.stock, count=0, uom=self.env['uom.uom'])
        self.assertEqual(self.alu.mt_loose_weight, 500.0)
        self.assertEqual(self.alu.mt_stock_on_hand_text, '')


@tagged('post_install', '-at_install')
class TestAccess(MetalTradeCommon):
    """SEC-01: one right per feature, all on by default, switchable per user and for new users."""

    def _user(self, login):
        return self.env['res.users'].create({'name': login, 'login': login})

    def test_new_users_get_every_feature(self):
        user = self._user('mt_default_user')
        for xmlid in ('group_lc_manager', 'group_process_user', 'group_sales_kiosk', 'group_stock_kiosk',
                      'group_customer_due', 'group_source_stock', 'group_return_adjust', 'group_match_delivered',
                      'group_count_adjustment'):
            self.assertTrue(user.has_group('dotbd_metal_trade.%s' % xmlid), xmlid)

    def test_feature_can_be_removed_per_user(self):
        user = self._user('mt_no_kiosk')
        user.write({'group_ids': [Command.link(self.env.ref('sales_team.group_sale_salesman').id),
                                  Command.link(self.env.ref('stock.group_stock_user').id),
                                  Command.unlink(self.env.ref('dotbd_metal_trade.group_sales_kiosk').id)]})
        self.assertFalse(user.has_group('dotbd_metal_trade.group_sales_kiosk'))
        with self.assertRaisesRegex(AccessError, 'Sales Kiosk'):
            self.env['metal.kiosk'].with_user(user).get_sales_data()
        self.assertIn('deliveries', self.env['metal.kiosk'].with_user(user).get_stock_data(), "other features keep working")

    def test_settings_switch_for_new_users(self):
        settings = self.env['res.config.settings'].create({'mt_new_users_all_features': False})
        settings.execute()
        user = self._user('mt_restricted_new')
        self.assertFalse(user.has_group('dotbd_metal_trade.group_sales_kiosk'))
        settings = self.env['res.config.settings'].create({'mt_new_users_all_features': True})
        settings.execute()
        self.assertTrue(self._user('mt_open_new').has_group('dotbd_metal_trade.group_sales_kiosk'))
        settings.action_mt_grant_all_users()
        self.assertTrue(user.has_group('dotbd_metal_trade.group_sales_kiosk'))


@tagged('post_install', '-at_install')
class TestSmartButtons(MetalTradeCommon):
    """Buttons placed by inherited views must exist on both product models (variant form inherits the template form)."""

    def test_coils_and_pieces_button_on_template_and_variant(self):
        self._add_stock(self.alu, 1000.0, self.stock, count=1, uom=self.uom_mother)
        for record in (self.alu.product_tmpl_id, self.alu):
            action = record.action_mt_view_form_stock()
            self.assertEqual(action['res_model'], 'metal.stock.form.report')
            rows = self.env['metal.stock.form.report'].search(action['domain'])
            self.assertTrue(rows, 'the button of %s must find the form rows' % record._name)
            self.assertEqual(rows.product_id, self.alu)

    def test_view_buttons_exist_on_their_model(self):
        """Every button of our inherited views resolves on the model the view is applied to."""
        for xmlid in ('dotbd_metal_trade.product_template_form_view_metal',):
            view = self.env.ref(xmlid)
            for model in ('product.template', 'product.product'):
                arch = self.env[model].get_view(view_id=self.env.ref('product.product_template_form_view').id
                                                if model == 'product.template' else
                                                self.env.ref('product.product_normal_form_view').id)['arch']
                for name in re.findall(r'<button[^>]*name="(action_mt_[^"]+)"', arch):
                    self.assertTrue(hasattr(self.env[model], name),
                                    '%s misses the method %s used by its form view' % (model, name))

    def test_no_two_fields_share_a_label(self):
        """Odoo warns at every start when two fields of one model carry the same label (CLAUDE.md rule 11)."""
        models = self.env['ir.model.data'].search([('module', '=', 'dotbd_metal_trade'), ('model', '=', 'ir.model')])
        clashes = []
        for model in self.env['ir.model'].browse(models.mapped('res_id')):
            if model.model not in self.env:
                continue
            seen = {}
            for name, field in self.env[model.model]._fields.items():
                label = field.string
                if label in seen:
                    clashes.append('%s: %s / %s = %r' % (model.model, seen[label], name, label))
                seen.setdefault(label, name)
        self.assertFalse(clashes)
