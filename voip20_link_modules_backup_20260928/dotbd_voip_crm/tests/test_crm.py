# -*- coding: utf-8 -*-
from odoo.tests import HttpCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestVoipCrm(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.agent = new_test_user(cls.env, login='crm_agent', name='CRM Agent',
                                  groups='base.group_user,sales_team.group_sale_salesman_all_leads')
        cls.partner = cls.env['res.partner'].create({'name': 'Lead Customer', 'phone': '+8801711000555'})
        cls.lead = cls.env['crm.lead'].create({
            'name': 'Router upgrade', 'partner_id': cls.partner.id, 'phone': '+8801711000555',
            'user_id': cls.agent.id, 'type': 'opportunity'})
        cls.Call = cls.env['dotbd.voip.call']

    def test_card_lists_and_creates_opportunities(self):
        card = self.Call.with_user(self.agent).get_card_actions('01711000555')
        goto = {item['model']: item for item in card['goto']}
        self.assertEqual(goto['crm.lead']['ids'], self.lead.ids)
        create = {item['model']: item for item in card['create']}
        self.assertEqual(create['crm.lead']['context']['default_partner_id'], self.partner.id)
        self.assertEqual(create['crm.lead']['context']['default_type'], 'opportunity')

    def test_call_from_lead_is_logged_on_the_lead(self):
        Call = self.Call.with_user(self.agent)
        call = Call.browse(Call.create_and_format(self.lead.phone, res_model='crm.lead', res_id=self.lead.id)['id'])
        call.action_start()
        call.action_end()
        self.assertTrue(self.lead.message_ids.filtered(lambda m: 'Outgoing call' in (m.body or '')))
        self.assertIn('Router upgrade', call.related_html)

    def test_lead_call_queue(self):
        self.lead.with_user(self.agent).action_dotbd_voip_add_to_call_queue()
        self.assertTrue(self.lead.with_user(self.agent).dotbd_voip_in_call_queue)
        activities = self.env['mail.activity'].with_user(self.agent).dotbd_voip_get_call_activities()
        self.assertEqual([(a['res_model'], a['res_id'], a['phone']) for a in activities],
                         [('crm.lead', self.lead.id, '+8801711000555')])
        self.lead.with_user(self.agent).action_dotbd_voip_remove_from_call_queue()
        self.assertFalse(self.lead.with_user(self.agent).dotbd_voip_in_call_queue)

    def test_create_opportunity_from_softphone_tour(self):
        admin = self.env.ref('base.user_admin')
        admin.dotbd_voip_call_method = 'softphone'
        self.env['crm.lead'].search([('name', '=', 'New from phone')]).unlink()
        self.start_tour('/odoo', 'dotbd_voip_crm_card', login='admin')
        lead = self.env['crm.lead'].search([('partner_id', '=', self.partner.id), ('id', '!=', self.lead.id)])
        self.assertEqual(len(lead), 1, 'the opportunity form opened prefilled with the contact')
