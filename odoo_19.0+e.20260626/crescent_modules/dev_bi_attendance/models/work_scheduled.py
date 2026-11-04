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


class resource_calendar(models.Model):
    _inherit = 'resource.calendar'

    first_half_late = fields.Float(string="Late")
    second_half_late = fields.Float(string="Half Day")
    third_half_late = fields.Float(string="Leave")
    
# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
