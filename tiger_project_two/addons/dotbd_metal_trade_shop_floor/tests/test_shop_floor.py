from odoo import Command
from odoo.tests import HttpCase, tagged

from odoo.addons.dotbd_metal_trade.tests.common import MetalTradeCommon
from odoo.addons.dotbd_metal_trade.tests.test_ui_flow import PRELUDE


@tagged('post_install', '-at_install')
class TestCuttingInShopFloor(HttpCase, MetalTradeCommon):
    """A cutting order worked from Shop Floor: the card shows the coil, the worker types what came out, closes."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['metal.mrp.setup'].create({'install_shop_floor': False}).action_setup()
        cls.kind = cls.env['metal.cut.kind'].search([('name', '=', 'Mother Coil → Coils')])
        cls.lot = cls._add_stock(cls, cls.alu, 2000.0, cls.stock, count=1, lot_name='LC-FLOOR-1', uom=cls.uom_mother)

    def _order(self):
        order = self.env['mrp.production'].create({
            'mt_is_cutting': True, 'mt_cut_kind_id': self.kind.id, 'mt_input_product_id': self.alu.id,
            'mt_input_lot_id': self.lot.id, 'mt_input_location_id': self.stock.id,
            'mt_output_ids': [Command.create({'product_id': self.alu.id, 'count_uom_id': self.uom_coil.id,
                                              'count_qty': 20, 'weight_qty': 1650.0})]})
        order.action_mt_cut_confirm()
        return order

    def _coils(self):
        rows = self.env['metal.stock.count.report']._read_group(
            [('product_id', '=', self.alu.id), ('location_id', 'child_of', self.stock.id),
             ('count_uom_id', '=', self.uom_coil.id)], [], ['count_qty:sum', 'weight_qty:sum'])
        return rows[0]

    def test_the_work_order_is_finished_and_the_production_closed_as_shop_floor_does(self):
        order = self._order()
        self.assertTrue(order.lot_producing_ids, "Shop Floor must not ask the worker for a lot")
        # weigh the coil, slit it, weigh the coils: each step is finished at its own work centre
        self.assertEqual([w.workcenter_id.code for w in order.workorder_ids], ['WEIGH', 'SLIT', 'WEIGH'])
        for workorder in order.workorder_ids:
            workorder.button_start()
            workorder.with_context(no_start_next=True, mrp_display=True).do_finish()
        self.assertEqual(set(order.workorder_ids.mapped('state')), {'done'})
        order.mt_output_ids.write({'count_qty': 19, 'weight_qty': 1600.0})  # typed on the card after the cut
        order.button_mark_done()  # exactly what "Close Production" calls: no helping context
        self.assertEqual(order.state, 'done')
        self.assertEqual(self._coils(), (19.0, 1600.0))
        action = order.action_mt_shop_floor_outputs()
        self.assertEqual(action['views'][0][0],
                         self.env.ref('dotbd_metal_trade_shop_floor.view_metal_cutting_shop_floor_form').id)

    def test_the_card_shows_the_coil_and_takes_what_came_out(self):
        order = self._order()
        code = """
            // a new device first says which work centres it serves
            const activate = await wait('the activate button', () => [...document.querySelectorAll('button')].find((b) => b.innerText.includes('Activate')));
            activate.click();
            await wait('the work centres', () => document.querySelectorAll('.modal .o_workcenter_button').length >= 3);
            document.querySelectorAll('.modal .o_workcenter_button').forEach((b) => b.click());
            [...document.querySelectorAll('.modal button')].find((b) => b.innerText.trim() === 'Confirm').click();
            const block = await wait('the cutting block on the card', () => document.querySelector('.o_mt_cut_block'));
            if (!block.innerText.includes('LC-FLOOR-1')) throw new Error('no lot on the card: ' + block.innerText);
            if (!block.innerText.includes('20 Coil')) throw new Error('no outputs on the card: ' + block.innerText);
            block.querySelector('.o_mt_cut_outputs').click();
            const cell = await wait('the outputs form', () => document.querySelector('.modal .o_mt_cut_floor_form .o_data_row td[name="weight_qty"]'));
            click(cell);
            const input = await wait('the weight box', () => document.querySelector('.modal .o_data_row td[name="weight_qty"] input'));
            setValue(input, '1600');
            click(document.querySelector('.modal .o_form_button_save'));
            await wait('the card shows the new weight', () => !document.querySelector('.modal') && document.querySelector('.o_mt_cut_block').innerText.replace(/,/g, '').includes('1600'));
        """
        self.browser_js('/odoo/action-mrp_workorder.action_mrp_display',
                        "(async () => { %s })();" % (PRELUDE + "await run(async () => {" + code + "});"),
                        ready="!!document.querySelector('.o_mrp_display')", login='admin', timeout=120)
        self.assertEqual(order.mt_output_ids.weight_qty, 1600.0)
