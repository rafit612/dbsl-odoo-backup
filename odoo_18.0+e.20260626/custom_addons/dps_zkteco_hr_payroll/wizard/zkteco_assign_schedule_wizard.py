# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class ZktecoAssignScheduleWizard(models.TransientModel):
    _name = 'zkteco.assign.schedule.wizard'
    _description = 'Bulk Assign Working Schedule to Employees'

    resource_calendar_id = fields.Many2one(
        'resource.calendar',
        string='Working Schedule',
        required=True,
        help='This schedule will be assigned to the selected employees.',
    )
    mode = fields.Selection([
        ('without', 'Only employees WITHOUT a working schedule'),
        ('all',     'ALL employees (overwrite existing)'),
    ], string='Apply To', default='without', required=True)

    # computed summary shown before the user clicks Apply
    preview_count = fields.Integer(
        string='Employees that will be updated',
        compute='_compute_preview_count',
    )
    total_employees = fields.Integer(
        string='Total active employees',
        compute='_compute_preview_count',
    )

    @api.depends('mode')
    def _compute_preview_count(self):
        all_emp = self.env['hr.employee'].search([('active', '=', True)])
        for rec in self:
            rec.total_employees = len(all_emp)
            if rec.mode == 'without':
                rec.preview_count = len(all_emp.filtered(lambda e: not e.resource_calendar_id))
            else:
                rec.preview_count = len(all_emp)

    def action_assign(self):
        self.ensure_one()
        if not self.resource_calendar_id:
            raise UserError(_('Please select a working schedule.'))

        employees = self.env['hr.employee'].search([('active', '=', True)])

        if self.mode == 'without':
            employees = employees.filtered(lambda e: not e.resource_calendar_id)

        if not employees:
            raise UserError(_(
                'No employees to update. All active employees already have '
                'a working schedule assigned.'
            ))

        employees.write({'resource_calendar_id': self.resource_calendar_id.id})

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Working Schedule Assigned'),
                'message': _(
                    'Schedule "%s" has been assigned to %d employee(s).'
                ) % (self.resource_calendar_id.name, len(employees)),
                'type': 'success',
                'sticky': False,
            },
        }
