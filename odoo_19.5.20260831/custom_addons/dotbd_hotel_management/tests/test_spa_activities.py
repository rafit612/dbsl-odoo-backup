# -*- coding: utf-8 -*-
from datetime import datetime

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import HotelCommon


@tagged('post_install', '-at_install')
class TestSpaBooking(HotelCommon):
    """Spa appointments: a guest's stay, or a day visitor with no stay at all.

    Both must be billable — the whole point of ``_charge_partner`` falling
    back to ``partner_id`` (models/hotel_spa_booking.py) — and a package's
    complimentary treatment must actually zero the bill, not just discount
    it, the same way facility usage's free pool hours do.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.spa_product = cls.env['product.product'].create({
            'name': 'Test Massage', 'type': 'service', 'list_price': 2500.0,
            'taxes_id': [(5, 0, 0)],
        })
        cls.spa_service = cls.env['hotel.spa.service'].create({
            'name': 'Test Swedish Massage',
            'property_id': cls.property.id,
            'category': 'massage',
            'duration_minutes': 60,
            'price': 2500.0,
            'product_id': cls.spa_product.id,
        })
        cls.walk_in_partner = cls.env['res.partner'].create({
            'name': 'Day Visitor',
        })

    def _make_spa_booking(self, booking=None, partner=None, start=None):
        start = start or datetime.combine(
            self.saturday, datetime.min.time()
        ).replace(hour=15)
        return self.env['hotel.spa.booking'].create({
            'service_id': self.spa_service.id,
            'property_id': self.property.id,
            'booking_id': booking.id if booking else False,
            'partner_id': partner.id if partner else False,
            'start_datetime': start,
        })

    def test_needs_a_stay_or_a_customer(self):
        # Both fields explicitly False, not omitted: Odoo's @api.constrains
        # only re-validates fields actually present in the create vals, and
        # every real caller (the form view, the website controller) always
        # sends an explicit value for a Many2one it displays, empty or not.
        with self.assertRaises(ValidationError):
            self.env['hotel.spa.booking'].create({
                'service_id': self.spa_service.id,
                'property_id': self.property.id,
                'start_datetime': datetime.now(),
                'booking_id': False,
                'partner_id': False,
            })

    def test_standalone_visitor_gets_a_real_invoice(self):
        """No stay attached at all — the website's own standalone flow."""
        appt = self._make_spa_booking(partner=self.walk_in_partner)
        appt.action_confirm()
        appt.settlement = 'now'
        invoice = appt.action_pay_now()
        self.assertEqual(invoice.partner_id, self.walk_in_partner)
        self.assertEqual(invoice.amount_total, 2500.0)
        self.assertTrue(appt.is_charged)

    def test_charged_to_room_lands_on_the_folio(self):
        booking = self._make_booking(package=self.package)
        booking.action_confirm()
        appt = self._make_spa_booking(booking=booking, start=datetime.combine(
            self.saturday, datetime.min.time()
        ).replace(hour=15))
        appt.action_confirm()
        appt.action_start()
        appt.action_done()

        self.assertTrue(appt.is_charged)
        self.assertEqual(appt.state, 'done')
        line = appt.folio_line_ids
        self.assertTrue(line, "Charging to the room must write a folio line")
        self.assertEqual(line.charge_type, 'spa')
        self.assertEqual(line.price_total, 2500.0)

    def test_package_entitlement_zeroes_the_bill(self):
        """A complimentary treatment must actually cost nothing, not 100% off."""
        package = self.env['hotel.package'].create({
            'name': 'Spa Package',
            'property_id': self.property.id,
            'price_mode': 'included',
            'line_ids': [(0, 0, {
                'product_id': self.spa_product.id,
                'name': 'Massage',
                'qty_basis': 'per_stay',
                'quantity': 1,
                'day_rule': 'once',
                'discount_percent': 100.0,
            })],
        })
        booking = self._make_booking(package=package)
        booking.action_confirm()
        appt = self._make_spa_booking(
            booking=booking,
            start=datetime.combine(self.saturday, datetime.min.time()).replace(hour=15),
        )
        appt.action_confirm()
        self.assertTrue(appt.entitlement_id, "The package's line should be claimed")
        self.assertEqual(appt.billable_quantity, 0.0)

        appt.action_start()
        appt.action_done()
        self.assertTrue(appt.is_charged)
        self.assertFalse(
            appt.folio_line_ids,
            "Fully covered by the package: nothing should be invoiced",
        )
        self.assertEqual(appt.entitlement_id.state, 'used')

    def test_cannot_cancel_once_billed(self):
        appt = self._make_spa_booking(partner=self.walk_in_partner)
        appt.settlement = 'now'  # no booking_id: cannot charge to a room
        appt.action_confirm()
        appt.action_start()
        appt.action_done()
        with self.assertRaises(UserError):
            appt.action_cancel()


@tagged('post_install', '-at_install')
class TestActivityTicket(HotelCommon):
    """Amusement rides and excursion tickets: quantity-based, not appointment-based."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.activity_product = cls.env['product.product'].create({
            'name': 'Test Kayaking', 'type': 'service', 'list_price': 800.0,
            'taxes_id': [(5, 0, 0)],
        })
        cls.ticket_type = cls.env['hotel.activity.ticket.type'].create({
            'name': 'Test Sea Kayaking',
            'property_id': cls.property.id,
            'category': 'adventure',
            'price': 800.0,
            'product_id': cls.activity_product.id,
        })
        cls.walk_in_partner = cls.env['res.partner'].create({
            'name': 'Day Visitor',
        })

    def _make_ticket(self, quantity=1, booking=None, partner=None):
        return self.env['hotel.activity.ticket'].create({
            'ticket_type_id': self.ticket_type.id,
            'property_id': self.property.id,
            'booking_id': booking.id if booking else False,
            'partner_id': partner.id if partner else False,
            'activity_date': self.saturday,
            'quantity': quantity,
        })

    def test_needs_a_stay_or_a_customer(self):
        with self.assertRaises(ValidationError):
            self.env['hotel.activity.ticket'].create({
                'ticket_type_id': self.ticket_type.id,
                'property_id': self.property.id,
                'activity_date': self.saturday,
                'booking_id': False,
                'partner_id': False,
            })

    def test_confirm_cuts_a_ticket_code_and_settles(self):
        ticket = self._make_ticket(quantity=2, partner=self.walk_in_partner)
        ticket.settlement = 'now'
        ticket.action_confirm()
        self.assertTrue(ticket.ticket_code)
        self.assertTrue(ticket.is_charged)
        self.assertEqual(ticket.invoice_id.amount_total, 1600.0)

    def test_redeem_requires_confirmed_first(self):
        ticket = self._make_ticket(partner=self.walk_in_partner)
        with self.assertRaises(UserError):
            ticket.action_redeem()
        ticket.settlement = 'now'
        ticket.action_confirm()
        ticket.action_redeem()
        self.assertEqual(ticket.state, 'redeemed')
        with self.assertRaises(UserError):
            ticket.action_redeem()

    def test_partial_entitlement_covers_some_tickets_not_all(self):
        """Package covers one ticket per adult; two adults buy three tickets."""
        package = self.env['hotel.package'].create({
            'name': 'Kayak Package',
            'property_id': self.property.id,
            'price_mode': 'included',
            'line_ids': [(0, 0, {
                'product_id': self.activity_product.id,
                'name': 'Kayaking',
                'qty_basis': 'per_adult',
                'quantity': 1,
                'day_rule': 'once',
                'discount_percent': 100.0,
            })],
        })
        booking = self._make_booking(package=package, adults=2)
        booking.action_confirm()
        ticket = self._make_ticket(quantity=3, booking=booking)
        ticket.action_confirm()

        self.assertEqual(ticket.covered_at_confirm, 2)
        self.assertEqual(ticket.billable_quantity, 1)
        self.assertTrue(ticket.is_charged)
        line = ticket.folio_line_ids
        self.assertTrue(line)
        self.assertEqual(line.quantity, 1)
        self.assertEqual(line.price_total, 800.0)

    def test_cannot_cancel_once_billed(self):
        ticket = self._make_ticket(partner=self.walk_in_partner)
        ticket.settlement = 'now'
        ticket.action_confirm()
        with self.assertRaises(UserError):
            ticket.action_cancel()
