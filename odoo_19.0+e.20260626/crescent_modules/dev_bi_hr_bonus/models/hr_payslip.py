# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import models, api
from datetime import datetime
from odoo import api, fields

class HRPayslip(models.Model):
    _inherit = 'hr.payslip'
    
    bonus_amount = fields.Float('Bonus Amount',)
    bonus_percentage = fields.Float('Percentage Amount')
    
    @api.onchange('employee_id','date_from','date_to')
    def onchange_employee(self):
        for data in self:
            bonus_amount = 0
            bonus_percentage = 0
            
            if data.employee_id:
                bonus_ids = self.env['hr.bonus.employee']\
                    .search([('bonus_id.state', '=', 'done'),
                             ('bonus_id.applied_date', '>=', data.date_from),
                             ('bonus_id.applied_date', '<=', data.date_to),
                             ('employee_id', '=', data.employee_id.id),
                             ])
                if bonus_ids:
                    for bonus in bonus_ids:
                        if bonus.bonus_id.bonus_target == 'amount':
                            bonus_amount += bonus.bonus_id.amount
                        else:
                            amount = (data.employee_id.wage * bonus.bonus_id.percentage_amt) / 100
                            bonus_percentage += amount
            data.bonus_amount = bonus_amount
            data.bonus_percentage = bonus_percentage
#                             
                             


# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
