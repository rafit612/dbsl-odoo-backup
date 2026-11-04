# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd. (<http://devintellecs.com>).
#
##############################################################################
{
    "name": "Employee Tax Deduction",
    "category": 'HR',
    "summary": """
                  Employee Tax Deduction
        """,
    "description": """
        This module will help to make Employee Tax Deduction.
    """,
    "sequence": 1,
    "author": "DevIntelle Consulting Service Pvt.Ltd.",
    "website": "http://www.devintellecs.com",
    "version": '19.0.1.1',
    "depends": ['hr_payroll'],
    "data": [
        'views/pay_slip_view.xml',
        'views/demo_data.xml',
        
    ],
    "installable": True,
    "application": True,
    "auto_install": False,
    "license": 'LGPL-3',
}

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
