# -*- coding: utf-8 -*-
from odoo.tests import tagged

from .common import HotelCommon


@tagged('post_install', '-at_install')
class TestChargeTypeGroups(HotelCommon):
    """The check-out settlement report's own building blocks.

    Kept as plain-model tests, not report-rendering ones: whether the PDF
    lays out correctly is one question (test_reports.py already renders it),
    whether the numbers it lays out are the right numbers is a different one,
    and only the second is worth asserting field by field.
    """

    def test_charges_are_grouped_by_department_with_subtotals(self):
        booking = self._make_booking()
        booking.action_confirm()
        folio = booking.folio_id
        self.env['hotel.folio.line'].create([
            {
                'folio_id': folio.id, 'booking_id': booking.id,
                'product_id': self.product_breakfast.id,
                'name': 'Club Sandwich', 'quantity': 1, 'price_unit': 450.0,
                'charge_type': 'restaurant',
            },
            {
                'folio_id': folio.id, 'booking_id': booking.id,
                'product_id': self.product_breakfast.id,
                'name': 'Fresh Juice', 'quantity': 1, 'price_unit': 300.0,
                'charge_type': 'restaurant',
            },
            {
                'folio_id': folio.id, 'booking_id': booking.id,
                'product_id': self.product_laundry.id,
                'name': 'Shirt press', 'quantity': 1, 'price_unit': 120.0,
                'charge_type': 'laundry',
            },
        ])
        groups = booking._charge_type_groups()
        by_label = {g['label']: g for g in groups}

        self.assertIn('Restaurant & bar', by_label)
        self.assertEqual(len(by_label['Restaurant & bar']['lines']), 2)
        self.assertAlmostEqual(by_label['Restaurant & bar']['subtotal'], 750.0, 2)

        self.assertIn('Laundry', by_label)
        self.assertEqual(len(by_label['Laundry']['lines']), 1)
        self.assertAlmostEqual(by_label['Laundry']['subtotal'], 120.0, 2)

    def test_no_folio_yet_returns_no_groups(self):
        booking = self._make_booking()
        self.assertEqual(booking._charge_type_groups(), [])


@tagged('post_install', '-at_install')
class TestSettlementPayments(HotelCommon):

    def test_deposit_and_final_payments_are_kept_apart(self):
        booking = self._make_booking()
        booking.action_request_deposit()
        deposit_invoice = booking.invoice_ids
        deposit_invoice.action_post()
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=deposit_invoice.ids,
        ).create({}).action_create_payments()

        booking.action_confirm()
        booking.action_check_in()
        booking._do_check_out()
        final_move = booking.folio_id.action_create_invoice()
        final_move.action_post()
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=final_move.ids,
        ).create({}).action_create_payments()

        settlement = booking._checkout_settlement_payments()
        self.assertTrue(settlement['deposit_payments'])
        self.assertTrue(settlement['final_payments'])
        self.assertFalse(
            set(settlement['deposit_payments'].ids)
            & set(settlement['final_payments'].ids),
            "The same payment must not be counted as both",
        )

    def test_no_invoices_yet_returns_empty_payment_sets(self):
        booking = self._make_booking()
        settlement = booking._checkout_settlement_payments()
        self.assertFalse(settlement['deposit_payments'])
        self.assertFalse(settlement['final_payments'])


@tagged('post_install', '-at_install')
class TestKitGuestScaling(HotelCommon):

    def _kit_item(self, item_type='consumable', quantity=2.0):
        kit = self.env['hotel.kit'].create({
            'name': 'Scaling Kit', 'property_id': self.property.id,
        })
        return self.env['hotel.kit.item'].create({
            'kit_id': kit.id, 'product_id': self.product_pool.id,
            'item_type': item_type, 'quantity': quantity,
        })

    def test_scaling_off_by_default_even_with_more_guests(self):
        item = self._kit_item()
        booking = self._make_booking(adults=3)
        line = booking.line_ids[0]
        self.assertEqual(
            booking._kit_item_display_qty(item, line), item.quantity,
            "kit_scale_with_guests is off, so the template quantity stands",
        )

    def test_scaling_on_multiplies_beyond_base_occupancy(self):
        self.property.kit_scale_with_guests = True
        item = self._kit_item(quantity=2.0)
        # room_type.base_adults is 2 in the fixture; max_adults is 3.
        booking = self._make_booking(adults=3)
        line = booking.line_ids[0]
        self.assertAlmostEqual(
            booking._kit_item_display_qty(item, line), 3.0, 2,
        )

    def test_scaling_never_reduces_below_the_template_quantity(self):
        self.property.kit_scale_with_guests = True
        item = self._kit_item(quantity=2.0)
        booking = self._make_booking(adults=1)
        line = booking.line_ids[0]
        self.assertEqual(booking._kit_item_display_qty(item, line), 2.0)

    def test_reusable_items_are_never_scaled(self):
        self.property.kit_scale_with_guests = True
        item = self._kit_item(item_type='reusable', quantity=1.0)
        booking = self._make_booking(adults=3)
        line = booking.line_ids[0]
        self.assertEqual(booking._kit_item_display_qty(item, line), 1.0)
