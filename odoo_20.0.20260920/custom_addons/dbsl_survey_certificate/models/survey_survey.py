# -*- coding: utf-8 -*-
from odoo import fields, models

RECOGNITION_LAYOUT = 'recognition_company'


class SurveySurvey(models.Model):
    _inherit = 'survey.survey'

    certification_report_layout = fields.Selection(
        selection_add=[(RECOGNITION_LAYOUT, 'Recognition (logos and signature)')],
        ondelete={RECOGNITION_LAYOUT: 'set default'})

    recognition_heading = fields.Char(
        string='Certificate Heading', translate=True, default='Certificate of Recognition')
    recognition_role = fields.Char(
        string='Title Awarded', translate=True,
        help='Shown under the participant name, for example "Certified Functional Consultant". '
             'Leave empty to use the survey title.')
    recognition_body = fields.Text(
        string='Recognition Text', translate=True,
        default='In recognition of demonstrated professional competence, dedication, and contribution.')
    recognition_issuer = fields.Char(
        string='Issued By Line', translate=True,
        help='For example "Issued by Dot BD Solutions Limited and MySkillVora". '
             'Leave empty to use "Issued by" and the company name.')
    recognition_issuer_note = fields.Char(string='Line Under Issuer', translate=True)
    recognition_badge = fields.Char(
        string='Badge', translate=True, help='Optional pill under the issuer line. Leave empty for none.')
    recognition_validity = fields.Char(
        string='Valid Till', translate=True,
        help='Shown beside the issue date, for example "2030" or "31 December 2030".')
    recognition_footer = fields.Char(string='Footer Note', translate=True)

    recognition_logo_left = fields.Image(
        string='Left Logo', max_width=1200, max_height=600,
        help='PNG or JPG. Leave empty to use the company logo.')
    recognition_logo_center = fields.Image(string='Centre Logo', max_width=1200, max_height=600)
    recognition_logo_center_small = fields.Image(
        string='Small Logo Under Centre', max_width=1200, max_height=600,
        help='Shown smaller, under the centre logo.')
    recognition_logo_right = fields.Image(string='Right Logo', max_width=1200, max_height=600)
    recognition_logo_right_caption = fields.Text(string='Text Under Right Logo', translate=True)

    recognition_signature = fields.Image(string='Signature', max_width=900, max_height=400)
    recognition_signer_name = fields.Char(string='Signed By')
    recognition_signer_title = fields.Char(string='Signer Position', translate=True)
    recognition_signer_company = fields.Char(
        string='Signer Company', help='Leave empty to use the company name.')
