from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import GarmentCommon


@tagged('post_install', '-at_install')
class TestProductionOrders20October(GarmentCommon):
    """Client, 20 October: a garment production order deleted by mistake left the order stuck."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.order, cls.plan = cls.confirmed_plan()
        cls.plan.action_generate_stage_plans()
        cls.final_bom = cls.plan.final_bom_ids
        cls.final_bom.action_generate_bom()

    def _line(self):
        return self.plan.line_ids.filtered(lambda l: l.production_id)[:1]

    def test_only_a_manager_deletes_a_garment_production_order(self):
        production = self._line().production_id
        user = self.create_user('production.user', 'dotbd_garment_planning.group_garment_user',
                                'mrp.group_mrp_user')
        with self.assertRaises(UserError):
            production.with_user(user).unlink()
        self.assertTrue(production.exists())

    def test_a_deleted_order_is_made_again_in_draft(self):
        line = self._line()
        production = line.production_id
        delivery = production.move_dest_ids
        self.assertTrue(delivery, "the delivery waits for the production order")
        product, qty = production.product_id, production.product_qty
        manager = self.create_user('production.manager', 'dotbd_garment_planning.group_garment_manager')
        production.with_user(manager).unlink()
        self.assertFalse(line.production_id)
        self.assertIn(product.display_name, self.plan.missing_production_note)
        self.assertTrue(self.plan.message_ids.filtered(lambda m: 'was deleted' in (m.body or '')))

        self.plan.action_garment_recreate_productions()
        new = line.production_id
        self.assertTrue(new, "Recreate Production Orders makes it again")
        self.assertEqual((new.product_id, new.product_qty), (product, qty))
        self.assertEqual(new.garment_plan_id, self.plan)
        self.assertEqual(new.garment_plan_line_id, line)
        self.assertEqual(new.sale_line_id, line.sale_line_id)
        self.assertEqual(new.project_id, self.plan.project_id)
        self.assertEqual(new.state, 'draft', "it waits for the final BOM like the others")
        self.assertEqual(new.bom_id.garment_bom_role, 'skeleton')
        self.assertEqual(new.move_finished_ids.move_dest_ids, delivery, "the delivery waits for it again")
        self.assertFalse(self.plan.missing_production_note)
        with self.assertRaises(UserError):
            self.plan.action_garment_recreate_productions()      # nothing missing any more

        self.final_bom.action_submit()
        self.final_bom.action_approve()
        self.final_bom.action_release()
        self.assertEqual(new.state, 'confirmed', "the normal release picks it up")
        self.assertEqual(new.bom_id, self.final_bom.bom_id)

    def test_after_release_the_new_order_is_confirmed_with_the_final_bom(self):
        self.final_bom.action_submit()
        self.final_bom.action_approve()
        self.final_bom.action_release()
        line = self._line()
        old = line.production_id
        components = len(old.move_raw_ids)
        old.unlink()                                       # superuser: allowed
        self.plan.action_garment_recreate_productions()
        new = line.production_id
        self.assertEqual(new.state, 'confirmed')
        self.assertEqual(new.bom_id, self.final_bom.bom_id)
        self.assertEqual(len(new.move_raw_ids), components, "the same components, order-level ones included")

    def test_a_cancelled_order_counts_as_missing(self):
        line = self._line()
        line.production_id.action_cancel()
        self.assertTrue(self.plan.missing_production_note)
        self.plan.action_garment_recreate_productions()
        self.assertNotEqual(line.production_id.state, 'cancel')
