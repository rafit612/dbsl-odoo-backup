# -*- coding: utf-8 -*-
{
    'name': "Dev Vehicle Incident",
    'version': '19.0.2.8',
    'sequence': 1,
    'category': 'Generic Modules/Sales',
    'description':
        """
        This Module add below functionality into odoo

        - Dev Vehicle Incident\n

    """,
    'summary': "Dev Vehicle Incident",
    'author': 'DevIntelle Consulting Service Pvt.Ltd',
    'website': 'http://www.devintellecs.com',
    'depends': ['mail', 'fleet', 'hr', 'dev_garage_workshop'],

    # always loaded
    'data': [
        'security/ir.model.access.csv',
        'data/incident_sequence.xml',
        'report/report_menu.xml',
        'views/dev_incident.xml',
        'views/dev_involved_emp_views.xml',
        'views/dev_loss_detail_views.xml',
        'views/dev_immediate_cause_views.xml',
        'views/immediate_cause_views.xml',
        'views/recommendation_views.xml',
        'views/dev_incident_statement.xml',
        'views/checklist_category.xml',
        'views/dev_incident_checklist.xml',
        'views/insurance_claim_views.xml',
        'views/insurance_settlement_views.xml',
        'views/dev_incident_type.xml',
        'views/dev_incident_category.xml',
        'views/qhsc_expense.xml',
        'views/qhsc_expense_type_view.xml',
        'views/dev_driver_testing.xml',
        'views/safety_check.xml',
        'views/driver_testing_template.xml',
        'views/waste_disposal.xml',
        'views/waste_type_view.xml',
        'views/medical_activity_view.xml',
        'views/medical_activity_config_views.xml',
        'views/medical_examination_view.xml',
        'views/medical_history_name_view.xml',
        'views/medical_physical_element.xml',
        'views/medical_systemic_category.xml',
        'views/predefined_laboratory.xml',
        'views/environmental_testing_view.xml',
        'views/calibration_transaction_view.xml',
        'views/physical_category_view.xml',
        'views/laboratory_category_view.xml',
        
        'wizard/waste_disposal_history.xml',
        'report/medical_examination_report.xml',
        'report/waste_disposal_report.xml',
        'report/dev_incident_report.xml',
        
        'report/dev_qhsc_expense_report.xml',
        'report/dev_medicle_activity_report.xml',
        'report/dev_env_testing_report.xml',
        'report/dev_calibration_transactions.xml',
        'report/dev_driver_testing.xml',
        'report/waste_disposal_history_template.xml',
        'wizard/incidents_history_report.xml',
        'wizard/compiled_report.xml',

    ],

    'demo': [],
    'test': [],
    'css': [],
    'qweb': [],
    'js': [],
    'images': [],
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
