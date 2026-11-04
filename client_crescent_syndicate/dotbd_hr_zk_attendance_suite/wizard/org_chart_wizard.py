# -*- coding: utf-8 -*-

from odoo import _, fields, models
from odoo.exceptions import UserError


class OrgChartWizard(models.TransientModel):
    _name = 'org.chart.wizard'
    _description = 'Print Full Org Chart'

    root_employee_id = fields.Many2one(
        'hr.employee', string='Start From',
        help='Leave empty to chart the whole company. Pick somebody to print '
             'only them and everyone beneath them.')
    direction = fields.Selection([
        ('down', 'This person and everyone BELOW them'),
        ('up', 'Only the reporting line ABOVE them'),
        ('both', 'Both — upline and team'),
    ], string='Direction', default='down', required=True,
        help='Downward is the usual org chart. Upward prints just the chain of '
             'managers above somebody, which is what you want when checking who '
             'a person ultimately reports to.')

    max_depth = fields.Integer(
        string='Levels to Print', default=0,
        help='0 = every level. This hierarchy is 15 levels deep, so a limit is '
             'useful when you only want the senior structure.')
    box_levels = fields.Integer(
        string='Levels as Boxes', default=3,
        help='How many levels are drawn as a classic top-down box chart. Deeper '
             'levels continue as an indented tree, because a box chart wider '
             'than the page cannot be printed. 3 gives the usual '
             'CEO -> Managers -> Teams picture.')
    include_inactive = fields.Boolean(
        string='Include Archived Employees', default=False)
    show_job = fields.Boolean(string='Show Designation', default=True)
    show_contact = fields.Boolean(string='Show Phone', default=False)
    paper = fields.Selection(
        [('a4', 'A4 Landscape'), ('letter', 'Letter Landscape')],
        string='Paper', default='a4', required=True)

    def action_print(self):
        self.ensure_one()
        if self.box_levels < 1:
            raise UserError(_('Levels as Boxes must be at least 1.'))
        if self.max_depth and self.max_depth < self.box_levels:
            raise UserError(_(
                'Levels to Print (%(depth)s) cannot be less than Levels as Boxes '
                '(%(boxes)s) — the box chart would be cut off mid-way.'
            ) % {'depth': self.max_depth, 'boxes': self.box_levels})

        report = self.env.ref('dotbd_hr_zk_attendance_suite.action_report_org_chart').sudo()
        paperformat = self.env.ref(
            'dotbd_hr_zk_attendance_suite.paperformat_org_chart_a4' if self.paper == 'a4'
            else 'dotbd_hr_zk_attendance_suite.paperformat_org_chart_letter')
        if report.paperformat_id != paperformat:
            report.write({'paperformat_id': paperformat.id})

        if self.direction in ('up', 'both') and not self.root_employee_id:
            raise UserError(_(
                'Pick an employee in "Start From" first — an upline is the chain '
                'above one person, so there is nothing to trace without one.'))

        root_ids = self.root_employee_id.ids or None
        if root_ids is None:
            roots = self.env['hr.employee']._org_chart_roots(
                include_inactive=self.include_inactive)
            if not roots:
                raise UserError(_(
                    'No employee has an empty Manager field, so there is no top of '
                    'the chart to start from. Either clear the Manager on whoever '
                    'sits at the top, or pick a starting employee here.'))

        return report.report_action(
            self.env['hr.employee'].browse(root_ids or []),
            data={
                'root_ids': root_ids,
                'direction': self.direction,
                'max_depth': self.max_depth,
                'box_levels': self.box_levels,
                'include_inactive': self.include_inactive,
                'show_job': self.show_job,
                'show_contact': self.show_contact,
            })
