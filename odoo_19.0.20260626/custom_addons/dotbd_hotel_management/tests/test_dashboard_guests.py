# -*- coding: utf-8 -*-
from datetime import date, timedelta

from odoo.tests import tagged

from .common import HotelCommon


@tagged('post_install', '-at_install')
class TestDashboardGuestStats(HotelCommon):
    """Guest headcounts, cancellations and refunds on the dashboard.

    These read "what actually happened today" (actual_checkin/checkout,
    cancelled_on, a posted credit note's invoice_date), not "what the plan
    for today was" — the existing arrivals/departures tiles already cover
    the plan, and conflating the two would make a no-show look identical to
    a guest who really walked in.
    """

    def _stats(self):
        return self.env['hotel.dashboard'].get_dashboard_data(self.property.id)

    def test_checked_in_and_out_today_count_guests_not_bookings(self):
        booking = self._make_booking(adults=2, children=1, child_ages=(8,))
        booking.action_confirm()
        booking.action_check_in()
        data = self._stats()
        self.assertEqual(data['guests']['checked_in_today_guests'], 3)
        self.assertEqual(data['guests']['checked_out_today_guests'], 0)

        booking._do_check_out()
        data = self._stats()
        self.assertEqual(data['guests']['checked_out_today_guests'], 3)

    def test_a_confirmed_booking_not_checked_in_does_not_count(self):
        booking = self._make_booking()
        booking.action_confirm()
        data = self._stats()
        self.assertEqual(data['guests']['checked_in_today_guests'], 0)

    def test_cancellation_sets_cancelled_today_and_total(self):
        booking = self._make_booking()
        booking.action_confirm()
        wizard = self.env['hotel.booking.cancel'].create({
            'booking_id': booking.id,
            'reason': 'guest_request',
            'note': 'Guest called to cancel',
            'refund_percent': 0.0,
        })
        wizard.action_cancel_booking()
        self.assertTrue(booking.cancelled_on)
        data = self._stats()
        self.assertEqual(data['guests']['cancelled_today'], 1)
        self.assertEqual(data['guests']['cancelled_total'], 1)

    def test_posted_refund_shows_up_today_but_a_draft_one_does_not(self):
        booking = self._make_booking()
        booking.action_request_deposit()
        invoice = booking.invoice_ids
        invoice.action_post()
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=invoice.ids,
        ).create({}).action_create_payments()

        wizard = self.env['hotel.booking.cancel'].create({
            'booking_id': booking.id,
            'reason': 'guest_request',
            'note': 'Guest called to cancel',
            'refund_percent': 50.0,
        })
        wizard.action_cancel_booking()
        credit_note = booking.invoice_ids.filtered(
            lambda m: m.move_type == 'out_refund'
        )
        self.assertTrue(credit_note)

        data = self._stats()
        self.assertEqual(data['money']['refunds_today_count'], 0,
                          "A draft credit note is not money out the door yet")

        credit_note.action_post()
        data = self._stats()
        self.assertEqual(data['money']['refunds_today_count'], 1)
        self.assertAlmostEqual(
            data['money']['refunds_today_amount'], credit_note.amount_total, 2,
        )

    def test_arrivals_tomorrow(self):
        tomorrow = date.today() + timedelta(days=1)
        booking = self._make_booking(
            date_from=tomorrow, date_to=tomorrow + timedelta(days=2),
        )
        booking.action_confirm()
        data = self._stats()
        self.assertEqual(data['guests']['arrivals_tomorrow'], 1)
        self.assertEqual(data['tomorrow'], tomorrow.isoformat())
