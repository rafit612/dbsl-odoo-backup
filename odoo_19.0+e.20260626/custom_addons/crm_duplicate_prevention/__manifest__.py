{
    'name': 'CRM Duplicate Prevention',
    'version': '19.0.1.0.0',
    'author': 'Your Company',
    'category': 'Sales/CRM',
    'summary': 'Prevents creation of duplicate opportunities for same contact',
    'description': """
        This module prevents the creation of duplicate opportunities for the same contact in CRM.
        When trying to create a new opportunity for a contact that already has an active opportunity,
        it will show a warning message instead of creating a duplicate.
    """,
    'depends': ['crm'],
    'data': [
        'views/crm_lead_views.xml',
    ],
    'installable': True,
    'auto_install': False,
    'application': False,
}