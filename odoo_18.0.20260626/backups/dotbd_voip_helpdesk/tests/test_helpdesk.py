# -*- coding: utf-8 -*-
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestVoipHelpdesk(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'Ticket Customer', 'phone': '+8801711000666'})
        cls.ticket = cls.env['helpdesk.ticket'].create({
            'name': 'Printer offline', 'partner_id': cls.partner.id, 'partner_phone': '+8801711000666'})
        cls.Call = cls.env['dotbd.voip.call']

    def test_card_lists_and_creates_tickets(self):
        card = self.Call.get_card_actions('01711000666')
        goto = {item['model']: item for item in card['goto']}
        self.assertEqual(goto['helpdesk.ticket']['ids'], self.ticket.ids)
        create = {item['model']: item for item in card['create']}
        self.assertEqual(create['helpdesk.ticket']['context']['default_partner_id'], self.partner.id)

    def test_incoming_call_logged_on_contact_and_ticket_linked(self):
        call = self.Call.browse(self.Call.create_and_format('01711000666', direction='incoming')['id'])
        call.action_start()
        call.action_end()
        self.assertIn('Printer offline', call.related_html)
        call.action_log_on('helpdesk.ticket', self.ticket.id)
        self.assertTrue(self.ticket.message_ids.filtered(lambda m: 'Incoming call' in (m.body or '')))

    def test_ticket_call_queue(self):
        self.ticket.action_dotbd_voip_add_to_call_queue()
        self.assertTrue(self.ticket.dotbd_voip_in_call_queue)
        activities = self.env['mail.activity'].dotbd_voip_get_call_activities()
        self.assertIn(('helpdesk.ticket', self.ticket.id), [(a['res_model'], a['res_id']) for a in activities])
