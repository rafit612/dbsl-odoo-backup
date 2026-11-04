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
    'name': 'Employee Training',
    'version': '19.0.1.3',
    'sequence': 1,
    'category': 'Generic Modules/Human Resources',
    'description':
        """
        This Module add below functionality into odoo

        1.Employee Training\n
        "This odoo apps use to easy track employee training."

    """,
    'summary': 'Employee Training',
    'author': 'Devintelle Consulting Service Pvt.Ltd',
    'website': 'http://www.devintellecs.com',
    'depends': ['hr'],
    'data': [
        'security/ir.model.access.csv',
        'views/main_menu_view.xml',
        'views/training_program_view.xml',
        'views/training_course_view.xml',
        'views/training_subject_view.xml',
        'views/training_subject_view.xml',
        'views/employee_view.xml',
        'views/employee_training_view.xml',
        'report/employee_training_pdf_template.xml',
        'report/employee_training_pdf_menu.xml',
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
    'pre_init_hook' :'pre_init_check',
    'license': 'LGPL-3',
}

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
