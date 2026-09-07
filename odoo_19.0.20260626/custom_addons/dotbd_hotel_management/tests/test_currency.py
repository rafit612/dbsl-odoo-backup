# -*- coding: utf-8 -*-
from odoo.tests import tagged

from .common import HotelCommon


@tagged('post_install', '-at_install')
class TestPropertyCurrency(HotelCommon):
    """A property may quote in a currency the company does not use.

    Common for a resort selling to foreign guests. What matters is that the
    figure the guest was quoted is the figure on their invoice, and that Odoo
    converts for the books rather than the module doing arithmetic of its own.
    """

    def test_defaults_to_the_company_currency(self):
        self.assertEqual(
            self.property.currency_id, self.env.company.currency_id,
        )
        self.assertFalse(self.property.is_foreign_currency)

    def test_foreign_currency_is_flagged_and_reaches_the_invoice(self):
        other = self.env['res.currency'].search([
            ('id', '!=', self.env.company.currency_id.id),
            ('active', '=', True),
        ], limit=1)
        if not other:
            self.skipTest("No second active currency in this database")

        self.property.currency_id = other
        self.assertTrue(self.property.is_foreign_currency)

        booking = self._make_booking()
        self.assertEqual(
            booking.currency_id, other,
            "The booking quotes in the property's currency",
        )

        booking.action_request_deposit()
        invoice = booking.invoice_ids
        self.assertEqual(
            invoice.currency_id, other,
            "The invoice is raised in the currency the guest was quoted",
        )
        self.assertNotEqual(invoice.currency_id, invoice.company_currency_id)

    def test_folio_invoice_follows_the_property_currency(self):
        other = self.env['res.currency'].search([
            ('id', '!=', self.env.company.currency_id.id),
            ('active', '=', True),
        ], limit=1)
        if not other:
            self.skipTest("No second active currency in this database")
        self.property.currency_id = other

        booking = self._make_booking()
        booking.action_confirm()
        booking.action_check_in()
        move = booking.folio_id.action_create_invoice()
        self.assertEqual(move.currency_id, other)
