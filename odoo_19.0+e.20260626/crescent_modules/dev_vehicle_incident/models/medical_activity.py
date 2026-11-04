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

class MedicalActivity(models.Model):
    _name = 'medical.activity'
    _description = 'Medical Activity'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'activity_number'

    activity_number = fields.Char(string='Activity #', readonly=True, copy=False, default='New', tracking=True)
    category_id = fields.Many2one('medical.activity.category', string='Category', required=True)
    type_id = fields.Many2one('medical.activity.type', string='Type', required=True,tracking=True)
    plan_date = fields.Date(string='Plan Date',required=True)
    actual_date = fields.Datetime(string='Actual Date',tracking=True,required=True)
    expiry_date = fields.Datetime(string='Expiry Date',tracking=True,required=True)
    location_id = fields.Many2one('dev.location',string='Location')
    status = fields.Selection([('due', 'Due'), ('done', 'Done')], string='Status', default='due',required=True,
        tracking=True)
    department_id = fields.Many2one('hr.department',string='Department')
    participant_ids = fields.One2many('medical.activity.participant', 'activity_id', string='Participants')
    examination_ids = fields.One2many('medical.examination', 'activity_id', string='Medical Examinations')

    def due_state(self):
        self.status = 'due'
    
    def done_state(self):
        self.status = 'done'
    
    def create(self, vals):
        if vals.get('activity_number', 'New') == 'New':
            vals['activity_number'] = self.env['ir.sequence'].next_by_code('medical.activity') or 'New'
        return super().create(vals)

    def action_load_employees(self):
        """Load employees from the department into both participants and examinations."""
        for record in self:
            if not record.department_id:
                raise ValidationError(_("Please select a Department before loading employees."))
            employees = self.env['hr.employee'].search([
                ('department_id', '=', record.department_id.id)
            ])
            if not employees:
                raise ValidationError(_("No employees found in this department."))
            existing_emp_ids = []
            for participant in record.participant_ids:
                if participant.employee_id:
                    existing_emp_ids.append(participant.employee_id.id)
            new_participants = []
            new_examinations = []
            for emp in employees:
                if emp.id not in existing_emp_ids:
                    new_participants.append((0, 0, {
                        'employee_id': emp.id,
                    }))
                    new_examinations.append((0, 0, {
                        'employee_id': emp.id,
                    }))
            if not new_participants:
                raise ValidationError(_("All employees from this department are already added."))
            record.write({
                'participant_ids': new_participants,
                'examination_ids': new_examinations,
            })

    def action_view_examinations(self):
        self.ensure_one()
        Examinations = self.env['medical.examination'].search([('activity_id', '=', self.id)])
        action = self.env["ir.actions.actions"]._for_xml_id('dev_vehicle_incident.action_medical_examination')
        if len(Examinations) > 1:
            action['domain'] = [('id', 'in', Examinations.ids)]
        elif len(Examinations) == 1:
            form_view = self.env.ref('dev_vehicle_incident.view_medical_examination_form')
            action['views'] = [(form_view.id, 'form')]
            action['res_id'] = Examinations.id
        else:
            action = {'type': 'ir.actions.act_window_close'}
        return action

    examination_count = fields.Integer(string='Examinations', compute='_compute_examination_count', store=True)

    @api.depends('examination_ids')
    def _compute_examination_count(self):
        for record in self:
            record.examination_count = len(record.examination_ids)

class MedicalActivityCategory(models.Model):
    _name = 'medical.activity.category'
    _description = 'Medical Activity Category'

    name = fields.Char(string='Category', required=True)


class MedicalActivityType(models.Model):
    _name = 'medical.activity.type'
    _description = 'Medical Activity Type'

    name = fields.Char(string='Type', required=True)


class MedicalActivityParticipant(models.Model):
    _name = 'medical.activity.participant'
    _description = 'Medical Activity Participant'

    activity_id = fields.Many2one('medical.activity', string='Activity', required=True, ondelete='cascade')
    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        required=True
    )

    location = fields.Char(string='Remark')

    @api.constrains('activity_id', 'employee_id')
    def _check_unique_employee(self):
        for record in self:
            duplicate = self.search([
                ('activity_id', '=', record.activity_id.id),
                ('employee_id', '=', record.employee_id.id),
                ('id', '!=', record.id)
            ], limit=1)
            if duplicate:
                raise ValidationError("This employee is already assigned to this activity.")
