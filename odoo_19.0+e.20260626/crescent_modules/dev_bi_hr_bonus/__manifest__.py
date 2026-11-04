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
    'name': 'HR Bonus',
    'version': '19.0.1.1',
    'sequence': 1,
    'category': 'HR Bonus',
    'description':
        """
        This Module add below functionality into odoo

        1.easy to provide employee bonus\n

    """,
    'summary': 'HR Bonus',
    'author': 'Devintelle Consulting Service Pvt.Ltd',
    'website': 'http://www.devintellecs.com',
    'depends': ['hr', 'hr_payroll'],
    'data': ['security/ir.model.access.csv',
            'views/pay_slip_view.xml',
            'views/hr_employee_bonus.xml',
            'report/payslip_report_template.xml',
            'data/hr_employee_bonus_email_data.xml',
            'data/hr_payroll_data.xml',],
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

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
