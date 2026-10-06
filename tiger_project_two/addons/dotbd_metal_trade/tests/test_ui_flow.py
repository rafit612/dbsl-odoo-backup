from odoo import Command
from odoo.tests import HttpCase, tagged

# small helpers for the browser: wait for something, click, type, pick from a many2one
PRELUDE = """
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const wait = async (label, check, ms = 25000) => {
    const end = Date.now() + ms;
    while (Date.now() < end) { let found; try { found = check(); } catch (e) { found = null; } if (found) return found; await sleep(150); }
    throw new Error('never saw: ' + label + ' | ' + (document.querySelector('.o_notification_body, .o_error_dialog, .modal-body') || {innerText: ''}).innerText.slice(0, 300));
};
const click = (el) => { el.scrollIntoView && el.scrollIntoView({block: 'center'}); el.click(); };
const setValue = (input, value) => {
    input.focus(); input.value = value;
    input.dispatchEvent(new Event('input', {bubbles: true})); input.dispatchEvent(new Event('change', {bubbles: true}));
};
const field = (name, root = document) => root.querySelector('.o_field_widget[name="' + name + '"]');
const pick = async (container, text) => {
    const input = container.querySelector('input');
    click(input); setValue(input, text);
    const item = await wait('dropdown ' + text, () => [...document.querySelectorAll('.o-autocomplete--dropdown-item a, .o-autocomplete--dropdown-item')].find((i) => i.innerText.includes(text)));
    click(item);
    await sleep(300);
};
const tab = (label) => [...document.querySelectorAll('.o_notebook_headers .nav-link')].find((t) => t.innerText.includes(label));
const modal = () => document.querySelector('.modal-content');
const run = async (body) => { try { await body(); console.log('test successful'); } catch (e) { console.error(e.message); } };
"""


@tagged('post_install', '-at_install')
class TestMetalUi(HttpCase):
    """The new screens driven in a real browser: the order, the shipping list, the payment windows, the reports."""

    def setUp(self):
        super().setUp()
        env = self.env
        self.company = env.company
        kg, mother = env.ref('uom.product_uom_kgm'), env.ref('dotbd_metal_trade.uom_mother_coil')
        category = env['product.category'].create({'name': 'UI Metal', 'property_cost_method': 'average'})
        self.product = env['product.product'].create({
            'name': 'UI Mother Coil', 'type': 'consu', 'is_storable': True, 'tracking': 'lot', 'lot_valuated': True,
            'categ_id': category.id, 'uom_id': kg.id, 'standard_price': 300.0, 'list_price': 330.0,
            'mt_form_ids': [Command.create({'count_uom_id': mother.id})]})
        self.vendor = env['res.partner'].create({'name': 'UI Vendor', 'is_company': True})
        self.lc = env['metal.lc'].create({
            'name': 'LC-UI-001', 'partner_id': self.vendor.id, 'currency_id': self.company.currency_id.id,
            'amount': 9000000.0})
        self.lc.action_open()
        self.foreign = env.ref('base.EUR') if env.ref('base.EUR') != self.company.currency_id else env.ref('base.GBP')
        self.foreign.active = True
        env['res.currency.rate'].create({'currency_id': self.foreign.id, 'name': '2026-01-01', 'rate': 0.8,
                                         'company_id': self.company.id})

    def _order(self, currency=None, qty=10000.0):
        order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'currency_id': (currency or self.company.currency_id).id,
            'order_line': [Command.create({'product_id': self.product.id, 'product_qty': qty, 'price_unit': 300.0,
                                           'tax_ids': [Command.clear()]})]})
        order.button_confirm()
        return order

    def _delivered_bill(self, count=1):
        """A delivered shipping list under the LC with its vendor bill posted; returns the shipping lists."""
        packings = self.env['metal.packing.list']
        for _ in range(count):
            order = self._order(self.foreign)
            wizard = self.env['metal.shipping.wizard'].with_context(
                active_model='purchase.order', active_ids=order.ids).create({})
            packing = self.env['metal.packing.list'].browse(wizard.action_create()['res_id'])
            self.env['metal.packing.list.line'].create([
                {'packing_id': packing.id, 'goods_id': packing.goods_ids.id, 'net_weight': 5000.0} for _ in range(2)])
            packing.lc_id = self.lc
            packing.action_validate_delivery()
            packing.action_create_bill()
            packing.bill_id.action_post()
            packings |= packing
        return packings

    def _open(self, url, ready, code):
        self.browser_js(url, "(async () => { %s })();" % (PRELUDE + "await run(async () => {" + code + "});"),
                        ready=ready, login='admin')

    def test_register_lc_payment_shares_the_amount_over_the_bills(self):
        packings = self._delivered_bill(count=2)
        code = """
            click(await wait('Register LC Payment', () => document.querySelector('.o_form_statusbar button[name="action_register_lc_payment"]')));
            await wait('the LC payment window', () => modal() && modal().querySelectorAll('.o_data_row').length === 2);
            setValue(field('amount', modal()).querySelector('input'), '2400000');
            const shares = await wait('the shares', () => {
                const cells = [...modal().querySelectorAll('.o_data_row td[name="amount"]')].map((c) => c.innerText.replace(/[^0-9.]/g, ''));
                return cells.length === 2 && cells.every((c) => parseFloat(c) === 1200000) && cells;
            });
            click(modal().querySelector('button[name="action_pay"]'));
            await wait('the window closed', () => !modal());
            await wait('the LC Payments button', () => document.querySelector('button[name="action_view_lc_payments"]'));
        """
        self._open('/odoo/action-dotbd_metal_trade.action_metal_lc/%d' % self.lc.id,
                   "!!document.querySelector('.o_form_view .o_form_statusbar')", code)
        self.assertEqual(len(self.env['account.payment'].search([('mt_lc_id', '=', self.lc.id)])), 2)

    def test_the_new_screens_open_without_errors(self):
        packing = self._delivered_bill()
        code = """
            for (const name of ['Goods Sent', 'Coils', 'Invoice']) {
                click(await wait('tab ' + name, () => tab(name)));
                await sleep(400);
                if (document.querySelector('.o_error_dialog')) throw new Error('error on tab ' + name);
            }
            if (!document.body.innerText.includes('Vendor Bill')) throw new Error('no vendor bill on the Invoice tab');
        """
        self._open('/odoo/action-dotbd_metal_trade.action_metal_packing_list/%d' % packing.id,
                   "!!document.querySelector('.o_form_view .o_notebook')", code)
        views = """
            await wait('the list', () => document.querySelector('.o_list_view, .o_view_nocontent'));
            for (const view of ['pivot', 'graph', 'list']) {
                const button = document.querySelector('.o_cp_switch_buttons .o_switch_view.o_' + view);
                if (!button) throw new Error('no ' + view + ' view');
                click(button);
                await wait(view, () => document.querySelector('.o_' + view + '_view, .o_view_nocontent, .o_' + view + ' '));
                if (document.querySelector('.o_error_dialog')) throw new Error('error in ' + view);
            }
        """
        self._open('/odoo/action-dotbd_metal_trade.action_metal_landed_cost_report',
                   "!!document.querySelector('.o_action_manager .o_control_panel')", views)
