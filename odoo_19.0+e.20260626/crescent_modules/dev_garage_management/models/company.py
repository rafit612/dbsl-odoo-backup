# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import models, fields


class Company(models.Model):
    _inherit = 'res.company'

    month_duration = fields.Integer(string='Months')
    expense_bill_account_id = fields.Many2one(
        'account.account', string='Expense Account',
        domain="[('account_type', 'not in', ('liability_payable', 'asset_receivable'))]",
        help='Used on the vendor bills created from Yard and QHSE expenses. '
             'Leave empty to use the account set on each product category.')
    
# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
