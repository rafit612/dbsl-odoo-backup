# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import models, fields,api, _

class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    employee_code = fields.Char("Employee Code",required=True,
                           copy=False,
                           
                           default=lambda self: _('New'))
    employee_type_ = fields.Selection([
        ('management', 'Management'),
        ('non_management', 'Non-Management'),
    ], string='Workshop Employee Type', required=True, tracking=True, default='management')
    account_code = fields.Char("Account Code")
    license_no = fields.Char("License No")
    license_expiry = fields.Date("Expire On")
    hiring_date = fields.Date("Hiring Date")
    punch_code = fields.Char("Punch Code")
    first_name = fields.Char("First Name")
    last_name = fields.Char("Last Name")
    father_name = fields.Char("Father Name")
    place_of_birth = fields.Char("Place Of Birth")
    cnic_no = fields.Char("CNIC Number")
    cnic_expiry_date = fields.Date("CNIC Expiry Date")
    cnic_issuance_date = fields.Date("CNIC Issuance Date")
    religion = fields.Char("Religion")
    account_no = fields.Char("Account Number")
    account_title = fields.Char("Account Title")
    bank = fields.Char("Bank")
    branch_code = fields.Char("Branch Code")
    province = fields.Char("Province")
    relationship = fields.Char("Relationship")
    relative_mobile_no = fields.Char("Relative's Mobile No")
    station = fields.Char("Station")
    grade = fields.Char("Grade")
    employee_status = fields.Selection([
        ('active', 'Active'),
        ('inactive', 'Inactive'),
        ('terminated', 'Terminated'),
    ], string="Employee Status")
    employee_group = fields.Char("Employee Group")
    resign_date = fields.Date("Resignation Date")
    leaving_date = fields.Date("Leaving Date")
    leaving_reason = fields.Text("Leaving Reason")
    status = fields.Selection([
        ('working', 'Working'),
        ('resigned', 'Resigned'),
        ('terminated', 'Terminated'),
    ], string="States")
    joining_date = fields.Date("Joining Date")
    confirmation_date = fields.Date("Confirmation Date")

    # food_allowance = fields.Float(string="Food Allowance")
    # food_duration = fields.Selection([
    #     ('daily', 'Daily'),
    #     ('monthly', 'Monthly'),
    # ], default='daily',string="Food Duration")
    
    
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            employee_type = vals.get(
                'employee_type_',
                self.default_get(['employee_type_']).get('employee_type_')
            )

            if not vals.get('employee_code'):
                if employee_type == 'management':
                    vals['employee_code'] = self.env['ir.sequence'].sudo().next_by_code(
                        'hr.employee.management'
                    )
                else:
                    vals['employee_code'] = self.env['ir.sequence'].sudo().next_by_code(
                        'hr.employee.non_management'
                    )

        return super().create(vals_list)
        

        
    @api.depends('name', 'employee_code')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = f"[{rec.employee_code}] {rec.name}" if rec.employee_code else rec.name

    def name_get(self):
        result = []
        for rec in self:
            name = f"[{rec.employee_code}] {rec.name}" if rec.employee_code else rec.name
            result.append((rec.id, name))
        return result

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        """Safe name_search for Odoo 18"""
        if args is None:
            args = []
        domain = []
        if name:
            domain = ['|', ('employee_code', operator, name), ('name', operator, name)]
        records = self.search(domain + args, limit=limit)
        return records.name_get()

        
    training_count = fields.Integer(string="Training Count", compute="_compute_training_count")

    def _compute_training_count(self):
        for rec in self:
            rec.training_count = self.env['training.participant'].search_count([('employee_id', '=', rec.id)])

    # def action_open_trainings(self):
    #     return {
    #         'type': 'ir.actions.act_window',
    #         'name': 'Employee Trainings',
    #         'res_model': 'fleet.training',
    #         'view_mode': 'list,form',
    #         'domain': [('trainer_id', '=', self.id)],
    #         'context': {'default_trainer_id': self.id},
    #     }
    def action_open_trainings(self):
        participants = self.env['training.participant'].search([('employee_id', '=', self.id)])
        training_ids = participants.mapped('training_id').ids
        return {
            'type': 'ir.actions.act_window',
            'name': 'Employee Trainings',
            'res_model': 'fleet.training',
            'view_mode': 'list,form',
            'domain': [('id', 'in', training_ids)],
            'context': {'default_participant_ids': [(0, 0, {'employee_id': self.id})]},
        }
        

    medical_exam_count = fields.Integer(
        string="Medical Exams",
        compute="_compute_medical_exam_count"
    )

    def _compute_medical_exam_count(self):
        for rec in self:
            rec.medical_exam_count = self.env['medical.examination'].search_count([('employee_id', '=', rec.id)])

    def action_open_medical_exams(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Medical Examinations',
            'res_model': 'medical.examination',
            'view_mode': 'list,form',
            'domain': [('employee_id', '=', self.id)],
            'context': {'default_employee_id': self.id},
        }
        
    # partner_count = fields.Integer(string="Partner Count", compute="_compute_partner_count")

    # @api.depends('work_contact_id')
    # def _compute_partner_count(self):
    #     for rec in self:
    #         rec.partner_count = 1 if rec.work_contact_id else 0
        
    # def action_open_partner(self):
    #     self.ensure_one()
    #     return {
    #         'name': 'Partner',
    #         'type': 'ir.actions.act_window',
    #         'res_model': 'res.partner',
    #         'view_mode': 'form',
    #         'res_id': self.work_contact_id.id,
    #     }   
        
    driver_test_count = fields.Integer(
        string="Driver Testing Count",
        compute="_compute_driver_test_count"
    )

    def _compute_driver_test_count(self):
        for rec in self:
            if rec.work_contact_id:
                rec.driver_test_count = self.env['dev.driver.testing'].search_count([
                    ('driver_id', '=', rec.work_contact_id.id)
                ])
            else:
                rec.driver_test_count = 0

    def action_open_driver_testing(self):
        self.ensure_one()
        return {
            'name': 'Driver Testing',
            'type': 'ir.actions.act_window',
            'res_model': 'dev.driver.testing',
            'view_mode': 'list,form',
            'domain': [('driver_id', '=', self.work_contact_id.id)],
        }       
        
        
    counseling_count = fields.Integer(
        string="Counseling Count",
        compute="_compute_counseling_count"
    )

    def _compute_counseling_count(self):
        for emp in self:
            emp.counseling_count = self.env['dev.counseling.form'].search_count([
                ('employee_id', '=', emp.id)
            ])

    def action_open_counseling(self):
        self.ensure_one()
        return {
            'name': "Counseling Forms",
            'type': 'ir.actions.act_window',
            'res_model': 'dev.counseling.form',
            'view_mode': 'list,form',
            'domain': [('employee_id', '=', self.id)],
            'context': {'default_employee_id': self.id},
        }       
