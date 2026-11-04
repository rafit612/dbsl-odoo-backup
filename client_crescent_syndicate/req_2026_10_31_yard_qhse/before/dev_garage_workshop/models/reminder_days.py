# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

class ReminderDays(models.Model):
    _name = "reminder.days"
    _description = "Reminder Days"
    _rec_name='days_before_due'
    
    days_before_due = fields.Integer(string="Days Before Due")

    _unique_days_before_due = models.Constraint(
        'UNIQUE(days_before_due)',
        'This reminder day already exists!'
    )

    @api.constrains('days_before_due')
    def _check_days_before_due(self):
        for record in self:
            if record.days_before_due <= 0:
                raise ValidationError("Days Before Due must be greater than 0.")
            


# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
