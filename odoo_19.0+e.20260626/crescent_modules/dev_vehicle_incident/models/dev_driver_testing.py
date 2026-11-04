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
class DriverTesting(models.Model):
    _name = 'dev.driver.testing'
    _description = 'Driver Testing'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc'
    _rec_name = 'test_no'

    test_no = fields.Char(string='Test #',readonly=True,copy=False,default='New',tracking=True)
    date = fields.Date(string='Date',default=fields.Date.today,tracking=True,required=True)

    driver_code = fields.Char(string='Driver Code',tracking=True)
    cnic = fields.Char(string='CNIC #',tracking=True)
    driver_id = fields.Many2one('res.partner',string='Invisible Driver Name')
    employee_id = fields.Many2one('hr.employee',string='Driver Name')
    
    license_no = fields.Char(string='License #',tracking=True)

    business = fields.Selection([
        ('containerized_movement', 'Containerized Movement'),
        ('local_movement', 'Local Movement'),
        ('material_movement', 'Material Movement'),
        ('n_a', 'N/A'),
        ('rig_movement', 'Rig Movement'),
        ('workshop_personal', 'Workshop Personal / Maintenance'),
    ], string='Business', tracking=True)
    product_id = fields.Many2one('product.product',string='Product')
    type = fields.Selection([
        ('bulk', 'BULK'),
        ('empty', 'EMPTY'),
        ('fcl', 'FCL'),
        ('lcl', 'LCL'),
    ], string='Type', tracking=True)
    location_id = fields.Many2one('dev.location',string='Location',required=True,tracking=True)
    vehicle_id = fields.Many2one('fleet.vehicle',string='Vehicle #',tracking=True,required=True)
    current_test_date = fields.Date(string='Current Test Date',required=True,tracking=True)
    current_test_points = fields.Integer(string='Current Test Points',required=True,tracking=True)
    start_location = fields.Char(string='Start Location',required=True,tracking=True)
    end_location = fields.Char(string='End Location',required=True,tracking=True)
    start_time = fields.Float(string='Start Time',required=True,tracking=True)
    end_time = fields.Float(string='End Time',required=True,tracking=True)
    approximate_km = fields.Float(string='Approximate KM')
    note = fields.Html(string='Remark')
    safety_check_ids = fields.One2many(
        'safety.check.line',
        'driver_testing_id',
        string='Safety Checks'
    )
    # template_id = fields.Many2one('driver.testing.template', string='Template', tracking=True)
    template_id = fields.Many2many('driver.testing.template', string='Template', tracking=True)
    category_line_ids = fields.One2many('driver.testing.category.line', 'driver_testing_id', string='Category Lines')
    state = fields.Selection([
        ('draft', 'Draft'),
        ('in_progress', 'In Progress'),
        ('done', 'Done'),
        ('pass', '  passed'),
        ('fail', 'Failed'),
    ], string='Status', default='draft', tracking=True)
    
    is_passed = fields.Boolean(string="Passed", default=False)
    result_status = fields.Selection(
    [
        ('passed', 'Passed'),
        ('failed', 'Failed')
    ],
    string="Result Status",
    
)
    
    test_conducted_by = fields.Many2one('hr.employee',string='Test Conducted By')


    def draft_state(self):
        self.state = 'draft'
    
    def in_progress_state(self):
        self.state = 'in_progress'
    
    def done_state(self):
        self.state = 'done'

    def pass_state(self):
        self.state = 'done'
        self.is_passed = True
        self.result_status = 'passed'

    def fail_state(self):
        self.state = 'done'
        self.is_passed = False
        self.result_status = 'failed'

    def action_load_safety_checks(self):
        for rec in self:
            # Clear existing safety checks
            rec.safety_check_ids = [(5, 0, 0)]
            
            safety_checks = self.env['dev.safety.check'].search([])
            new_lines = []
            for check in safety_checks:
                new_lines.append((0, 0, {
                    'safety_check_id': check.id,
                }))
            rec.safety_check_ids = new_lines

    def action_load_category_lines(self):
        for rec in self:
            if not rec.template_id:
                continue
            
            # Clear existing category lines
            rec.category_line_ids = [(5, 0, 0)]
            
            new_lines = []
            for cat in rec.template_id.category_id:
                new_lines.append((0, 0, {
                    'category_id': cat.id,
                    'category_number': cat.number,
                }))
            rec.category_line_ids = new_lines


    @api.onchange('is_passed')
    def _onchange_is_passed(self):
 
        if self.is_passed:
            self.result_status = 'passed'
        else:
            self.result_status = 'failed'



    @api.onchange('systemic_category_id')
    def _onchange_systemic_category_id(self):
        if self.systemic_category_id:
            self.systemic_line_ids = [
                (0, 0, {
                    'line_id': line.id,
                    'code': line.code,
                    'systemic_element': line.systemic_element,
                    'value': False,
                })
                for line in self.systemic_category_id.line_ids
            ]
        else:
            self.systemic_line_ids = [(5, 0, 0)]

    previous_test_count = fields.Integer(string='Previous Tests', compute='_compute_previous_test_count')

    @api.depends('driver_id')
    def _compute_previous_test_count(self):
        """Count all previous driver tests for the same driver, excluding current one."""
        for record in self:
            if record.driver_id:
                count = self.env['dev.driver.testing'].search_count([
                    ('driver_id', '=', record.driver_id.id),
                    ('id', '!=', record.id)
                ])
                record.previous_test_count = count
            else:
                record.previous_test_count = 0

    def action_view_previous_tests(self):
        """Smart button action to view all previous tests of the same driver."""
        self.ensure_one()
        if not self.driver_id:
            return {'type': 'ir.actions.act_window_close'}
        tests = self.env['dev.driver.testing'].search([
            ('driver_id', '=', self.driver_id.id),
            ('id', '!=', self.id)
        ])
        action = self.env["ir.actions.actions"]._for_xml_id('dev_vehicle_incident.action_driver_testing')
        if len(tests) > 1:
            action['domain'] = [('id', 'in', tests.ids)]
        elif len(tests) == 1:
            form_view = self.env.ref('dev_vehicle_incident.view_driver_testing_form')
            action['views'] = [(form_view.id, 'form')]
            action['res_id'] = tests.id
        else:
            action = {'type': 'ir.actions.act_window_close'}

        return action
        
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('test_no', 'New') == 'New':
                vals['test_no'] = self.env['ir.sequence'].next_by_code('dev.driver.testing') or 'New'
        return super(DriverTesting, self).create(vals_list)


    @api.onchange('driver_id')
    def _onchange_driver_id(self):
        if self.driver_id:
            self.driver_code = self.driver_id.employee_code or ''
            self.cnic = self.driver_id.cnic_no or ''
            self.license_no = self.driver_id.license_no or ''
        else:
            self.driver_code = ''
            self.cnic = ''
            self.license_no = ''



class SafetyCheck(models.Model):
    _name = 'dev.safety.check'
    _description = 'Safety Check'

    name = fields.Char('Name')

class SafetyCheckLine(models.Model):
    _name = 'safety.check.line'
    _description = 'Safety Check Line'


    driver_testing_id = fields.Many2one('dev.driver.testing', string='Driver Testing', ondelete='cascade')
    safety_check_id = fields.Many2one("dev.safety.check",'Safety Check')
    value = fields.Selection([
        ('ok', 'OK'),
        ('not_ok', 'Not OK'),
        ('n_a', 'N/A')
    ], string='Value')

class DriverTestingCategoryLine(models.Model):
    _name = 'driver.testing.category.line'
    _description = 'Driver Testing Category Line'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    driver_testing_id = fields.Many2one('dev.driver.testing', string='Driver Testing')
    category_id = fields.Many2one('driver.testing.category', string='Category')
    category_number = fields.Char(string='Code')
    status = fields.Selection([
        ('satisfied', 'Satisfied'),
        ('unsatisfied', 'Unsatisfied'),
        ('reset', 'Reset')
    ], string='Status', default='unsatisfied', tracking=True)

    def action_satisfied(self):
        self.status = 'satisfied'

    def action_unsatisfied(self):
        self.status = 'unsatisfied'

    def action_reset_status(self):
        self.status = 'reset'
