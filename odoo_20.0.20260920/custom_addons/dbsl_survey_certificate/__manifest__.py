# -*- coding: utf-8 -*-
{
    'name': 'DBSL Survey Certificate',
    'version': '20.0.1.0.4',
    'category': 'Marketing/Surveys',
    'summary': 'Certificate of Recognition template for survey certifications, with partner logos and a signature',
    'description': """
Adds a "Recognition" certificate style to Surveys: three logos in the header,
the participant name, a role line, a description, two badges, the certificate
number and date, and a signature block. Everything is edited on the survey.
""",
    'author': 'Dot BD Solutions Limited',
    'website': 'https://www.dotbdsolutions.com',
    'license': 'LGPL-3',
    'depends': ['survey'],
    'data': [
        'views/survey_survey_views.xml',
        'report/survey_certificate_templates.xml',
    ],
    'assets': {
        'web.report_assets_common': [
            'dbsl_survey_certificate/static/src/scss/recognition_certificate.scss',
        ],
    },
    'installable': True,
    'application': False,
}
