# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import HotelCommon


@tagged('post_install', '-at_install')
class TestKeyCard(HotelCommon):

    def _card(self, room_index=0, day_offset=0, **kwargs):
        """A confirmed booking and a card for it.

        Takes a room index and a date offset so two cards in one test do not
        land on the same room for the same nights — the availability guard
        correctly refuses that, and it would look like a card bug.
        """
        booking = kwargs.pop('booking', None)
        if not booking:
            start = self.saturday + timedelta(days=day_offset)
            booking = self._make_booking(
                room=self.rooms[room_index],
                date_from=start,
                date_to=start + timedelta(days=2),
            )
        booking.action_confirm()
        vals = {
            'property_id': self.property.id,
            'booking_id': booking.id,
            'room_id': booking.line_ids[0].room_id.id,
            'valid_from': booking.arrival,
            'valid_until': booking.departure,
        }
        vals.update(kwargs)
        return self.env['hotel.key.card'].create(vals)

    def test_issue_allocates_a_number_and_records_who(self):
        card = self._card()
        self.assertFalse(card.card_number)
        card.action_issue()
        self.assertEqual(card.state, 'issued')
        self.assertTrue(card.card_number)
        self.assertEqual(card.issued_by, self.env.user)
        self.assertTrue(card.issued_at)
        self.assertTrue(
            card.encoder_reference,
            "The encoder job is recorded even without hardware",
        )

    def test_card_number_is_not_guessable_from_another(self):
        first = self._card(room_index=0)
        first.action_issue()
        second = self._card(room_index=1, day_offset=7)
        second.action_issue()
        self.assertNotEqual(first.card_number, second.card_number)
        # Not sequential: a guest reading their own card learns nothing.
        self.assertFalse(
            second.card_number.isdigit() and first.card_number.isdigit()
            and int(second.card_number) == int(first.card_number) + 1
        )

    def test_cannot_issue_twice(self):
        card = self._card()
        card.action_issue()
        with self.assertRaises(UserError):
            card.action_issue()

    def test_validity_must_be_ordered(self):
        booking = self._make_booking()
        booking.action_confirm()
        with self.assertRaises(Exception):
            self.env['hotel.key.card'].create({
                'property_id': self.property.id,
                'room_id': booking.line_ids[0].room_id.id,
                'valid_from': booking.departure,
                'valid_until': booking.arrival,
            })

    def test_room_must_belong_to_the_booking(self):
        booking = self._make_booking()
        booking.action_confirm()
        with self.assertRaises(ValidationError):
            self.env['hotel.key.card'].create({
                'property_id': self.property.id,
                'booking_id': booking.id,
                'room_id': self.rooms[2].id,
                'valid_from': booking.arrival,
                'valid_until': booking.departure,
            })

    def test_lost_card_raises_the_replacement_charge(self):
        """Requirement 21: a lost key becomes a charge on the folio."""
        card = self._card()
        card.action_issue()
        card.action_mark_lost()

        self.assertEqual(card.state, 'lost')
        charge = card.lost_item_charge_id
        self.assertTrue(charge, "A lost card raises a charge")
        self.assertEqual(charge.reason, 'lost')
        self.assertEqual(charge.room_id, card.room_id)
        self.assertIn(card.card_number, charge.description)

    def test_return_closes_the_card(self):
        card = self._card()
        card.action_issue()
        card.action_return()
        self.assertEqual(card.state, 'returned')
        self.assertTrue(card.returned_at)

    def test_expiry_cron_keeps_the_register_honest(self):
        card = self._card()
        card.action_issue()
        # Move the whole window into the past; the CHECK constraint quite
        # rightly refuses an end before its start.
        card.write({
            'valid_from': fields.Datetime.now() - timedelta(days=2),
            'valid_until': fields.Datetime.now() - timedelta(hours=1),
        })
        self.env['hotel.key.card']._cron_expire_cards()
        self.assertEqual(
            card.state, 'expired',
            "A card past its window should not still read as live",
        )

    def test_encoder_payload_carries_what_a_lock_needs(self):
        import json
        card = self._card()
        card.card_number = 'ABCD1234'
        payload = json.loads(card._encoder_payload())
        self.assertEqual(payload['card_number'], 'ABCD1234')
        self.assertEqual(payload['room'], card.room_id.name)
        self.assertTrue(payload['valid_from'])
        self.assertTrue(payload['valid_until'])
