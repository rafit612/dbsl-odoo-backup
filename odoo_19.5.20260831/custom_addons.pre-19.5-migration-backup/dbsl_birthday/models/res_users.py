# -*- coding: utf-8 -*-
# Powered by Dot BD Solutions Limited.
# © 2020-2026 Dot BD Solutions Limited

from odoo import api, fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    @api.model
    def get_today_birthdays(self):
        """Get today's birthdays for home page widget (excluding current user)"""
        today = fields.Date.context_today(self)
        current_user = self.env.user
        
        # Get all employees with birthday today, excluding current user's employee
        employees = self.env['hr.employee'].search([
            ('birthday', '=', today),
            ('user_id', '!=', current_user.id),
        ])
        
        birthday_data = []
        for employee in employees:
            birthday_data.append({
                'id': employee.id,
                'name': employee.name,
                'department': employee.department_id.name if employee.department_id else 'N/A',
                'job_title': employee.job_title or 'Employee',
                'image': f'/web/image/hr.employee/{employee.id}/image_128' if employee.image_128 else False,
            })
        
        return birthday_data
