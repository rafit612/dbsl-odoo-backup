# -*- coding: utf-8 -*-
"""dotbd.ecommerce.binding uniqueness.

Odoo 19 silently ignores the old `_sql_constraints` attribute, so the
uniqueness these tests check for was NOT enforced before the fix in
models/ecommerce_binding.py (see 19.0.1.1.0's pre-migrate.py for the
one-time cleanup that upgrade needs on a database created before this fix).
"""
from psycopg2.errors import UniqueViolation

from odoo.tests.common import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged('post_install', '-at_install')
class TestEcommerceBinding(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.backend = cls.env['dotbd.ecommerce.backend'].create({
            'name': 'Test Shop',
            'platform': 'woocommerce',
            'location': 'http://localhost:8090',
        })
        cls.partner = cls.env['res.partner'].create({'name': 'Test Customer'})

    def test_duplicate_external_id_is_rejected(self):
        """Two Odoo records bound to the same (backend, model, external id)
        must be impossible — the second create should fail at the database
        level, not silently succeed as it did before models.Constraint."""
        self.env['dotbd.ecommerce.binding'].create({
            'backend_id': self.backend.id,
            'model_name': 'res.partner',
            'res_id': self.partner.id,
            'external_id': '42',
        })
        other_partner = self.env['res.partner'].create({'name': 'Other Customer'})
        with self.assertRaises(UniqueViolation), mute_logger('odoo.sql_db'):
            with self.env.cr.savepoint():
                self.env['dotbd.ecommerce.binding'].create({
                    'backend_id': self.backend.id,
                    'model_name': 'res.partner',
                    'res_id': other_partner.id,
                    'external_id': '42',
                })

    def test_duplicate_odoo_record_is_rejected(self):
        """The same Odoo record cannot be bound twice on one backend under
        two different external ids either."""
        self.env['dotbd.ecommerce.binding'].create({
            'backend_id': self.backend.id,
            'model_name': 'res.partner',
            'res_id': self.partner.id,
            'external_id': '42',
        })
        with self.assertRaises(UniqueViolation), mute_logger('odoo.sql_db'):
            with self.env.cr.savepoint():
                self.env['dotbd.ecommerce.binding'].create({
                    'backend_id': self.backend.id,
                    'model_name': 'res.partner',
                    'res_id': self.partner.id,
                    'external_id': '43',
                })

    def test_bind_helper_updates_instead_of_duplicating(self):
        """The `bind()` helper (used by every import loop) must keep updating
        the same row on a re-sync rather than relying on the constraint to
        reject a second create."""
        Binding = self.env['dotbd.ecommerce.binding']
        first = Binding.bind(self.backend, self.partner, 99, external_ref='a@example.com')
        second = Binding.bind(self.backend, self.partner, 99, external_ref='b@example.com')
        self.assertEqual(first.id, second.id)
        self.assertEqual(second.external_ref, 'b@example.com')
        self.assertEqual(Binding.search_count([
            ('backend_id', '=', self.backend.id),
            ('model_name', '=', 'res.partner'),
            ('external_id', '=', '99'),
        ]), 1)
