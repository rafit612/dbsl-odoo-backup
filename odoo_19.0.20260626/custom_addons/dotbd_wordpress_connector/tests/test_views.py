# -*- coding: utf-8 -*-
"""product.product also defines `ecommerce_binding_ids` / `ecommerce_binding_count`
/ `action_view_ecommerce_bindings` — the exact same names product.template
already uses. product_normal_form_view (the Product Variant form) is a
`mode="primary"` copy of the product.template form, so it's worth confirming
this name reuse doesn't produce a broken or duplicated smart button on the
variant form, rather than assuming it from Odoo's inheritance rules.

The smart button carries `groups="...group_ecommerce_user"`, which Odoo
prunes from the arch for a user without that group — TransactionCase's
default user (`__system__`, uid 1) is NOT a member of it, only
`base.user_admin` is (via ecommerce_security.xml), so these render as that
user rather than the default env.user.
"""
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestEcommerceViews(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(user=cls.env.ref('base.user_admin'))

    def test_product_variant_form_renders_once(self):
        view = self.env.ref('product.product_normal_form_view')
        result = self.env['product.product'].get_view(view_id=view.id, view_type='form')
        arch = result['arch']
        self.assertEqual(
            arch.count('action_view_ecommerce_bindings'), 1,
            "the smart button must appear exactly once on the variant form, "
            "not duplicated by the template-level and variant-level views "
            "sharing the same field/action names")
        self.assertIn('ecommerce_binding_count', arch)

    def test_product_template_form_still_renders(self):
        view = self.env.ref('product.product_template_form_view')
        result = self.env['product.template'].get_view(view_id=view.id, view_type='form')
        self.assertIn('action_view_ecommerce_bindings', result['arch'])

    def test_variant_binding_count_is_independent_of_template(self):
        """A variant-level binding must not be counted as a template-level
        one, and vice versa — they use the same field name on two different
        models by coincidence, not by any shared storage."""
        template = self.env['product.template'].create({
            'name': 'Multi-variant Widget', 'type': 'consu',
        })
        backend = self.env['dotbd.ecommerce.backend'].create({
            'name': 'View Test Shop', 'platform': 'woocommerce',
            'location': 'http://localhost:8090',
        })
        variant = template.product_variant_id
        self.env['dotbd.ecommerce.binding'].bind(backend, variant, 555)
        self.assertEqual(variant.ecommerce_binding_count, 1)
        self.assertEqual(template.ecommerce_binding_count, 0)
