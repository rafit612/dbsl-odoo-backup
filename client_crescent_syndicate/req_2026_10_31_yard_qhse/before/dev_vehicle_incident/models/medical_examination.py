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
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta


class MedicalExamination(models.Model):
    _name = 'medical.examination'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'doc_number'
    _description ="Medical Examination"

    doc_number = fields.Char(string='Doc #', readonly=True, copy=False, default='New', tracking=True)
    activity_id = fields.Many2one('medical.activity', string='Activity #', tracking=True)
    type = fields.Selection([('own', 'Own'), ('external', 'External')], string='Type', default='own', tracking=True)
    employee_id = fields.Many2one('hr.employee', string='Employee', tracking=True)
    employee_code = fields.Char(string='Employee Code', readonly=True)
    father_name = fields.Char(string='Father Name', tracking=True)
    company_name = fields.Char(string='Company Name', tracking=True)
    cnic = fields.Char(string='CNIC', tracking=True)
    age = fields.Integer(string='Age', tracking=True)
    location_id = fields.Many2one('dev.location', string='Location', tracking=True)
    vehicle_id = fields.Many2one('fleet.vehicle', string='Vehicle #', tracking=True)
    date = fields.Date(string='Date', default=fields.Date.today)
    # expiry_date = fields.Date(string='Expiry Date', tracking=True, readonly="False", compute='_compute_expiry')
    # remaining_days = fields.Integer(string='Remaining Days', tracking=True, compute='_compute_expiry')
    expiry_date = fields.Date(string="Expiry Date")
    remaining_days = fields.Integer(string="Remaining Days", compute="_compute_remaining_days", store=True)
    doctor_name = fields.Char(string='Medical Done By Doctor Name', tracking=True)
    hospital_name = fields.Char(string='Hospital Name', tracking=True)
    segment_id = fields.Many2one('dev.segment', string='Vehicle Segment', tracking=True)
    remarks = fields.Html(string='Remarks')
    fit_for_job = fields.Boolean(string='Fit For Job', tracking=True)
    image_1920 = fields.Binary(string='Image')
    history_line_ids = fields.One2many('medical.examination.history', 'medical_examination_id', string='History of Driver', tracking=True)
    physical_line_ids = fields.One2many('medical.examination.physical', 'medical_examination_id', string='Physical Examination', tracking=True)
    # physical_category_id = fields.Many2one('physical.category', string='Physical Category', tracking=True)
    physical_category_id = fields.Many2many('physical.category', string='Physical Category', tracking=True)
    # systemic_category_id = fields.Many2one('medical.systemic.category', string='Systemic Category', tracking=True)
    systemic_category_id = fields.Many2many('medical.systemic.category', string='Systemic Category', tracking=True)
    systemic_line_ids = fields.One2many('medical.examination.systemic.line', 'medical_examination_id', string='Systemic Examination Lines', tracking=True)
    # laboratory_category_id = fields.Many2one('laboratory.category', string='Laboratory Category', tracking=True)
    laboratory_category_id = fields.Many2many('laboratory.category', string='Laboratory Category', tracking=True)
    laboratory_ids = fields.One2many('medical.laboratory', 'medical_examination_id', string='Laboratory Investigations',
                                     tracking=True)
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('doc_number', 'New') == 'New':
                vals['doc_number'] = self.env['ir.sequence'].next_by_code('waste.disposal') or 'New'
        return super().create(vals_list)

    @api.onchange('date')
    def _onchange_date(self):
        for rec in self:
            if rec.date:
                rec.expiry_date = rec.date + relativedelta(years=1)

    @api.depends('expiry_date')
    def _compute_remaining_days(self):
        today = fields.Date.today()
        for rec in self:
            if rec.expiry_date:
                rec.remaining_days = (rec.expiry_date - today).days
            else:
                rec.remaining_days = 0


    # @api.onchange('systemic_category_id')
    # def _onchange_systemic_category_id(self):
    #     if self.systemic_category_id:
    #         lines = []
    #         for line in self.systemic_category_id.line_ids:
    #             lines.append((0, 0, {
    #                 'line_id': line.id,
    #                 'code': line.code,
    #                 'systemic_element': line.systemic_element,
    #                 'value': False,  # default empty
    #             }))
    #         self.systemic_line_ids = lines
    #     else:
    #         self.systemic_line_ids = [(5, 0, 0)]

    @api.onchange('systemic_category_id')
    def _onchange_systemic_category_id(self):

        if not self.systemic_category_id:
            self.systemic_line_ids = [(5, 0, 0)]
            return

        lines = []
        added_lines = set()

        for category in self.systemic_category_id:
            for line in category.line_ids:

                # avoid duplicate line_id
                if line.id not in added_lines:
                    lines.append((0, 0, {
                        'line_id': line.id,
                        'code': line.code,
                        'systemic_element': line.systemic_element,
                        'value': False,
                    }))
                    added_lines.add(line.id)

        self.systemic_line_ids = [(5, 0, 0)] + lines

    # @api.onchange('physical_category_id')
    # def _onchange_physical_category_id(self):
    #     if self.physical_category_id:
    #         lines = []
    #         for line in self.physical_category_id.line_ids:
    #             lines.append((0, 0, {
    #                 'element_id': line.element_id.id,
    #                 'uom_id': line.uom_id.id if line.uom_id else False,
    #                 'value': False,
    #             }))
    #         self.physical_line_ids = lines
    #     else:
    #         self.physical_line_ids = [(5, 0, 0)]

    @api.onchange('physical_category_id')
    def _onchange_physical_category_id(self):

        if not self.physical_category_id:
            self.physical_line_ids = [(5, 0, 0)]
            return

        lines = []
        added_elements = set()

        for category in self.physical_category_id:
            for line in category.line_ids:
                if line.element_id.id not in added_elements:
                    lines.append((0, 0, {
                        'element_id': line.element_id.id,
                        'uom_id': line.uom_id.id if line.uom_id else False,
                        'value': False,
                    }))
                    added_elements.add(line.element_id.id)

        self.physical_line_ids = [(5, 0, 0)] + lines
    
    # @api.onchange('laboratory_category_id')
    # def _onchange_laboratory_category_id(self):
    #     if self.laboratory_category_id:
    #         lines = []
    #         for line in self.laboratory_category_id.line_ids:
    #             lines.append((0, 0, {
    #                 'laboratory_test_id': line.laboratory_test_id.id,
    #                 'result': False,
    #                 'doctor_comments': False,
    #             }))
    #         self.laboratory_ids = lines
    #     else:
    #         self.laboratory_ids = [(5, 0, 0)]

    @api.onchange('laboratory_category_id')
    def _onchange_laboratory_category_id(self):

        if not self.laboratory_category_id:
            self.laboratory_ids = [(5, 0, 0)]
            return

        lines = []
        added_tests = set()

        for category in self.laboratory_category_id:
            for line in category.line_ids:

                if line.laboratory_test_id.id not in added_tests:
                    lines.append((0, 0, {
                        'laboratory_test_id': line.laboratory_test_id.id,
                        'result': False,
                        'doctor_comments': False,
                    }))
                    added_tests.add(line.laboratory_test_id.id)

        self.laboratory_ids = [(5, 0, 0)] + lines

    @api.onchange('employee_id')
    def _onchange_employee_id(self):
        for rec in self:
            if rec.employee_id:
                employee = rec.employee_id
                rec.employee_code = employee.employee_code
                rec.father_name = employee.father_name
                rec.company_name = employee.company_id.name or ''
                rec.cnic = employee.cnic_no or employee.cnic_no or ''
                if employee.birthday:
                    rec.age = (fields.Date.today().year - employee.birthday.year)
                else:
                    rec.age = 0
            else:
                rec.employee_code = False
                rec.father_name = False
                rec.company_name = False
                rec.cnic = False
                rec.age = 0


    other_exam_count = fields.Integer(string='Other Examinations', compute='_compute_other_exam_count')

    @api.depends('employee_id')
    def _compute_other_exam_count(self):
        for record in self:
            if record.employee_id:
                count = self.env['medical.examination'].search_count([
                    ('employee_id', '=', record.employee_id.id),
                    ('id', '!=', record.id)
                ])
                record.other_exam_count = count
            else:
                record.other_exam_count = 0

    def action_view_other_examinations(self):
        self.ensure_one()
        if not self.employee_id:
            return {'type': 'ir.actions.act_window_close'}

        exams = self.env['medical.examination'].search([
            ('employee_id', '=', self.employee_id.id),
            ('id', '!=', self.id)
        ])
        action = self.env["ir.actions.actions"]._for_xml_id('dev_vehicle_incident.action_medical_examination')
        if len(exams) > 1:
            action['domain'] = [('id', 'in', exams.ids)]
        elif len(exams) == 1:
            form_view = self.env.ref('dev_vehicle_incident.view_medical_examination_form')
            action['views'] = [(form_view.id, 'form')]
            action['res_id'] = exams.id
        else:
            action = {'type': 'ir.actions.act_window_close'}
        return action

    def action_view_employee(self):
        """Open the related Employee form in a new window."""
        self.ensure_one()
        if not self.employee_id:
            return {'type': 'ir.actions.act_window_close'}
        action = self.env["ir.actions.actions"]._for_xml_id('dev_garage_workshop.action_fleet_employee_menu')
        form_view = self.env.ref('dev_garage_workshop.view_hr_employee_custom_form')

        action.update({
            'views': [(form_view.id, 'form')],
            'res_id': self.employee_id.id,
            'domain': [('id', '=', self.employee_id.id)],
            'context': {'default_id': self.employee_id.id},
        })
        return action


class MedicalHistoryName(models.Model):
    _name = 'medical.history.name'
    _description = 'Medical History Name'

    name = fields.Char(string='History Name', required=True)


class MedicalExaminationHistory(models.Model):
    _name = 'medical.examination.history'
    _description = 'Medical Examination History'

    medical_examination_id = fields.Many2one('medical.examination', string='Medical Examination', ondelete='cascade')
    history_name_id = fields.Many2one('medical.history.name', string='History Name', required=True)
    detail = fields.Char(string='Detail')
    is_checked = fields.Boolean(string='Checked')


class MedicalPhysicalElement(models.Model):
    _name = 'medical.physical.element'
    _description = 'Medical Physical Element'

    name = fields.Char(string='Element', required=True)


class MedicalExaminationPhysical(models.Model):
    _name = 'medical.examination.physical'
    _description = 'Medical Examination Physical'

    medical_examination_id = fields.Many2one('medical.examination', string='Medical Examination', ondelete='cascade')
    element_id = fields.Many2one('medical.physical.element', string='Element', required=True)
    uom_id = fields.Many2one('uom.uom', string='Unit')
    value = fields.Char(string='Value')


class MedicalSystemicCategory(models.Model):
    _name = 'medical.systemic.category'
    _description = 'Systemic Examination Category'

    name = fields.Char(string='Category', required=True)
    line_ids = fields.One2many('medical.systemic.line', 'category_id', string='Systemic Lines')


class MedicalSystemicLine(models.Model):
    _name = 'medical.systemic.line'
    _description = 'Systemic Examination Line'

    category_id = fields.Many2one('medical.systemic.category', string='Category')
    code = fields.Char(string='Code')
    systemic_element = fields.Char(string='Systemic Element')


class MedicalExaminationLine(models.Model):
    _name = 'medical.examination.systemic.line'
    _description = 'Medical Examination Line'

    medical_examination_id = fields.Many2one('medical.examination', string='Medical Examination')
    line_id = fields.Many2one('medical.systemic.line', string='Category')
    code = fields.Char(string='Code')
    systemic_element = fields.Char(string='Systemic Element')
    value = fields.Selection([
        ('yes', 'Yes'),
        ('no', 'No'),
        ('corrected', 'Corrected'),
        ('uncorrected', 'Uncorrected'),
        ('normal', 'Normal'),
        ('abnormal', 'Abnormal'),
    ], string='Value')


class MedicalLaboratory(models.Model):
    _name = 'medical.laboratory'
    _description = 'Laboratory Investigation'

    medical_examination_id = fields.Many2one('medical.examination', string='Medical Examination', required=True)
    laboratory_test_id = fields.Many2one('predefined.laboratory', string='Test Name', required=True)
    result = fields.Selection([('positive','Positive'),('negative','Negative'),('normal','Normal'),('abnormal','Abnormal')], string='Result')
    doctor_comments = fields.Text(string='Doctor Comments')


class PredefinedLaboratory(models.Model):
    _name = 'predefined.laboratory'
    _description = 'Predefined Laboratory'

    name = fields.Char(string='Test Name', required=True)



# =========physical examination======================

class PhysicalCategory(models.Model):
    _name = 'physical.category'
    _description = 'Physical Examination Category'

    name = fields.Char(string='Category', required=True)
    line_ids = fields.One2many('physical.category.line', 'category_id', string='Physical Lines')


class PhysicalCategoryLine(models.Model):
    _name = 'physical.category.line'
    _description = 'Physical Examination Line'

    category_id = fields.Many2one('physical.category', string='Category')
    element_id = fields.Many2one('medical.physical.element', string='Element', required=True)
    uom_id = fields.Many2one('uom.uom', string='Unit')


# =========laboratory investigation======================

class LaboratoryCategory(models.Model):
    _name = 'laboratory.category'
    _description = 'Laboratory Investigation Category'

    name = fields.Char(string='Category', required=True)
    line_ids = fields.One2many('laboratory.category.line', 'category_id', string='Laboratory Lines')


class LaboratoryCategoryLine(models.Model):
    _name = 'laboratory.category.line'
    _description = 'Laboratory Investigation Line'

    category_id = fields.Many2one('laboratory.category', string='Category')
    laboratory_test_id = fields.Many2one('predefined.laboratory', string='Test Name', required=True)
        