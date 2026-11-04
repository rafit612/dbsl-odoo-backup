# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import models, fields

class DriverInfo(models.Model):
    _inherit = 'res.partner'


    employee_code = fields.Char("Employee Code" , tracking=True)
    account_code = fields.Char("Account Code")
    hiring_date = fields.Date("Hiring Date")
    birth_date = fields.Date("Bo Date" ,tracking=True)
    license_no = fields.Char("License No")
    is_driver = fields.Boolean(string="Is Driver" , tracking=True)
    is_insurer = fields.Boolean(string='Is Insurer' , tracking=True)
    license_expire = fields.Date("License Expiry" , tracking=True)
    bank_ac = fields.Char("Bank A/c")
    nic_no = fields.Char("NIC No")
    nic_expiry = fields.Date("NIC Expiry")
    accident_line_ids = fields.One2many('dev.accident.detail', 'driver_id', string="Accident Details")
    driven_line_ids = fields.One2many('fleet.driver.driven', 'driver_id', string="Driven Details")

    short_name = fields.Char("Short Name")
    print_name = fields.Char("Print Name")
    category = fields.Selection([
        ('cement_customer', 'CEMENT CUSTOMER'),
        ('retail_customer', 'RETAIL CUSTOMER'),
        ('dealer', 'DEALER'),
    ], string="Category")

    account_code = fields.Char("Account Code")
    account_name = fields.Char("Account Name")

    ntn = fields.Char("NTN #")
    sntn = fields.Char("SNTN #")
    pntn = fields.Char("PNTN #")
    kpra = fields.Char("KPRA #")
    strn = fields.Char("STRN #")
    btnn = fields.Char("BTNN #")
    kntn = fields.Char("KNTN #")
    due_days = fields.Integer("Due Days")

    location_type = fields.Selection([
        ('head_office', 'Head Office'),
        ('branch', 'Branch'),
        ('site', 'Site'),
    ], string="Location Type")
    web = fields.Char("Web")
    fax = fields.Char("Fax")
    contact_person = fields.Char("Contact Person")
    designation_id = fields.Many2one('hr.job', string="Designation")
    reference = fields.Char("Reference: Party / Person / CNIC")
    requested_date = fields.Date("Requested Date")

    faf_applicable = fields.Boolean(string="FAF Applicable")
    base_fuel_rate = fields.Float(string="Base Fuel Rate")
    fuel_factor = fields.Float(string="% Fuel Factor")
    allow_general_account = fields.Boolean(string="Allow General Account")
    party_type_ids = fields.Many2many('party.type', string='Party Types')

