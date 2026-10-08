# -*- coding: utf-8 -*-
from datetime import datetime, timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tools.binary import BinaryBytes
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestOutboundQueue(TransactionCase):

    def test_single_call_is_safe_default_and_parallel_slots_are_bounded(self):
        company = self.env['res.company'].create({
            'name': 'Outbound Queue Test Company',
            'currency_id': self.env.company.currency_id.id,
        })
        self.assertEqual(company.dotbd_voip_outbound_max_parallel, 1)
        outbound = self.env['dotbd.voip.outbound.call']
        now = fields.Datetime.now()
        self.assertEqual(outbound._outbound_dispatch_slots(company, now), 1)

        outbound.create({
            'name': 'Queue test active call', 'company_id': company.id,
            'phone_number': '+8801555555555', 'event_type': 'sale_lifecycle',
            'event_key': 'queue-test-active-call', 'state': 'sent',
            'call_started': now - timedelta(minutes=1),
        })
        self.assertEqual(outbound._outbound_dispatch_slots(company, now), 0)

        company.dotbd_voip_outbound_max_parallel = 4
        self.assertEqual(outbound._outbound_dispatch_slots(company, now), 3)
        self.assertEqual(outbound._outbound_dispatch_slots(
            company, now + timedelta(hours=4)), 4)

    def test_company_rejects_invalid_queue_values(self):
        with self.assertRaises(ValidationError):
            self.env['res.company'].create({
                'name': 'Invalid Outbound Queue Company',
                'currency_id': self.env.company.currency_id.id,
                'dotbd_voip_outbound_max_parallel': 0,
            })

    def test_spoken_quote_and_appointment_confirmation_save_without_vapi(self):
        company = self.env.company
        company.write({
            'dotbd_voip_outbound_call_provider': 'asterisk',
            'dotbd_voip_outbound_quote_voice_confirmation': True,
            'dotbd_voip_outbound_appointment_voice_confirmation': True,
        })
        self.assertTrue(company.dotbd_voip_outbound_quote_voice_confirmation)
        self.assertTrue(company.dotbd_voip_outbound_appointment_voice_confirmation)

    def test_outbound_variant_summary_names_each_attribute(self):
        color = self.env['product.attribute'].create({'name': 'Test Color', 'create_variant': 'always'})
        size = self.env['product.attribute'].create({'name': 'Test Size', 'create_variant': 'always'})
        navy = self.env['product.attribute.value'].create({'name': 'Navy', 'attribute_id': color.id})
        medium = self.env['product.attribute.value'].create({'name': 'M', 'attribute_id': size.id})
        template = self.env['product.template'].create({
            'name': 'Variant summary shirt', 'type': 'consu', 'sale_ok': True,
            'list_price': 25, 'company_id': self.env.company.id,
            'attribute_line_ids': [
                (0, 0, {'attribute_id': color.id, 'value_ids': [(6, 0, navy.ids)]}),
                (0, 0, {'attribute_id': size.id, 'value_ids': [(6, 0, medium.ids)]}),
            ],
        })
        variant = template.product_variant_id
        partner = self.env['res.partner'].create({'name': 'Variant summary customer'})
        order = self.env['sale.order'].create({
            'partner_id': partner.id,
            'order_line': [(0, 0, {'product_id': variant.id, 'product_uom_qty': 1})],
        })
        job = self.env['dotbd.voip.outbound.call'].create({
            'name': order.name, 'company_id': self.env.company.id, 'partner_id': partner.id,
            'phone_number': '+8801555555555', 'event_type': 'sale_lifecycle',
            'source_ref': f'sale.order,{order.id}', 'event_key': f'variant-summary-{order.id}',
        })
        summary = job._order_items_summary(order)
        self.assertIn('Test Color: Navy', summary)
        self.assertIn('Test Size: M', summary)

    def _interactive_quote_job(self):
        company = self.env.company
        company.dotbd_voip_outbound_quote_voice_confirmation = True
        partner = self.env['res.partner'].create({
            'name': 'Interactive quotation test', 'phone': '+8801555555555',
        })
        order = self.env['sale.order'].create({'partner_id': partner.id})
        return self.env['dotbd.voip.outbound.call'].create({
            'name': order.name, 'company_id': company.id, 'partner_id': partner.id,
            'phone_number': partner.phone, 'event_type': 'sale_lifecycle',
            'source_ref': f'sale.order,{order.id}', 'event_key': f'interactive-primary-{order.id}',
            'quotation_decision': 'pending', 'state': 'ready',
        })

    def test_interactive_quote_uses_gemini_pbx_before_vapi(self):
        job = self._interactive_quote_job()
        with patch.object(type(job), '_ensure_live_model_ready', return_value=True), \
                patch.object(type(job), '_originate_asterisk', return_value='gemini-live') as pbx, \
                patch.object(type(job), '_originate_vapi_only') as vapi:
            self.assertEqual(job._originate(), 'gemini-live')
        pbx.assert_called_once_with()
        vapi.assert_not_called()

    def test_interactive_quote_uses_vapi_only_when_gemini_route_is_unavailable(self):
        job = self._interactive_quote_job()
        with patch.object(type(job), '_ensure_live_model_ready', side_effect=UserError('Gemini unavailable')), \
                patch.object(type(job), '_originate_asterisk') as pbx, \
                patch.object(type(job), '_originate_vapi_only', return_value='vapi-fallback') as vapi:
            self.assertEqual(job._originate(), 'vapi-fallback')
        pbx.assert_not_called()
        vapi.assert_called_once_with()

    def test_outbound_window_defers_after_hours_and_honors_boundaries(self):
        company = self.env.company
        outbound = self.env['dotbd.voip.outbound.call']
        # 09:59 Asia/Dhaka is 03:59 UTC; next opening is 10:00 local.
        is_open, next_open, timezone = outbound._outbound_window(
            company, datetime(2026, 10, 2, 3, 59))
        self.assertFalse(is_open)
        self.assertEqual(next_open, datetime(2026, 10, 2, 4, 0))
        self.assertEqual(timezone.zone, 'Asia/Dhaka')
        self.assertTrue(outbound._outbound_window(company, datetime(2026, 10, 2, 4, 0))[0])
        # 21:00 local is closed and rolls to the next day's 10:00 opening.
        is_open, next_open, _timezone = outbound._outbound_window(
            company, datetime(2026, 10, 2, 15, 0))
        self.assertFalse(is_open)
        self.assertEqual(next_open, datetime(2026, 10, 3, 4, 0))

        job = outbound.create({
            'name': 'Night quotation', 'company_id': company.id,
            'phone_number': '+8801555555555', 'event_type': 'sale_lifecycle',
            'event_key': 'night-quotation-window-test', 'state': 'queued',
        })
        self.assertTrue(job._defer_outside_call_window(datetime(2026, 10, 2, 15, 0)))
        self.assertEqual(job.scheduled_at, datetime(2026, 10, 3, 4, 0))
        self.assertIn('Outside AI calling hours', job.pending_reason)
        self.assertTrue(any('Outside AI calling hours' in (message.body or '')
                            for message in job.message_ids))

    def test_outbound_overnight_window_and_force_bypass(self):
        company = self.env.company
        company.write({'dotbd_voip_outbound_start_hour': 22.0,
                       'dotbd_voip_outbound_end_hour': 6.0})
        outbound = self.env['dotbd.voip.outbound.call']
        self.assertTrue(outbound._outbound_window(company, datetime(2026, 10, 2, 18, 0))[0])
        self.assertFalse(outbound._outbound_window(company, datetime(2026, 10, 2, 12, 0))[0])
        job = outbound.create({
            'name': 'Forced night call', 'company_id': company.id,
            'phone_number': '+8801555555555', 'event_type': 'sale_lifecycle',
            'event_key': 'forced-night-call-test', 'state': 'ready',
            'audio_binary': BinaryBytes(b'RIFFtest', filename='test.wav'),
        })
        job.action_force_send()
        self.assertTrue(job.force_send)
        self.assertFalse(job._defer_outside_call_window(datetime(2026, 10, 2, 12, 0)))

    def test_draft_quotation_voice_script_reads_discount_and_line_note(self):
        company = self.env.company
        country = self.env['res.country'].search([('code', '=', 'BD')], limit=1)
        company.write({'country_id': country.id, 'dotbd_voip_outbound_call_provider': 'asterisk',
                       'dotbd_voip_outbound_quote_voice_confirmation': True,
                       'dotbd_voip_ai_secondary_name': 'রাফি'})
        partner = self.env['res.partner'].create({'name': 'Quotation Voice Test', 'lang': 'bn_BD'})
        product = self.env['product.product'].create({
            'name': 'Quotation Voice Product', 'type': 'service', 'sale_ok': True,
            'list_price': 100, 'company_id': company.id,
        })
        order = self.env['sale.order'].create({
            'partner_id': partner.id, 'company_id': company.id,
            'order_line': [(0, 0, {
                'product_id': product.id, 'name': 'Quotation Voice Product - customer note included',
                'product_uom_qty': 1, 'product_uom_id': product.uom_id.id,
                'price_unit': 100, 'discount': 10,
            }), (0, 0, {
                'name': 'Metal Trade module for Odoo 19', 'product_uom_qty': 1,
                'product_uom_id': product.uom_id.id, 'price_unit': 75,
            })],
        })
        discount_product = self.env['product.product'].create({
            'name': 'Discount', 'type': 'service', 'sale_ok': True,
            'list_price': -10, 'company_id': company.id,
        })
        order.write({'order_line': [(0, 0, {
            'product_id': discount_product.id, 'name': 'Discount',
            'product_uom_qty': 1, 'product_uom_id': discount_product.uom_id.id,
            'price_unit': -10,
        })]})
        job = self.env['dotbd.voip.outbound.call'].create({
            'name': order.name, 'company_id': company.id, 'partner_id': partner.id,
            'phone_number': '01715555555', 'event_type': 'sale_lifecycle',
            'source_ref': f'sale.order,{order.id}', 'event_key': 'voice-quote-detail-test',
            'quotation_decision': 'pending',
        })
        script = job._call_script()
        self.assertIn('customer note included', script)
        self.assertIn('10% discount', script)
        self.assertIn('Metal Trade module for Odoo 19', script)
        self.assertNotIn('unnamed product', script)
        self.assertNotIn('1 Units Discount', script)
        self.assertIn('ছাড়ের আগে', script)
        self.assertIn(job._order_discount_summary(order)['discount'], script)
        self.assertIn('ছাড়ের পরে', script)
        self.assertIn('Quotation Voice Test, আমি', script)
        self.assertIn('হ্যাঁ', script)

    def test_live_quote_decision_requires_clear_final_customer_yes_or_no(self):
        outbound = self.env['dotbd.voip.outbound.call']
        self.assertEqual(outbound._live_decision_from_transcript(
            'AI: আপনি কি quotation S00006 নিশ্চিত করবেন? হ্যাঁ বা না বলুন.\nCustomer: আমার discount কত?'),
            'review')
        self.assertEqual(outbound._live_decision_from_transcript(
            'AI: আপনি কি quotation S00006 নিশ্চিত করবেন? হ্যাঁ বা না বলুন.\nCustomer: হ্যাঁ'),
            'confirmed')
        self.assertEqual(outbound._live_decision_from_transcript(
            'AI: আপনি কি quotation S00006 নিশ্চিত করবেন? হ্যাঁ বা না বলুন.\nCustomer: না'),
            'cancelled')
        self.assertEqual(outbound._live_decision_from_transcript(
            'AI: আপনি কি quotation S00006 নিশ্চিত করবেন? হ্যাঁ বা না বলুন.\n'
            'Customer: আমি ওই অর্ডারটি ক্যানসেল করতে চাই।'), 'cancelled')
        self.assertEqual(outbound._live_decision_from_transcript(
            'AI: আপনি কি quotation S00006 নিশ্চিত করবেন? হ্যাঁ বা না বলুন.\n'
            'Customer: আমি quotation confirm করব না।'), 'review')
        self.assertEqual(outbound._live_decision_from_transcript('Customer: হ্যাঁ'), 'review')

    def test_international_bangladesh_prefix_overrides_english_contact_locale(self):
        job = self.env['dotbd.voip.outbound.call'].create({
            'name': 'Bangladesh language detection', 'company_id': self.env.company.id,
            'partner_id': self.env['res.partner'].create({'name': 'English Locale', 'lang': 'en_US'}).id,
            'phone_number': '+8801555555555', 'event_type': 'sale_lifecycle',
            'event_key': 'country-prefix-language-test', 'state': 'ready',
        })
        self.assertEqual(job._call_language(), 'bn')

    def test_clear_appointment_voice_no_archives_event_and_posts_chatter(self):
        if 'calendar.event' not in self.env:
            self.skipTest('Calendar is not installed')
        company = self.env.company
        company.write({'dotbd_voip_outbound_call_provider': 'vapi',
                       'dotbd_voip_outbound_appointment_voice_confirmation': True,
                       'dotbd_voip_enable_recording': False})
        partner = self.env['res.partner'].create({'name': 'Appointment Voice Test'})
        start = fields.Datetime.now() + timedelta(days=1)
        event = self.env['calendar.event'].create({
            'name': 'Appointment voice decline test', 'start': start,
            'stop': start + timedelta(minutes=30), 'user_id': self.env.user.id,
            'partner_ids': [(4, partner.id)],
        })
        job = self.env['dotbd.voip.outbound.call'].create({
            'name': event.name, 'company_id': company.id, 'partner_id': partner.id,
            'phone_number': '01715555555', 'event_type': 'appointment_confirmation',
            'source_ref': f'calendar.event,{event.id}', 'event_key': 'voice-appointment-no-test',
            'appointment_decision': 'pending', 'state': 'completed',
        })
        job._apply_appointment_voice_decision({'messages': [
            {'role': 'user', 'message': 'No, cancel it.'},
        ]})
        self.assertEqual(job.appointment_decision, 'cancelled')
        self.assertFalse(event.active)
        self.assertTrue(any('declined' in (message.body or '').lower()
                            for message in event.message_ids))

    def test_cancelled_outbound_call_can_be_restored(self):
        job = self.env['dotbd.voip.outbound.call'].create({
            'name': 'Restore cancelled test', 'phone_number': '+8801555555555',
            'event_type': 'sale_lifecycle', 'event_key': 'restore-cancelled-test',
            'state': 'cancelled',
        })
        job.action_restore_to_queue()
        self.assertEqual(job.state, 'queued')
        self.assertFalse(job.force_send)
        self.assertTrue(any('restored this cancelled call' in (message.body or '').lower()
                            for message in job.message_ids))

    def test_manual_retry_requeues_failed_call_without_forcing_hours(self):
        job = self.env['dotbd.voip.outbound.call'].create({
            'name': 'Retry failed test', 'phone_number': '+8801555555555',
            'event_type': 'sale_lifecycle', 'event_key': 'manual-retry-test',
            'state': 'failed', 'last_error': 'temporary provider failure',
        })
        job.action_retry()
        self.assertEqual(job.state, 'queued')
        self.assertFalse(job.force_send)
        self.assertFalse(job.last_error)
        self.assertTrue(job.scheduled_at)
        self.assertTrue(any('calling-hours schedule still applies' in (message.body or '').lower()
                            for message in job.message_ids))

    def test_manual_done_removes_job_from_retryable_outbound_states(self):
        job = self.env['dotbd.voip.outbound.call'].create({
            'name': 'Manual completion test', 'phone_number': '+8801555555555',
            'event_type': 'sale_lifecycle', 'event_key': 'manual-done-test',
            'state': 'queued',
        })
        job.action_done()
        self.assertEqual(job.state, 'done')
        self.assertFalse(job.filtered(lambda record: record.state in ('queued', 'ready', 'failed')))
