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
    'name': 'Employee Purchase Request',
    'version': '19.0.1.4',
    'sequence': 1,
    'category': 'Generic Modules/Human Resources',
    'description':
        """
        This Module add below functionality into odoo

        1.Employee can request to create Request for Quotation\n
        2.Only user with 'Allow to create Purchase Request' right can create Purchase Request\n
        3.Communication email are sent between user and related manager\n
        4.Only Manager of Employee's department can approve request from 'To Department Approval' state\n
        5.Only user with 'Employee/Manager' right can approve request from 'To HR Approval' state\n
        6.Only user with 'Employee/Manager' right can create Purchase Quotations from request once request is approved\n
        7.You can create individual or common Request for Quotation for Purchase Request\n
        8.You can access Requests for Quotation from purchase request screen through smart button\n
        9.You can print pdf report of Purchase Request\n
        10.Employee can only see his/her own Purchase Requests\n
        11.Department Manager can see own and his/her department's employees Purchase Requests\n
        12.User with 'Employee/Manager' right can see Purchase Requests of all the Employees\n

    """,
    'summary': 'Employee Purchase Request',
    'author': 'Devintelle Consulting Service Pvt.Ltd',
    'website': 'http://www.devintellecs.com',
    'depends': ['hr', 'purchase'],
    'data': [
        'security/ir.model.access.csv',
        'security/security.xml',
        'views/sequence_views.xml',
        'views/purchase_request_products_views.xml',
        'wizard/po_create_wizard.xml',
        'views/purchase_request_views.xml',
        'report/template_purchase_request_views.xml',
        'report/menu_purchase_request_views.xml'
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
