# -*- coding: utf-8 -*-
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import HotelCommon


@tagged('post_install', '-at_install')
class TestHotelKitItem(HotelCommon):
    """Room kit items: a real product each, and reusable items not billed.

    Covers the bug where every kit item's Product column showed the same
    product regardless of what the line actually named — the demo data was
    the direct cause, but the underlying `_compute_name` was also wrong in a
    way that would have clobbered a manually-typed label the first time
    anyone changed which product a line pointed at.
    """

    def _kit(self):
        return self.env['hotel.kit'].create({
            'name': 'Test Kit', 'property_id': self.property.id,
        })

    def test_name_defaults_from_product_when_left_blank(self):
        item = self.env['hotel.kit.item'].create({
            'kit_id': self._kit().id,
            'product_id': self.product_pool.id,
        })
        self.assertEqual(item.name, self.product_pool.display_name)

    def test_a_typed_name_is_not_overwritten_by_a_later_product_change(self):
        other_product = self.env['product.product'].create({
            'name': 'Other Product', 'type': 'service',
        })
        item = self.env['hotel.kit.item'].create({
            'kit_id': self._kit().id,
            'product_id': self.product_pool.id,
            'name': 'Custom Label',
        })
        self.assertEqual(item.name, 'Custom Label')
        item.product_id = other_product
        self.assertEqual(
            item.name, 'Custom Label',
            "Changing the product must not silently discard a typed label",
        )

    def test_reusable_item_cannot_be_charged_beyond_allowance(self):
        with self.assertRaises(ValidationError):
            self.env['hotel.kit.item'].create({
                'kit_id': self._kit().id,
                'product_id': self.product_pool.id,
                'item_type': 'reusable',
                'charge_if_extra': True,
            })

    def test_switching_a_charged_item_to_reusable_is_also_refused(self):
        item = self.env['hotel.kit.item'].create({
            'kit_id': self._kit().id,
            'product_id': self.product_pool.id,
            'item_type': 'consumable',
            'charge_if_extra': True,
        })
        with self.assertRaises(ValidationError):
            item.item_type = 'reusable'

    def test_housekeeping_checklist_carries_item_type_from_the_kit(self):
        """What the attendant actually sees: reusable items are flagged so
        the checklist reads "check it's there", not "restock and count".
        """
        kit = self._kit()
        self.room_type.kit_id = kit
        self.env['hotel.kit.item'].create({
            'kit_id': kit.id, 'product_id': self.product_pool.id,
            'item_type': 'reusable', 'quantity': 1, 'is_mandatory': True,
        })
        task = self.env['hotel.housekeeping.task'].create({
            'room_id': self.rooms[0].id, 'task_type': 'checkout_clean',
        })
        self.assertEqual(task.checklist_ids.item_type, 'reusable')
