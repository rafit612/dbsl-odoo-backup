# -*- coding: utf-8 -*-
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestAiVocabulary(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.Vocabulary = cls.env['dotbd.voip.ai.vocabulary']

    def test_unclear_phrase_is_kept_once_and_counted(self):
        first = self.Vocabulary._note(self.company, 'ফইর', kind='word', language='syl')
        again = self.Vocabulary._note(self.company, ' ফইর! ', kind='word', language='syl')
        self.assertEqual(first, again)
        self.assertEqual(first.hit_count, 2)
        self.assertEqual(first.state, 'new')
        self.assertFalse(self.Vocabulary._note(self.company, '?', kind='word'))

    def test_only_resolved_words_reach_the_assistant(self):
        entry = self.Vocabulary._note(self.company, 'deks', kind='product', language='en')
        self.assertFalse(self.Vocabulary._meaning(self.company, 'deks', language='en'))
        self.assertFalse(self.Vocabulary._glossary(self.company, 'en'))
        with self.assertRaises(UserError):
            entry.action_resolve()
        entry.meaning = 'Customizable Desk'
        entry.action_resolve()
        self.assertEqual(self.Vocabulary._meaning(self.company, 'Deks.', language='en-US'), 'Customizable Desk')
        self.assertIn('"deks" means "Customizable Desk"', self.Vocabulary._glossary(self.company, 'en'))
        # Another language does not get it; "auto" rows apply everywhere.
        self.assertFalse(self.Vocabulary._meaning(self.company, 'deks', language='bn'))
        entry.language = 'auto'
        self.assertEqual(self.Vocabulary._meaning(self.company, 'deks', language='bn'), 'Customizable Desk')

    def test_sound_alike_match_across_scripts(self):
        self.Vocabulary.create({'heard': 'ডেক্স', 'meaning': 'Customizable Desk', 'kind': 'product'})
        self.assertEqual(self.Vocabulary._meaning(self.company, 'deks'), 'Customizable Desk')

    def test_typed_row_with_meaning_is_resolved(self):
        entry = self.Vocabulary.create({'heard': 'gari', 'meaning': 'car', 'language': 'bn'})
        self.assertEqual(entry.state, 'resolved')
        entry.action_ignore()
        self.assertFalse(self.Vocabulary._meaning(self.company, 'gari', language='bn'))

    def test_resolved_name_alias_passes_identity_check(self):
        call = self.env['dotbd.voip.call']
        self.assertFalse(call._dotbd_voip_spoken_name_ok('bablu', 'rafit hossain', self.company))
        noted = self.Vocabulary.search([('heard', '=', 'bablu'), ('kind', '=', 'name')])
        self.assertEqual(noted.state, 'new')
        noted.write({'meaning': 'Rafit'})
        noted.action_resolve()
        self.assertTrue(call._dotbd_voip_spoken_name_ok('bablu', 'rafit hossain', self.company))
        self.assertFalse(call._dotbd_voip_spoken_name_ok('bablu', 'karim uddin', self.company))


@tagged('post_install', '-at_install')
class TestAppointmentCalls(TransactionCase):

    def test_staff_appointment_queues_a_confirmation_call(self):
        """The scan must not crash on Odoo versions without res.partner.mobile."""
        from datetime import timedelta
        from odoo import fields
        company = self.env.company
        company.dotbd_voip_outbound_appointment_confirmation = True
        customer = self.env['res.partner'].create({'name': 'Appointment Customer', 'phone': '01700000123'})
        tag = self.env['calendar.event.type'].create({'name': 'Office Visit'})
        start = fields.Datetime.now() + timedelta(days=1)
        staff = self.env.ref('base.user_admin')
        event = self.env['calendar.event'].with_user(staff).create({
            'name': 'Installation survey', 'start': start, 'stop': start + timedelta(hours=1),
            'location': 'House 12, Road 5', 'categ_ids': [(4, tag.id)],
            'partner_ids': [(4, customer.id), (4, staff.partner_id.id)]})
        self.env.cr.execute(
            "UPDATE calendar_event SET create_date = (now() at time zone 'utc') - interval '2 hours' WHERE id = %s",
            (event.id,))
        event.invalidate_recordset()
        Job = self.env['dotbd.voip.outbound.call'].sudo()
        Job._scan_source_events(company)
        job = Job.search([('event_type', '=', 'appointment_confirmation'), ('partner_id', '=', customer.id)])
        self.assertEqual(len(job), 1)
        script = job._call_script_legacy()
        for expected in ('Installation survey', 'House 12, Road 5', 'Office Visit'):
            self.assertIn(expected, script)
        Job._scan_source_events(company)
        self.assertEqual(Job.search_count([('event_type', '=', 'appointment_confirmation'),
                                           ('partner_id', '=', customer.id)]), 1)

    def test_pbx_error_is_not_blamed_on_the_api_key(self):
        job = self.env['dotbd.voip.outbound.call'].sudo().new({'last_error': (
            'Gemini Live could not place the call (Asterisk refused the customer notification call: '
            'Extension does not exist.), and Vapi fallback is unavailable (No eligible provider is '
            'configured for "Phone agent". Check the API key).')})
        title, _help, needs_settings = job._explain_error()
        self.assertIn('PBX', title)
        self.assertFalse(needs_settings)

    def test_closing_line_after_yes_keeps_the_decision(self):
        Job = self.env['dotbd.voip.outbound.call'].sudo()
        base = 'AI: আপনি কি অ্যাপয়েন্টমেন্টটি নিশ্চিত করছেন?\nCustomer: হ্যাঁ'
        self.assertEqual(Job._live_decision_from_transcript(base), 'confirmed')
        self.assertEqual(Job._live_decision_from_transcript(
            base + '\nAI: আপনার অ্যাপয়েন্টমেন্টটি নিশ্চিত করা হয়েছে। ধন্যবাদ।'), 'confirmed')
        # A new question after the yes means the answer is no longer the last word.
        self.assertEqual(Job._live_decision_from_transcript(
            base + '\nAI: আপনি কি সময় পরিবর্তন করতে চান?'), 'review')

    def test_order_status_is_spoken_only_for_confirmed_orders(self):
        from datetime import timedelta
        from odoo import fields
        Job = self.env['dotbd.voip.outbound.call'].sudo()
        customer = self.env['res.partner'].create({'name': 'Status Customer', 'phone': '01700000456'})
        product = self.env['product.product'].create({'name': 'Status Product', 'list_price': 100})
        order = self.env['sale.order'].create({
            'partner_id': customer.id,
            'order_line': [(0, 0, {'product_id': product.id, 'product_uom_qty': 1})]})
        self.assertEqual(Job._order_status_sentences(order, True), '')
        order.action_confirm()
        # No invoice yet: nothing is claimed about payment.
        self.assertNotIn('ইনভয়েস', Job._order_status_sentences(order, True))
        now = fields.Datetime.now()
        Job._scan_order_progress(self.env.company, now - timedelta(days=2), now, 0)
        self.assertFalse(Job.search([('source_ref', '=', f'sale.order,{order.id}')]))
