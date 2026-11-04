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
    'name': 'Dev Payment Approval',
    'version': '19.0.1.1',
    'summary': 'Adds an approval step to payment confirmation',
    'description': """
        This module adds an 'approval' state to the payment workflow.
        When a payment is confirmed, it moves to the 'approval' state instead of 'posted'.
        An 'Approve' button is then available to finalize the payment.
    """,
    'category': 'Accounting/Payment',
    'author': 'Antigravity',
    'depends': ['account'],
    'data': [
        'security/security.xml',
        'views/account_payment_views.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:

