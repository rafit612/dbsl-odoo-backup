# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import api, fields, models,_
from odoo.exceptions import ValidationError


class DevEmployeeTraining(models.Model):
    _name = 'dev.employee.training'
    _description = 'Employee Training'

    def start_training(self):
        self.filtered(lambda t: t.state == 'to_start').write({'state': 'running'})

    def hold_training(self):
        self.state = 'on_hold'

    def restart_training(self):
        self.state = 'running'

    def complete_training(self):
        trainings = self.filtered(lambda t: t.state in ('running', 'on_hold'))
        missing = trainings.filtered(lambda t: not t.end_date)
        if missing:
            raise ValidationError(_("Please enter End Date for: %s", ', '.join(missing.employee_id.mapped('name'))))
        trainings.write({'state': 'completed'})

    def cancel_training(self):
        self.state = 'cancelled'

    def draft_training(self):
        self.state = 'to_start'

    @api.depends('employee_id')
    def _compute_employee_ids(self):
        for training in self:
            training.employee_ids = training.employee_id

    @api.depends('session_ref')
    def _compute_session_count(self):
        counts = dict(self.env['dev.employee.training']._read_group(
            [('session_ref', 'in', [ref for ref in self.mapped('session_ref') if ref])],
            ['session_ref'], ['__count']))
        for training in self:
            training.session_count = counts.get(training.session_ref, 0)

    @api.constrains('employee_id', 'program_id', 'course_id', 'start_date', 'state')
    def _check_duplicate_assignment(self):
        for training in self:
            if not training.employee_id or training.state == 'cancelled' or not (training.program_id or training.course_id):
                continue
            # Without a date a finished course can be taken again later; with a
            # date, the same employee, course and date is the same session.
            closed = ['cancelled'] if training.start_date else ['cancelled', 'completed']
            if self.search_count([
                ('id', '!=', training.id),
                ('employee_id', '=', training.employee_id.id),
                ('program_id', '=', training.program_id.id),
                ('course_id', '=', training.course_id.id),
                ('start_date', '=', training.start_date),
                ('state', 'not in', closed),
            ], limit=1):
                raise ValidationError(_(
                    "%(employee)s is already assigned to this training.",
                    employee=training.employee_id.name))

    @staticmethod
    def _employee_ids_from_commands(commands):
        ids = []
        for command in commands or []:
            if command[0] == 6:
                ids = list(command[2])
            elif command[0] == 4 and command[1] not in ids:
                ids.append(command[1])
            elif command[0] == 3 and command[1] in ids:
                ids.remove(command[1])
        return ids

    @api.model_create_multi
    def create(self, vals_list):
        """Selecting several employees makes one training record per employee,
        so each person's status and completion are tracked separately. The first
        record is returned to the form; the rest are reached with the
        Participants button or the Training Session group."""
        first_vals, extra_vals = [], []
        for vals in vals_list:
            vals = dict(vals)
            employee_ids = self._employee_ids_from_commands(vals.pop('employee_ids', None))
            if employee_ids:
                vals['employee_id'] = employee_ids[0]
            first_vals.append(vals)
            extra_vals.append([dict(vals, employee_id=employee_id) for employee_id in employee_ids[1:]])
        trainings = super().create(first_vals)
        for training, extras in zip(trainings, extra_vals):
            if extras:
                siblings = super().create(extras)
                (training | siblings).write({'session_ref': 'TS-%05d' % training.id})
                self.env.user._bus_send('simple_notification', {
                    'type': 'success',
                    'title': _('Training assigned'),
                    'message': _('%s training records created, one per employee.', len(extras) + 1),
                })
        return trainings

    def action_view_session(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Participants'),
            'res_model': 'dev.employee.training',
            'view_mode': 'list,form',
            'domain': [('session_ref', '=', self.session_ref)],
        }

    name = fields.Char(string='Name')
    employee_id = fields.Many2one('hr.employee', string='Employee')
    employee_ids = fields.Many2many('hr.employee', string='Employees',
                                    compute='_compute_employee_ids', readonly=False,
                                    help='Select everyone taking this training. Saving creates one record per employee.')
    session_ref = fields.Char(string='Training Session', copy=False, readonly=True, index=True,
                              help='Shared by the records created together for one training.')
    session_count = fields.Integer(string='Participants', compute='_compute_session_count')
    start_date = fields.Date(string='Start Date')
    end_date = fields.Date(string='End Date')
    state = fields.Selection(selection=[('to_start', 'To Start'),
                                        ('running', 'Running'),
                                        ('on_hold', 'On Hold'),
                                        ('completed', 'Completed'),
                                        ('cancelled', 'Cancelled')], default='to_start', string='State')
    course_id = fields.Many2one('training.course',  string='Course')
    program_id = fields.Many2one('training.program',  string='Training Program')
    description = fields.Text(string='Description')
    course_detail_ids = fields.One2many('dev.employee.training.line', 'training_id', string='Course Details')

class DevEmployeeTrainingLine(models.Model):
    _name = 'dev.employee.training.line'
    _description = 'Employee Training Line'

    training_id = fields.Many2one('dev.employee.training', string='Training')
    subject_id = fields.Many2one('training.subject', string='Course Subject')
    start_date = fields.Date(string='Start Date')
    end_date = fields.Date(string='End Date')
    
# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
