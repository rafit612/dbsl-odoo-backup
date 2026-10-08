# -*- coding: utf-8 -*-
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestRecognitionCertificate(TransactionCase):

    def test_recognition_layout_renders_its_own_block(self):
        survey = self.env['survey.survey'].create({
            'title': 'Functional Consultant', 'certification': True, 'scoring_type': 'scoring_with_answers',
            'certification_report_layout': 'recognition_company',
            'recognition_role': 'Certified Functional Consultant', 'recognition_validity': '2030',
            'recognition_signer_name': 'Md Rajibul Islam',
        })
        partner = self.env['res.partner'].create({'name': 'Arman Hossain'})
        answer = self.env['survey.user_input'].create({
            'survey_id': survey.id, 'partner_id': partner.id, 'scoring_success': True, 'state': 'done'})
        html = self.env['ir.actions.report']._render_qweb_html('survey.certification_report_view', answer.ids)[0].decode()
        self.assertIn('o_recognition_certificate', html)
        self.assertNotIn('o_certification_container', html)
        for expected in ('Arman Hossain', 'Certified Functional Consultant', 'Valid Till', 'Md Rajibul Islam'):
            self.assertIn(expected, html)

        survey.certification_report_layout = 'modern_company'
        html = self.env['ir.actions.report']._render_qweb_html('survey.certification_report_view', answer.ids)[0].decode()
        self.assertIn('o_certification_container', html)
        self.assertNotIn('o_recognition_certificate', html)
