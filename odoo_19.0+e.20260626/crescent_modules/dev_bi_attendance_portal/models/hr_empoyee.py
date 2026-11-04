# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################
from odoo import models


class hr_employee(models.Model):
    _inherit = 'hr.employee'


    def _compute_access_url(self):
        super(hr_employee, self)._compute_access_url()
        for attend in self:
            attend.access_url = '/my/services/attendance/%s' % (attend.id)
            
# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
