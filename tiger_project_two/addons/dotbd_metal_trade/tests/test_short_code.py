from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, tagged

from .common import MetalTradeCommon
from .test_ui_flow import PRELUDE


def make_product(env, name='Both Mirror', thickness=('06', '07'), code='BM'):
    Attribute = env['product.attribute']

    def line(attribute_name, values):
        attribute = Attribute.create({'name': attribute_name, 'create_variant': 'always',
                                      'value_ids': [Command.create({'name': v}) for v in values]})
        return Command.create({'attribute_id': attribute.id, 'value_ids': [Command.set(attribute.value_ids.ids)]})
    return env['product.template'].create({
        'name': name, 'type': 'consu', 'is_storable': True, 'sale_ok': True, 'purchase_ok': True, 'list_price': 100.0,
        'mt_short_code': code,
        'attribute_line_ids': [line('Thickness', thickness), line('Grade', ('201', '304')), line('Surface', ('4F',))]})


@tagged('post_install', '-at_install')
class TestShortCode(MetalTradeCommon):
    """BM → BM06-201-4F; typed with or without dashes, on quotations and purchase orders (client 2026-11-01)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.template = make_product(cls.env)
        cls.codes = dict(zip(cls.template.product_variant_ids.mapped('default_code'), cls.template.product_variant_ids))

    def _found(self, term, **context):
        rows = self.env['product.product'].with_context(**context).name_search(term, limit=20)
        return {self.env['product.product'].browse(row[0]).default_code for row in rows}

    def test_each_variant_has_its_code_and_new_ones_get_theirs(self):
        self.assertEqual(set(self.codes), {'BM06-201-4F', 'BM06-304-4F', 'BM07-201-4F', 'BM07-304-4F'})
        line = self.template.attribute_line_ids[0]
        extra = self.env['product.attribute.value'].create({'name': '08', 'attribute_id': line.attribute_id.id})
        line.value_ids = [Command.link(extra.id)]
        self.assertIn('BM08-304-4F', self.template.product_variant_ids.mapped('default_code'))

    def test_a_new_base_renames_the_codes_but_a_typed_code_stays(self):
        typed = self.codes['BM06-201-4F']
        typed.default_code = 'SPECIAL'
        self.template.mt_short_code = 'bm x'
        self.assertEqual(typed.default_code, 'SPECIAL')
        self.assertEqual(self.codes['BM07-304-4F'].default_code, 'BMX07-304-4F')

    def test_the_button_makes_the_code_from_the_name(self):
        template = make_product(self.env, name='Hair Line', code=False)
        self.assertFalse(template.product_variant_ids[0].default_code)
        result = template.action_mt_auto_short_code()
        self.assertEqual(template.mt_short_code, 'HL')
        self.assertIn('HL06-201-4F', template.product_variant_ids.mapped('default_code'))
        self.assertEqual(result['tag'], 'display_notification')
        other = make_product(self.env, name='Hot Lead', code=False)
        other.action_mt_auto_short_code()
        self.assertEqual(other.mt_short_code, 'HL2')

    def test_the_same_code_twice_is_refused(self):
        with self.assertRaises(ValidationError):
            make_product(self.env, name='Other Mirror', code='BM')

    def test_typed_with_or_without_dashes(self):
        for term, expected in (('bm06', {'BM06-201-4F', 'BM06-304-4F'}), ('BM06201', {'BM06-201-4F'}),
                               ('bm06-201', {'BM06-201-4F'}), ('bm062014f', {'BM06-201-4F'}),
                               ('bm06-201-4f', {'BM06-201-4F'})):
            self.assertEqual(self._found(term), expected, term)
            # a purchase line searches the variants with the supplier in the context
            self.assertEqual(self._found(term, partner_id=self.vendor.id), expected, term)

    def test_the_purchase_code_finds_the_variant(self):
        variant = self.codes['BM06-304-4F']
        variant.mt_purchase_code = '6K with 2B'
        self.codes['BM07-304-4F'].mt_purchase_code = '7K with 2B'
        for term in ('6K with 2B', '6k', '6k 2b'):
            self.assertEqual(self._found(term, partner_id=self.vendor.id), {'BM06-304-4F'}, term)
        self.assertEqual(self._found('2b'), {'BM06-304-4F', 'BM07-304-4F'})
        order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'order_line': [Command.create({'product_id': variant.id, 'product_qty': 1.0})]})
        self.assertEqual(order.order_line.mt_purchase_code, '6K with 2B')
        self.assertEqual(self.template.mt_code_match('6k 2b')['product_id'], variant.id)
        self.assertEqual(self.env['metal.quick.quote'].search_items('7k 2b')['items'][0]['id'], self.codes['BM07-304-4F'].id)
        # a product without variants keeps it on its main page
        single = self.env['product.template'].create({'name': 'Plain', 'type': 'consu', 'mt_purchase_code': '9K'})
        self.assertEqual(single.product_variant_ids.mt_purchase_code, '9K')

    def test_a_quotation_line_finds_the_product_by_the_code(self):
        rows = self.env['product.template'].with_context(search_product_product=True).name_search('bm06201', limit=10)
        self.assertIn(self.template.id, [row[0] for row in rows])
        whole = self.template.mt_code_match('bm062014f')
        self.assertEqual(whole['product_id'], self.codes['BM06-201-4F'].id)
        part = self.template.mt_code_match('bm07')
        self.assertIn(self.codes['BM07-201-4F'].product_template_attribute_value_ids[0].id, part['ptav_ids'])
        self.assertNotIn('product_id', part)
        self.assertEqual(self.template.mt_code_match('zz'), {})

    def test_quick_quotation_goes_to_the_variant_or_the_picker(self):
        Quick = self.env['metal.quick.quote']
        [row] = Quick.search_items('bm06-201-4f')['items']
        self.assertEqual((row['variant_count'], row['id']), (1, self.codes['BM06-201-4F'].id))
        [row] = Quick.search_items('bm07')['items']
        self.assertEqual((row['variant_count'], row['template_id'], row['code']), (2, self.template.id, 'BM'))
        self.assertIn(row['id'], (self.codes['BM07-201-4F'] | self.codes['BM07-304-4F']).ids)
        self.assertEqual(Quick.search_items('Both Mirror')['items'][0]['variant_count'], 4)


@tagged('post_install', '-at_install')
class TestShortCodeScreen(HttpCase):

    def test_the_quotation_form_takes_the_code(self):
        template = make_product(self.env)
        partner = self.env['res.partner'].create({'name': 'Code Customer'})
        order = self.env['sale.order'].create({'partner_id': partner.id})
        code = """
            const addLine = async (term) => {
                click(await wait('add a line', () => document.querySelector('.o_field_x2many_list_row_add a')));
                const box = await wait('product box', () => { const b = document.querySelector('.o_selected_row [name="product_template_id"] input'); return b && !b.value && b; });
                setValue(box, term);
                click(await wait('the product in the list', () => [...document.querySelectorAll('.o_selected_row .o-autocomplete--dropdown-item a, .o_selected_row .o-autocomplete--dropdown-item')].find((a) => a.innerText.includes('Both Mirror'))));
            };
            await addLine('bm06-201-4f');
            await wait('the variant at once', () => (document.querySelector('.o_selected_row [name="price_subtotal"]') || {innerText: ''}).innerText.includes('100'));
            await sleep(500);
            if (document.querySelector('.modal')) throw new Error('the wizard opened for a whole code');
            await addLine('bm07');
            const wizard = await wait('the wizard for a part of the code', () => document.querySelector('.modal .o_sale_product_configurator_table, .modal table'));
            click(await wait('confirm the wizard', () => wizard.closest('.modal').querySelector('.modal-footer .btn-primary')));
            await wait('the wizard closed', () => !document.querySelector('.modal'));
            await sleep(500);
            click(await wait('save', () => document.querySelector('.o_form_button_save')));
            await wait('saved', () => !document.querySelector('.o_form_dirty'));
        """
        self.browser_js('/odoo/action-sale.action_quotations/%d' % order.id,
                        "(async () => { %s })();" % (PRELUDE + "await run(async () => {" + code + "});"),
                        ready="!!document.querySelector('.o_field_x2many_list_row_add a')", login='admin')
        codes = order.order_line.product_id.mapped('default_code')
        self.assertIn('BM06-201-4F', codes)
        self.assertTrue([c for c in codes if c.startswith('BM07')], codes)  # the wizard started on what was typed
        self.assertEqual(order.order_line.product_template_id, template)
