# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class HrEmployee(models.Model):
    """Employee Information Form fields.

    Everything the classic paper "Employee Information Form" contains that
    standard Odoo does not already cover. Standard fields reused as-is:
    name, identification_id (NID), passport_id, sex, marital,
    spouse_complete_name, birthday, private_* address, emergency_contact,
    emergency_phone, certificate/study_field/study_school, job_id,
    department_id, country_id (nationality).
    """
    _inherit = 'hr.employee'

    # ------------------------------------------------------------------
    # Part I — Personal information
    # ------------------------------------------------------------------
    father_name = fields.Char(
        string="Father's Name", groups="hr.group_hr_user", tracking=True)
    mother_name = fields.Char(
        string="Mother's Name", groups="hr.group_hr_user", tracking=True)
    religion = fields.Selection([
        ('islam', 'Islam'),
        ('hinduism', 'Hinduism'),
        ('christianity', 'Christianity'),
        ('buddhism', 'Buddhism'),
        ('others', 'Others'),
    ], string='Religion', groups="hr.group_hr_user", tracking=True)
    freedom_fighter = fields.Boolean(
        string='Freedom Fighter', groups="hr.group_hr_user",
        help='Tick if mentioned in the service record/book.')
    tin_number = fields.Char(
        string='TIN', groups="hr.group_hr_user", tracking=True,
        help='Tax Identification Number')

    # Present address extras (street/city/zip reuse the standard private_*)
    present_upazilla = fields.Char(
        string='Present Upazilla/PS', groups="hr.group_hr_user")
    present_district = fields.Char(
        string='Present District', groups="hr.group_hr_user")

    # Permanent address
    permanent_same_as_present = fields.Boolean(
        string='Same as Present Address', groups="hr.group_hr_user")
    permanent_street = fields.Char(
        string='Permanent Address', groups="hr.group_hr_user")
    permanent_upazilla = fields.Char(
        string='Permanent Upazilla/PS', groups="hr.group_hr_user")
    permanent_district = fields.Char(
        string='Permanent District', groups="hr.group_hr_user")
    permanent_zip = fields.Char(
        string='Permanent Post Code', groups="hr.group_hr_user")

    # Emergency contact extras (name/phone reuse the standard fields)
    emergency_contact_relation = fields.Char(
        string='Emergency Contact Relation', groups="hr.group_hr_user")
    emergency_contact_address = fields.Char(
        string='Emergency Contact Address', groups="hr.group_hr_user")

    # ------------------------------------------------------------------
    # Part II — Service information
    # ------------------------------------------------------------------
    first_joining_date = fields.Date(
        string='First Joining Date', groups="hr.group_hr_user", tracking=True,
        help='First joining date in service.')
    first_designation = fields.Char(
        string='Designation at First Appointment', groups="hr.group_hr_user")
    cadre_name = fields.Char(
        string='Name of Cadre', groups="hr.group_hr_user",
        help='Ignore if non-cadre.')
    present_post_joining_date = fields.Date(
        string='Joining Date in Present Post', groups="hr.group_hr_user")
    employee_class = fields.Selection([
        ('1', 'Class 1'),
        ('2', 'Class 2'),
        ('3', 'Class 3'),
        ('4', 'Class 4'),
    ], string='Class', groups="hr.group_hr_user")
    office_name = fields.Char(
        string='Name of the Office', groups="hr.group_hr_user")
    place_of_posting = fields.Char(
        string='Present Place of Posting', groups="hr.group_hr_user")
    ddo_designation = fields.Char(
        string='Designation of DDO', groups="hr.group_hr_user",
        help='In case of non-gazetted staff.')
    accounts_office = fields.Char(
        string='Name of Accounts Office', groups="hr.group_hr_user")
    ministry_division = fields.Char(
        string='Ministry/Division', groups="hr.group_hr_user")
    appointment_nature = fields.Selection([
        ('permanent', 'Permanent'),
        ('probation', 'Probation'),
        ('temporary', 'Temporary'),
        ('adhoc', 'Ad-hoc'),
        ('contractual', 'Contractual'),
    ], string='Nature of Appointment', groups="hr.group_hr_user",
        tracking=True)
    pay_scale = fields.Char(
        string='Present Scale of Pay', groups="hr.group_hr_user")
    basic_pay = fields.Monetary(
        string='Basic Pay', currency_field='info_form_currency_id',
        groups="hr.group_hr_user")
    info_form_currency_id = fields.Many2one(
        'res.currency', string='Info Form Currency',
        default=lambda self: self.env.company.currency_id,
        groups="hr.group_hr_user")
    increment_date = fields.Date(
        string='Date of Increment', groups="hr.group_hr_user")
    gpf_account_number = fields.Char(
        string='GPF/PF Account Number', groups="hr.group_hr_user",
        help='General Provident Fund / Provident Fund account number.')

    # ------------------------------------------------------------------
    # Part III — Related tables
    # ------------------------------------------------------------------
    education_line_ids = fields.One2many(
        'hr.employee.education.line', 'employee_id',
        string='Educational Background', groups="hr.group_hr_user")
    previous_job_ids = fields.One2many(
        'hr.employee.previous.job', 'employee_id',
        string='Previous Employment', groups="hr.group_hr_user")
    nominee_ids = fields.One2many(
        'hr.employee.nominee', 'employee_id',
        string='Nominees', groups="hr.group_hr_user")
    reference_ids = fields.One2many(
        'hr.employee.reference', 'employee_id',
        string='References', groups="hr.group_hr_user")

    @api.onchange('permanent_same_as_present',
                  'private_street', 'private_street2', 'private_city',
                  'private_zip', 'present_upazilla', 'present_district')
    def _onchange_permanent_same_as_present(self):
        for employee in self:
            if employee.permanent_same_as_present:
                street = ', '.join(filter(None, [
                    employee.private_street, employee.private_street2,
                    employee.private_city]))
                employee.permanent_street = street or employee.permanent_street
                employee.permanent_upazilla = employee.present_upazilla
                employee.permanent_district = employee.present_district
                employee.permanent_zip = employee.private_zip

    @api.constrains('nominee_ids')
    def _check_nominee_share(self):
        for employee in self:
            total = sum(employee.nominee_ids.mapped('share_percentage'))
            if total > 100:
                raise ValidationError(_(
                    'Total nominee share cannot exceed 100%% '
                    '(currently %.2f%%).', total))
