# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo.tests import tagged

from .common import HotelCommon


@tagged('post_install', '-at_install')
class TestReports(HotelCommon):
    """Render every report the module ships.

    Nothing else in the suite touches them, which is how all six shipped
    broken: `t-field` on a `<td>` is an unconditional `AssertionError` in
    19.5's QWeb compiler (`_compile_directive_field`), and a template that is
    never rendered never compiles. Installing cleanly, and even passing every
    other test, says nothing about whether a report can produce a page.

    HTML rather than PDF on purpose: the compile step is what breaks, and
    rendering HTML exercises it without needing wkhtmltopdf on the machine.
    """

    def _render(self, xmlid, records):
        report = self.env['ir.actions.report']._get_report_from_name(
            f'dotbd_hotel_management.{xmlid}'
        )
        html, _ = report._render_qweb_html(
            f'dotbd_hotel_management.{xmlid}', records.ids,
        )
        self.assertTrue(html, f"{xmlid} rendered nothing")
        return html

    def _live_booking(self):
        booking = self._make_booking()
        booking.action_confirm()
        return booking

    def test_reservation_form_renders(self):
        booking = self._live_booking()
        html = self._render('report_reservation_form', booking)
        self.assertIn(booking.guest_name.encode(), html)

    def test_folio_renders(self):
        booking = self._live_booking()
        self.assertTrue(booking.folio_id, "Confirming should raise a folio")
        html = self._render('report_folio', booking.folio_id)
        self.assertIn(booking.folio_id.name.encode(), html)

    def test_arrival_departure_list_renders(self):
        booking = self._live_booking()
        self._render('report_arrival_departure', booking)

    def test_room_amenities_slip_renders(self):
        booking = self._live_booking()
        booking.action_check_in()
        kit = self.env['hotel.kit'].create({
            'name': 'Test Amenities Kit', 'property_id': self.property.id,
            'item_ids': [(0, 0, {
                'product_id': self.product_pool.id, 'name': 'Water',
                'quantity': 2, 'item_type': 'consumable',
            })],
        })
        self.room_type.kit_id = kit
        html = self._render('report_room_amenities_slip', booking)
        self.assertIn(b'Water', html)

    def test_checkout_settlement_renders(self):
        booking = self._live_booking()
        booking.action_check_in()
        booking._do_check_out()
        html = self._render('report_checkout_settlement', booking)
        self.assertIn(booking.guest_name.encode(), html)

    def test_driver_slip_renders(self):
        booking = self._live_booking()
        request = self.env['hotel.transport.request'].create({
            'property_id': self.property.id,
            'booking_id': booking.id,
            'direction': 'pickup',
            'origin': 'Airport',
            'destination': 'Resort',
            'scheduled_at': booking.arrival,
            'scheduled_to': booking.arrival + timedelta(hours=1),
            'product_id': self.product_pool.id,
            'price_per_way': 500.0,
        })
        self._render('report_driver_slip', request)

    def test_housekeeping_sheet_renders(self):
        booking = self._live_booking()
        task = self.env['hotel.housekeeping.task'].create({
            'property_id': self.property.id,
            'room_id': booking.line_ids.room_id.id,
            'task_type': 'checkout_clean',
        })
        self._render('report_housekeeping_sheet', task)

    def test_entitlement_list_renders(self):
        booking = self._make_booking(package=self.package)
        booking.action_confirm()
        entitlements = booking.entitlement_ids
        self.assertTrue(entitlements, "The package should have produced some")
        self._render('report_entitlement_list', entitlements)

    def test_no_template_puts_a_field_on_a_tag_qweb_refuses(self):
        """Guards the whole class, not just the six templates above.

        19.5 refuses `t-field` on table, row, cell and list tags outright —
        the assertion mentions widgets but does not check for one. A future
        template that reintroduces it would only fail when somebody prints,
        so catch it here instead.
        """
        forbidden = ('table', 'tbody', 'thead', 'tfoot', 'tr', 'td',
                     'li', 'ul', 'ol', 'dl', 'dt', 'dd')
        views = self.env['ir.ui.view'].search([
            ('arch_db', 'like', 't-field'),
        ])
        offenders = []
        for view in views:
            if not (view.key or '').startswith('dotbd_hotel_management.'):
                continue
            arch = view.arch_db or ''
            for tag in forbidden:
                for opener in (f'<{tag} ', f'<{tag}\n'):
                    start = 0
                    while (i := arch.find(opener, start)) != -1:
                        end = arch.find('>', i)
                        if end != -1 and 't-field' in arch[i:end]:
                            offenders.append(f'{view.key}: <{tag}>')
                        start = i + 1
        self.assertFalse(
            offenders,
            "t-field must sit on a span inside these tags, not on the tag "
            f"itself: {offenders}",
        )
