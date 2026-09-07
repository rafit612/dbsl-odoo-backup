# -*- coding: utf-8 -*-
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import HotelCommon


@tagged('post_install', '-at_install')
class TestCheckOutGate(HotelCommon):
    """An unpaid balance blocks check-out; only a manager can override it.

    The gate lives in the wizard (`hotel.check.out`), not on
    `hotel.booking._do_check_out` itself — that method is also the internal
    step a confirmed checkout uses to actually move state, and gating it there
    would block the wizard's own confirmed path along with everything else.
    The wizard is the only user-facing door to checking out (the booking's
    own "Check Out" button always opens it), so gating there is gating the
    real thing without touching the lower-level primitive other code relies on.
    """

    def _checked_in_booking(self):
        booking = self._make_booking()
        booking.action_confirm()
        booking.action_check_in()
        return booking

    def _wizard_for(self, booking, **vals):
        return self.env['hotel.check.out'].create({
            'booking_id': booking.id,
            **vals,
        })

    def _manager(self):
        return self.env['res.users'].create({
            'name': 'Gate Manager', 'login': 'gate_manager',
            'group_ids': [(6, 0, [
                self.env.ref('base.group_user').id,
                self.env.ref(
                    'dotbd_hotel_management.group_hotel_manager'
                ).id,
            ])],
        })

    def _front_desk(self):
        return self.env['res.users'].create({
            'name': 'Gate Front Desk', 'login': 'gate_front_desk',
            'group_ids': [(6, 0, [
                self.env.ref('base.group_user').id,
                self.env.ref(
                    'dotbd_hotel_management.group_hotel_front_desk'
                ).id,
            ])],
        })

    def test_unpaid_balance_blocks_checkout(self):
        """A room charge with nothing paid against it must block, not warn."""
        booking = self._checked_in_booking()
        self.assertGreater(
            booking.folio_id.balance_due, 0,
            "Fixture is wrong if nothing is owed yet",
        )
        wizard = self._wizard_for(booking)
        with self.assertRaises(UserError):
            wizard.action_check_out()
        self.assertEqual(
            booking.state, 'checked_in',
            "A refused checkout must not have moved the state machine",
        )

    def test_front_desk_cannot_see_or_use_the_override(self):
        booking = self._checked_in_booking()
        desk = self._front_desk()
        wizard = self._wizard_for(booking)
        self.assertFalse(
            wizard.with_user(desk).can_force_checkout,
            "Front desk must not even be offered the override",
        )

        # Even if the client sent force_checkout=True anyway (a stale form,
        # a hand-crafted request), the server must not honour it.
        wizard.write({'force_checkout': True, 'force_reason': 'trying anyway'})
        with self.assertRaises(UserError):
            wizard.with_user(desk).action_check_out()
        self.assertEqual(booking.state, 'checked_in')

    def test_manager_can_override_with_a_reason(self):
        booking = self._checked_in_booking()
        manager = self._manager()
        wizard = self._wizard_for(
            booking, force_checkout=True, create_invoice=False,
            force_reason='Corporate account, billed on terms',
        )
        self.assertTrue(wizard.with_user(manager).can_force_checkout)
        wizard.with_user(manager).action_check_out()
        self.assertEqual(booking.state, 'checked_out')

    def test_manager_override_without_a_reason_still_refuses(self):
        """Ticking the box is not enough — the reason is the point of it."""
        booking = self._checked_in_booking()
        manager = self._manager()
        wizard = self._wizard_for(booking, force_checkout=True)
        with self.assertRaises(UserError):
            wizard.with_user(manager).action_check_out()
        self.assertEqual(booking.state, 'checked_in')

    def test_override_is_recorded_on_the_booking(self):
        booking = self._checked_in_booking()
        manager = self._manager()
        wizard = self._wizard_for(
            booking, force_checkout=True, create_invoice=False,
            force_reason='Guest known to owner',
        )
        wizard.with_user(manager).action_check_out()
        self.assertTrue(
            any('Guest known to owner' in (m.body or '')
                for m in booking.message_ids),
            "The override reason has to survive on the chatter, not just "
            "flash on the wizard and disappear",
        )

    def test_settled_balance_needs_no_override(self):
        """Once the guest has actually paid, checkout is not gated at all.

        `account.payment.register` is the same helper
        `test_cancellation_refund_creates_credit_note` already relies on to
        produce a genuinely reconciled invoice — reused here rather than
        hand-rolling reconciliation, which is exactly the kind of accounting
        plumbing this module leaves to core.
        """
        booking = self._checked_in_booking()
        folio = booking.folio_id
        move = folio.action_create_invoice()
        move.action_post()
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=move.ids,
        ).create({}).action_create_payments()
        folio.invalidate_recordset()
        self.assertLessEqual(
            folio.balance_due, 0.01, "Fixture is wrong if still unpaid",
        )

        wizard = self._wizard_for(booking)
        wizard.action_check_out()
        self.assertEqual(booking.state, 'checked_out')
