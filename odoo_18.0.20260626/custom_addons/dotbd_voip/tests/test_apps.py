# -*- coding: utf-8 -*-
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestVoipApps(TransactionCase):
    """Sales, Project and Recruitment links (each only when the app exists)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'Apps Customer', 'phone': '+8801711000888'})
        cls.Call = cls.env['dotbd.voip.call']

    def _card(self):
        card = self.Call.get_card_actions('01711000888')
        return {i['model']: i for i in card['goto']}, {i['model']: i for i in card['create']}

    def test_sale_orders(self):
        if 'sale.order' not in self.env:
            self.skipTest('Sales is not installed.')
        order = self.env['sale.order'].create({'partner_id': self.partner.id})
        goto, create = self._card()
        self.assertEqual(goto['sale.order']['ids'], order.ids)
        self.assertEqual(create['sale.order']['context'], {'default_partner_id': self.partner.id})

    def test_tasks(self):
        if 'project.task' not in self.env:
            self.skipTest('Project is not installed.')
        task = self.env['project.task'].create({'name': 'Install router', 'partner_id': self.partner.id})
        goto, create = self._card()
        self.assertEqual(goto['project.task']['ids'], task.ids)
        self.assertIn('project.task', create)

    def test_applicants(self):
        if 'hr.applicant' not in self.env:
            self.skipTest('Recruitment is not installed.')
        goto, create = self._card()
        self.assertEqual(create['hr.applicant']['context']['default_partner_phone'], '01711000888')
