# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################
from odoo import models, fields, api

class HrDepartureWizard(models.TransientModel):
    _inherit = 'hr.departure.wizard'

    def _get_default_departure_date(self):
        active_ids = self.env.context.get('active_ids') or ([self.env.context.get('active_id')] if self.env.context.get('active_id') else [])
        if len(active_ids) == 1:
            employee = self.env['hr.employee'].browse(active_ids[0])
            departure_date = employee and employee._get_departure_date()
        else:
            departure_date = False

        return departure_date or fields.Date.today()

    def _get_default_employee_ids(self):
        active_ids = self.env.context.get('active_ids') or ([self.env.context.get('active_id')] if self.env.context.get('active_id') else [])
        if active_ids:
            return self.env['hr.employee'].browse(active_ids).filtered(lambda e: e.company_id in self.env.companies)
        return self.env['hr.employee']

    departure_date = fields.Date(string="Contract End Date", required=True, default=_get_default_departure_date)
    employee_ids = fields.Many2many(
        'hr.employee', string='Employees', required=True,
        default=_get_default_employee_ids,
        context={'active_test': False},
        domain=lambda self: ['|', ('active', '=', True), ('active', '=', False)],
    )

    def action_register_departure(self):
        # Ensure we are working with all employees even if they were just archived
        employee_ids = self.employee_ids.with_context(active_test=False)
        
        # Write the info to the employee records
        employee_ids.write({
            'departure_reason_id': self.departure_reason_id.id,
            'departure_description': self.departure_description,
            'departure_date': self.departure_date,
        })
        
        # Call super to let Odoo handle contract closing and user archiving
        return super(HrDepartureWizard, self).action_register_departure()
