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
    'name': 'Attendance ',
    'version': '19.0.2.1',
    'sequence': 1,
    'category': 'Generic Modules/Human Resources',
    'description':
        """
        This Module add below functionality into odoo

        1.Attendance \n

    """,
    'summary': 'Attendance ',
    'author': 'DevIntelle Consulting Service Pvt.Ltd',
    'website': 'http://www.devintellecs.com',
    'depends': ['hr_attendance', 'hr_holidays','hr_payroll','dev_garage_workshop'],
    'data': [
        'security/ir.model.access.csv',
        'security/security.xml',
        'demo/demo_data.xml',
        'views/hr_attendance.xml',
        'views/hr_employee.xml',
        'views/work_scheduled.xml',
        'views/hr_leave.xml',
        'views/hr_payslip.xml',
        'views/employee_attendance_issue.xml',
        'wizard/attendance_entry.xml',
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

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
