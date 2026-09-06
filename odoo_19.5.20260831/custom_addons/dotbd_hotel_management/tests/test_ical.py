# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import HotelCommon


@tagged('post_install', '-at_install')
class TestIcal(HotelCommon):
    """Availability exchange.

    The export is asserted on its content rather than on "it produced a
    string": a calendar that parses but reports the wrong nights is worse than
    no calendar at all, because it oversells rooms silently.
    """

    def setUp(self):
        super().setUp()
        self.channel = self.env['hotel.ical.channel'].create({
            'name': 'Test Export',
            'property_id': self.property.id,
            'room_type_id': self.room_type.id,
            'direction': 'export',
        })

    def test_export_marks_booked_nights(self):
        booking = self._make_booking()
        booking.action_confirm()

        ics = self.channel.build_ical()
        self.assertIn('BEGIN:VCALENDAR', ics)
        self.assertIn('END:VCALENDAR', ics)
        self.assertIn('BEGIN:VEVENT', ics)
        self.assertIn(
            f'DTSTART;VALUE=DATE:{self.saturday.strftime("%Y%m%d")}', ics,
        )
        self.assertIn(
            f'DTEND;VALUE=DATE:{self.monday_after.strftime("%Y%m%d")}', ics,
            "DTEND is exclusive, which is exactly how a hotel night works",
        )
        self.assertTrue(
            ics.endswith('\r\n'), "iCalendar lines end CRLF",
        )

    def test_export_ignores_a_draft_booking(self):
        """A speculative booking must not take a room off sale elsewhere."""
        self._make_booking()
        self.assertNotIn('BEGIN:VEVENT', self.channel.build_ical())

    def test_export_includes_blocks_with_inclusive_end(self):
        block = self.env['hotel.room.block'].create({
            'room_id': self.rooms[0].id,
            'date_from': self.saturday,
            'date_to': self.saturday + timedelta(days=2),
            'reason': 'maintenance',
        })
        block.action_activate()
        ics = self.channel.build_ical()
        self.assertIn(
            f'DTEND;VALUE=DATE:{(self.saturday + timedelta(days=3)).strftime("%Y%m%d")}',
            ics,
            "A block's last day is inclusive, so DTEND is one day later",
        )

    def test_feed_url_only_for_export(self):
        self.assertTrue(self.channel.feed_url)
        self.assertIn(self.channel.access_token, self.channel.feed_url)

    def test_import_requires_a_target_room(self):
        with self.assertRaises(ValidationError):
            self.env['hotel.ical.channel'].create({
                'name': 'Bad Import',
                'property_id': self.property.id,
                'room_type_id': self.room_type.id,
                'direction': 'import',
                'source_url': 'https://example.invalid/cal.ics',
            })

    def test_parse_all_day_events(self):
        payload = (
            "BEGIN:VCALENDAR\r\n"
            "BEGIN:VEVENT\r\n"
            "UID:remote-1\r\n"
            "DTSTART;VALUE=DATE:20990102\r\n"
            "DTEND;VALUE=DATE:20990105\r\n"
            "SUMMARY:Reserved\r\n"
            "END:VEVENT\r\n"
            "END:VCALENDAR\r\n"
        )
        periods = self.channel._parse_events(payload)
        self.assertEqual(len(periods), 1)
        start, end, uid = periods[0]
        self.assertEqual(start.isoformat(), '2099-01-02')
        self.assertEqual(
            end.isoformat(), '2099-01-04',
            "The exclusive DTEND becomes an inclusive last night",
        )
        self.assertEqual(uid, 'remote-1')

    def test_parse_handles_folded_lines_and_timestamps(self):
        payload = (
            "BEGIN:VCALENDAR\r\n"
            "BEGIN:VEVENT\r\n"
            "UID:very-long-remote-identifier-that-the-far-end\r\n"
            " -decided-to-fold\r\n"
            "DTSTART:20990210T140000Z\r\n"
            "DTEND:20990212T100000Z\r\n"
            "END:VEVENT\r\n"
            "END:VCALENDAR\r\n"
        )
        periods = self.channel._parse_events(payload)
        self.assertEqual(len(periods), 1)
        self.assertEqual(periods[0][0].isoformat(), '2099-02-10')
        self.assertEqual(
            periods[0][1].isoformat(), '2099-02-11',
            "A timestamped DTEND still yields an inclusive last night",
        )
        self.assertEqual(
            periods[0][2],
            'very-long-remote-identifier-that-the-far-end-decided-to-fold',
            "The folded UID is rejoined without the continuation space",
        )

    def test_import_creates_updates_and_releases_blocks(self):
        """A sync must reconcile, not accumulate."""
        importer = self.env['hotel.ical.channel'].create({
            'name': 'Test Import',
            'property_id': self.property.id,
            'room_type_id': self.room_type.id,
            'direction': 'import',
            'source_url': 'https://example.invalid/cal.ics',
            'room_id': self.rooms[2].id,
        })
        first = self.saturday + timedelta(days=40)

        created, removed = importer._apply_periods([
            (first, first + timedelta(days=2), 'remote-a'),
        ])
        self.assertEqual((created, removed), (1, 0))
        block = self.env['hotel.room.block'].search([
            ('ical_channel_id', '=', importer.id),
        ])
        self.assertEqual(len(block), 1)
        self.assertEqual(block.room_id, self.rooms[2])
        self.assertEqual(block.state, 'active')

        # The far end shifts the same reservation: update, do not duplicate.
        created, removed = importer._apply_periods([
            (first + timedelta(days=1), first + timedelta(days=3), 'remote-a'),
        ])
        self.assertEqual((created, removed), (0, 0))
        block = self.env['hotel.room.block'].search([
            ('ical_channel_id', '=', importer.id),
        ])
        self.assertEqual(len(block), 1, "A moved reservation updates its block")
        self.assertEqual(block.date_from, first + timedelta(days=1))

        # The reservation is cancelled at their end: release the room.
        created, removed = importer._apply_periods([])
        self.assertEqual(removed, 1)
        self.assertFalse(self.env['hotel.room.block'].search([
            ('ical_channel_id', '=', importer.id),
        ]))

    def test_imported_block_hides_the_room(self):
        importer = self.env['hotel.ical.channel'].create({
            'name': 'Test Import 2',
            'property_id': self.property.id,
            'room_type_id': self.room_type.id,
            'direction': 'import',
            'source_url': 'https://example.invalid/cal.ics',
            'room_id': self.rooms[1].id,
        })
        start = self.saturday + timedelta(days=60)
        importer._apply_periods([(start, start + timedelta(days=1), 'x')])

        free = self.env['hotel.room']._get_available(
            self.property.id, start, start + timedelta(days=1),
        )
        self.assertNotIn(
            self.rooms[1], free,
            "A stay sold on another channel takes the room off sale here too",
        )

    def test_import_refuses_a_non_http_url(self):
        importer = self.env['hotel.ical.channel'].create({
            'name': 'Test Import 3',
            'property_id': self.property.id,
            'room_type_id': self.room_type.id,
            'direction': 'import',
            'source_url': 'file:///etc/passwd',
            'room_id': self.rooms[1].id,
        })
        from odoo.exceptions import UserError
        with self.assertRaises(UserError):
            importer._fetch(importer.source_url)
