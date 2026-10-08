# -*- coding: utf-8 -*-
from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestCallCosting(TransactionCase):
    """Carrier rates are per minute; pulses only round the call time."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write({'dotbd_voip_enable_call_costing': True,
                           'country_id': cls.env.ref('base.bd').id})
        cls.bdt = cls.env.ref('base.BDT')
        cls.bdt.active = True
        cls.provider = cls.env['dotbd.voip.provider'].create({
            'name': 'Ranks ITT test line', 'company_id': cls.company.id})
        Rate = cls.env['dotbd.voip.cost.rate']
        cls.mobile = Rate.create({
            'name': 'IP phone to cellphone', 'provider_id': cls.provider.id, 'company_id': cls.company.id,
            'destination_type': 'mobile', 'destination_prefix': '880', 'currency_id': cls.bdt.id,
            'amount_per_pulse': 0.50, 'initial_pulse_seconds': 1, 'pulse_seconds': 1, 'tax_percent': 15,
            'valid_from': '2026-01-01'})
        cls.Cost = cls.env['dotbd.voip.call.cost']

    def _cost(self, number, seconds, direction='outgoing'):
        return self.Cost._create_snapshot(
            company=self.company, provider=self.provider, partner=False, phone_number=number,
            direction=direction, call_date=fields.Date.today(), actual_seconds=seconds, source='pbx_cdr')

    def test_production_case_is_priced_per_minute(self):
        """1,167 s at 0.50 BDT/min + 15 % is 11.18 BDT, not 671.03 (per-second pricing)."""
        cost = self._cost('01712345678', 1167)
        self.assertEqual(cost.rate_id, self.mobile, 'A locally dialled mobile matches the 880 prefix.')
        self.assertEqual(cost.billed_seconds, 1167)
        self.assertAlmostEqual(cost.rate_amount, 1167 / 60 * 0.50 * 1.15, places=2)
        self.assertAlmostEqual(cost.cost_company_amount, 11.18, places=2)

    def test_international_form_matches_a_national_prefix(self):
        self.mobile.copy({'destination_prefix': '017', 'amount_per_pulse': 0.40, 'name': 'GP'})
        cost = self._cost('+8801712345678', 60)
        self.assertEqual(cost.rate_id.destination_prefix, '017', 'The longest prefix wins in either form.')

    def test_sixty_one_billing_rounds_up_the_first_minute(self):
        self.mobile.write({'initial_pulse_seconds': 60, 'pulse_seconds': 1, 'tax_percent': 0})
        short = self._cost('01712345678', 10)
        self.assertEqual(short.billed_seconds, 60)
        self.assertAlmostEqual(short.rate_amount, 0.50, places=2)
        longer = self._cost('01812345678', 75)
        self.assertEqual(longer.billed_seconds, 75)
        self.assertAlmostEqual(longer.rate_amount, 75 / 60 * 0.50, delta=0.006)   # BDT keeps 2 decimals

    def test_incoming_calls_cost_nothing(self):
        self.assertFalse(self._cost('01712345678', 300, direction='incoming'))

    def test_bundle_minutes_are_used_first(self):
        self.mobile.tax_percent = 0
        self.env['dotbd.voip.cost.bundle'].create({
            'name': '100 minutes', 'provider_id': self.provider.id, 'company_id': self.company.id,
            'currency_id': self.bdt.id, 'purchase_amount': 40, 'purchased_minutes': 100,
            'valid_from': '2026-01-01'})
        cost = self._cost('01712345678', 120)
        self.assertEqual((cost.bundle_seconds, cost.payg_seconds), (120, 0))
        self.assertAlmostEqual(cost.rate_amount, 40 / 6000 * 120, places=2)

    def test_old_per_pulse_records_are_recalculated(self):
        cost = self._cost('01712345678', 1167)
        cost.write({'rate_amount': 671.03, 'cost_company_amount': 671.03})   # the old result
        cost.action_recalculate_cost()
        self.assertAlmostEqual(cost.cost_company_amount, 11.18, places=2)


@tagged('post_install', '-at_install')
class TestTokenActionsNeedAdmin(TransactionCase):

    def test_plain_user_cannot_replace_pbx_or_desk_phone_tokens(self):
        from odoo.exceptions import AccessError
        from odoo.tests import new_test_user
        user = new_test_user(self.env, login='voip_plain_user', groups='base.group_user,dotbd_voip.group_voip_user')
        provider = self.env['dotbd.voip.provider'].create({'name': 'Token test', 'pbx_managed': True})
        phone = self.env['dotbd.voip.desk.phone'].create({'name': 'Token phone', 'host': '192.0.2.10'})
        with self.assertRaises(AccessError):
            provider.with_user(user).action_regenerate_config_token()
        with self.assertRaises(AccessError):
            phone.with_user(user).action_regenerate_token()


@tagged('post_install', '-at_install')
class TestOutboundQueueRepair(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'Queue test', 'phone': '+8801700000011'})
        cls.Job = cls.env['dotbd.voip.outbound.call']

    def _job(self, key, **values):
        return self.Job.create({'name': key, 'company_id': self.env.company.id, 'partner_id': self.partner.id,
                                'phone_number': '+8801700000011', 'event_type': 'invoice_reminder',
                                'event_key': key, **values})

    def test_fix_queue_closes_silent_calls_and_retries_overdue_ones(self):
        from datetime import timedelta
        now = fields.Datetime.now()
        silent = self._job('silent', state='sent', call_started=now - timedelta(hours=1))
        recent = self._job('recent', state='sent', call_started=now - timedelta(minutes=2))
        overdue = self._job('overdue', state='ready', scheduled_at=now - timedelta(hours=5))
        waiting_hours = self._job('window', state='ready', scheduled_at=now - timedelta(hours=5),
                                  pending_reason='Outside calling hours')
        stuck = self.Job.search(self.Job._stuck_domain(self.env.company))
        self.assertEqual(stuck & (silent | recent | overdue | waiting_hours), silent | overdue)
        self.Job.action_fix_stuck_queue()
        self.assertEqual(silent.state, 'failed')
        self.assertIn('No end-of-call signal', silent.last_error)
        self.assertEqual(recent.state, 'sent', 'A call in progress is left alone.')
        self.assertEqual(overdue.state, 'queued')
        self.assertEqual(waiting_hours.state, 'ready', 'Calls held by the calling window are not stuck.')

    def test_busy_is_retried_then_fails_with_a_reason(self):
        job = self._job('busy', state='sent', call_started=fields.Datetime.now())
        job.write(job._unanswered_values('BUSY'))
        self.assertEqual((job.state, job.attempt_count), ('queued', 1))
        self.assertIn('busy', job.last_error)
        job.write({'state': 'sent', 'attempt_count': 2})
        job.write(job._unanswered_values('NO ANSWER'))
        self.assertEqual(job.state, 'failed')
        self.assertIn('nobody answered', job.last_error)

    def test_dashboard_reports_stuck_calls(self):
        from datetime import timedelta
        self.env.company.dotbd_voip_enable_call_dashboard = True
        self._job('stuck', state='sent', call_started=fields.Datetime.now() - timedelta(hours=2))
        data = self.env['dotbd.voip.call'].get_call_dashboard_data(30)
        self.assertGreaterEqual(data['stuck_ai_calls'], 1)


    def test_unreachable_middleware_postpones_instead_of_failing(self):
        self.assertTrue(self.Job._is_transient_dispatch_error(
            Exception('Could not synchronize with Middleware: <urlopen error [Errno 111] Connection refused>')))
        self.assertFalse(self.Job._is_transient_dispatch_error(Exception('Invalid phone number')))

    def test_recording_notice_only_when_the_customer_speaks(self):
        company = self.env.company
        company.write({'dotbd_voip_enable_recording': True, 'dotbd_voip_recording_notice': True,
                       'dotbd_voip_recording_notice_text': 'This call may be recorded for service quality and training.'})
        self.env['dotbd.voip.provider'].create({
            'name': 'Notice line', 'company_id': company.id, 'pbx_managed': True, 'recording_policy': 'always',
            'trunk_host': '192.0.2.1', 'trunk_username': '0961'})
        announcement = self._job('notice-delivery')
        self.assertEqual(announcement._recording_notice_text(), '', 'A one-way announcement has no notice.')
        interactive = self._job('notice-quote')
        from unittest.mock import patch
        Job = type(interactive)
        with patch.object(Job, '_requires_interactive_voice_confirmation', return_value=True):
            self.assertEqual(interactive._recording_notice_text(), '', 'Off by default on automated calls.')
        company.dotbd_voip_outbound_recording_notice = True
        with patch.object(Job, '_requires_interactive_voice_confirmation', return_value=True), \
                patch.object(Job, '_call_language', return_value='bn'):
            self.assertIn('রেকর্ড', interactive._recording_notice_text())
        with patch.object(Job, '_requires_interactive_voice_confirmation', return_value=True), \
                patch.object(Job, '_call_language', return_value='en'):
            self.assertIn('recorded', interactive._recording_notice_text())


@tagged('post_install', '-at_install')
class TestSpokenNameCheck(TransactionCase):

    def test_sound_alike_names_pass_and_other_names_fail(self):
        from odoo.addons.dotbd_voip.models.dotbd_voip_ai import _dotbd_voip_spoken_name_matches as matches
        for spoken, contact in (('Rafed', 'rafit'), ('রাফেদ', 'rafit'), ('রাফিত', 'Rafiur Rahman Rafit'),
                                ('জুনায়েদ হাসান', 'Md Junayed Hasan')):
            self.assertTrue(matches(spoken, contact), (spoken, contact))
        for spoken, contact in (('Karim', 'rafit'), ('করিম', 'rafit'), ('Rahim', 'Rafit'), ('রবিন', 'rafit'), ('', 'rafit')):
            self.assertFalse(matches(spoken, contact), (spoken, contact))

    def test_holding_phrase_after_yes_still_counts_as_confirmation(self):
        call = self.env['dotbd.voip.call'].create({'phone_number': '+8801700000012', 'user_id': self.env.uid})
        call.transcript = ('AI: আপনি একটি ডেস্ক নিচ্ছেন, মোট ৭৫০। আপনি কি এতে একমত?\n'
                           'Customer: হ্যাঁ, ঠিক আছে।\n'
                           'AI: একটু সময় দিন, আমি অর্ডারটি প্রস্তুত করছি।')
        self.assertTrue(call._dotbd_voip_ai_customer_confirmation())
        call.transcript += '\nAI: আর কিছু লাগবে কি?'
        self.assertFalse(call._dotbd_voip_ai_customer_confirmation(), 'A new question needs a new answer.')

    def test_yes_with_the_word_name_is_not_a_refusal(self):
        call = self.env['dotbd.voip.call'].create({'phone_number': '+8801700000013', 'user_id': self.env.uid})
        question = 'AI: আপনি কি একটি ডেস্ক অর্ডার নিশ্চিত করবেন?\n'
        for reply, expected in (('হ্যাঁ, আমার নাম রাফেদ।', True), ('হ্যাঁ জানাবেন', True), ('জি, ঠিক আছে', True),
                                ('না, লাগবে না', False), ('হ্যাঁ, কিন্তু না', False), ('no thanks', False)):
            call.transcript = question + 'Customer: ' + reply
            self.assertEqual(call._dotbd_voip_ai_customer_confirmation(), expected, reply)

    def test_variant_readback_needs_every_option_but_not_the_labels(self):
        from odoo.addons.dotbd_voip.models.dotbd_voip_support import _dotbd_spoken_variant_readback_complete as complete
        Attribute = self.env['product.attribute']
        color = Attribute.create({'name': 'Color', 'create_variant': 'always', 'value_ids': [
            (0, 0, {'name': 'White'}), (0, 0, {'name': 'Black'})]})
        legs = Attribute.create({'name': 'Legs', 'create_variant': 'always', 'value_ids': [
            (0, 0, {'name': 'Steel'}), (0, 0, {'name': 'Custom'})]})
        template = self.env['product.template'].create({'name': 'Customizable Desk', 'attribute_line_ids': [
            (0, 0, {'attribute_id': color.id, 'value_ids': [(6, 0, color.value_ids.ids)]}),
            (0, 0, {'attribute_id': legs.id, 'value_ids': [(6, 0, legs.value_ids.ids)]})]})
        product = template.product_variant_ids.filtered(lambda p: set(
            p.product_template_attribute_value_ids.mapped('name')) == {'White', 'Custom'})
        product.default_code = 'DESK0005'
        self.assertTrue(complete(product, 'একটি Customizable Desk White, Custom, ১টি ইউনিট'))
        self.assertTrue(complete(product, '[DESK0005] ডেস্ক ১টি'))
        self.assertFalse(complete(product, 'Customizable Desk, White'), 'Customizable must not count as Custom.')
        self.assertFalse(complete(product, 'Customizable Desk black custom'))
