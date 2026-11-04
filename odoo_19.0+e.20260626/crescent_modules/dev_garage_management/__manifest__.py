# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

{
    'name': 'Garage Management',
    'version': '19.0.4.3',
    'sequence': 1,
    'category': 'Garage Management',
    'description':
        """
        This Module help to manage Garage Job Cards task.

    """,
    'summary': 'Garage Management',
    'author': 'Devintelle Consulting Service Pvt.Ltd',
    'website': 'http://www.devintellecs.com',
    'depends': ['sale_management','sale_stock','purchase','crm','fleet','project','hr_timesheet','portal','website','rating','calendar','dev_employee_purchase_request'],
    'data': [
            'security/security.xml',
            'security/ir.model.access.csv',
            'data/sequence.xml',
            'report/report_menu.xml',
            'data/mail_template.xml',
            'views/main_menu.xml',
            # 'views/website_menu.xml',
            'wizard/create_purchase.xml',
            'wizard/job_card_history.xml',
            'wizard/consumed_parts_report.xml',
            'wizard/product_sale_history.xml',
            'views/service_views.xml',
            'views/instruction_views.xml',
            'views/team_views.xml',
            'views/product_template.xml',
            'views/repair_request_views.xml',
            'views/project_task_views.xml',
            'views/customer_portal.xml',
            'views/res_config_settings.xml',
            'views/repair_request_template.xml',
            # 'views/crm_lead.xml',
            'views/fleet_vehicle_model.xml',
            'views/fleet_service_type.xml',
            'views/inspection_template_view.xml',
            'views/job_card_analysis.xml',
            'report/repair_requst_report.xml',
            'report/job_card_history.xml',
            'report/consumed_parts_report.xml',
            'report/product_sale_history_report.xml',
            'report/job_card_label_view.xml',
            'report/instruction_checklist_view.xml',
            'report/part_issue_report.xml',
            'views/dashboard_menu.xml',
            'views/time_slot_view.xml',
            'views/minutes_of_meetings.xml',
            'portal_request/website_request_menu.xml',
            'portal_request/appointment_request_view.xml',
            'portal_request/garage_request_view.xml',
            'views/purchase_request_view.xml',
            'views/part_issue_view.xml',
            'views/purchase_order.xml',
            'views/yard_expense.xml',
            'views/yard_expense_type_view.xml',
            'data/demo_data.xml',
            
        ],
            'assets': {
   'web.assets_backend': [
       'dev_garage_management/static/src/css/dashboard_new.css',
       'dev_garage_management/static/src/js/garage_anlysis_dashboard.js',
       'dev_garage_management/static/src/xml/garage_analysis_dashboard.xml',
       'dev_garage_management/static/src/js/chart_chart.js'
       
   ],

   'web.assets_frontend': [
            'dev_garage_management/static/src/js/CalendarView.js',
        ],
    
    },
    
    'demo': [],
    'test': [],
    'css': [],
    'qweb': [],
    'js': [],
    'images': [],
    'installable': True,
    'application': True,
    'auto_install': False,
    'pre_init_hook' :'pre_init_check',
    'license': 'LGPL-3',
}

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
