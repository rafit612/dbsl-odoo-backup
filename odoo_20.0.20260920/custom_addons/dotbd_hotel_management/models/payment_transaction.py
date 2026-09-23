# -*- coding: utf-8 -*-
import logging

from odoo import models

_logger = logging.getLogger(__name__)


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    def _post_process(self):
        """Confirm a reservation once its deposit has actually been paid.

        The deposit is collected through the standard invoice payment flow, so
        the reliable signal is a settled transaction on the deposit invoice
        rather than a redirect back from the provider. A guest who closes the
        browser tab still gets their room held; a guest whose card is declined
        does not.
        """
        super()._post_process()

        done = self.filtered(lambda tx: tx.state == 'done')
        if not done:
            return

        invoices = done.mapped('invoice_ids')
        if not invoices:
            return

        self._post_process_spa_and_activities(invoices)

        bookings = self.env['hotel.booking'].sudo().search([
            ('invoice_ids', 'in', invoices.ids),
            ('state', '=', 'pending_payment'),
        ])
        for booking in bookings:
            # Recomputed rather than trusted from the transaction amount: a
            # partial payment must not hold the room.
            booking.invalidate_recordset(['amount_paid', 'deposit_paid'])
            if not booking.deposit_paid:
                booking.message_post(body=self.env._(
                    "A payment was received but the deposit of %(needed)s is "
                    "not yet covered. The rooms are still not held.",
                    needed=booking.deposit_amount,
                ))
                continue
            try:
                booking.action_confirm()
                _logger.info(
                    "Hotel booking %s confirmed after deposit payment.",
                    booking.name,
                )
                booking._hotel_send_notification(
                    'payment_received', booking.property_id,
                    email_to=booking.guest_email,
                    mobile_to=booking.guest_mobile,
                )
            except Exception:
                # A room taken while the guest was paying must not break the
                # payment flow. Staff are asked to sort it out instead.
                _logger.exception(
                    "Could not auto-confirm hotel booking %s after payment.",
                    booking.name,
                )
                booking.activity_schedule(
                    'mail.mail_activity_data_todo',
                    summary=self.env._(
                        "Deposit paid but the booking could not be confirmed "
                        "automatically. Check room availability."
                    ),
                    user_id=booking.user_id.id or self.env.uid,
                )

    def _post_process_spa_and_activities(self, invoices):
        """Log payment on a standalone spa appointment or activity ticket.

        Unlike a room deposit, these are already fully committed the moment
        the invoice is raised (the appointment is confirmed, the e-ticket's
        code is already cut) — nothing here needs to *create* a booking, only
        note that a day visitor with no portal account actually paid.
        """
        SpaBooking = self.env['hotel.spa.booking'].sudo()
        bookings = SpaBooking.search([('invoice_id', 'in', invoices.ids)])
        for booking in bookings:
            booking.message_post(body=self.env._(
                "Payment received online for this appointment."
            ))

        Ticket = self.env['hotel.activity.ticket'].sudo()
        tickets = Ticket.search([('invoice_id', 'in', invoices.ids)])
        for ticket in tickets:
            ticket.message_post(body=self.env._(
                "Payment received online for this ticket."
            ))
