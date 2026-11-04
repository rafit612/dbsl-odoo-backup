# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://devintellecs.com>).
#
##############################################################################
#
from odoo import models, fields, api, _
from datetime import datetime, timedelta
from odoo.exceptions import ValidationError


class hr_payslip(models.Model):
    _inherit = 'hr.payslip'
    
    tax_deduction = fields.Float(
    string='Tax Deduction',
    copy=False
)
    
    @api.onchange('employee_id')
    def onchange_employee_id_tax(self):
        if self.employee_id:
            wage = self.employee_id.wage
            monthly_tax = 0.0
            if wage >= 50000 and wage < 100000:
                yearly_gross = (wage * 12) - 600000
                tax_deduction = (yearly_gross * 1) / 100
                monthly_tax = tax_deduction / 12
            elif wage >= 100000 and wage < 184000:
                yearly_gross = (wage * 12) - 1200000
                tax_deduction = ((yearly_gross * 11) / 100) + 6000
                monthly_tax = tax_deduction / 12    
            elif wage >= 184000:
                yearly_gross = (wage * 12) - 2200000
                tax_deduction = ((yearly_gross * 23) / 100) + 116000
                monthly_tax = tax_deduction / 12
            self.tax_deduction = monthly_tax
        else:
            self.tax_deduction = 0.0


    

    

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
    
    
        
