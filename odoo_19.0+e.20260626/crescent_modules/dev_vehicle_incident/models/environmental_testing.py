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

class EnvironmentalTesting(models.Model):
    _name = 'environmental.testing'
    _description = 'Environmental Testing'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(
        string='Environmental Testing #',
        required=True,
        copy=False,
        readonly=True,
        default='New',
        tracking=True
    )
    test_date = fields.Datetime(
        string='Test Date',required=True,
        tracking=True
    )
    test_conducted_by = fields.Char(
        string='Test Conducted By',required=True,
        tracking=True
    )
    location_id = fields.Many2one(
        'dev.location',
        string='Location',
        tracking=True
    )
    test_type = fields.Selection([
        ('lux', 'Lux Test'),
        ('drinking_water', 'Drinking Water Test'),
        ('waste_water', 'Waste Water Test'),
        ('other', 'Other')
    ], string='Type of Test', tracking=True)
    test_result = fields.Text(
        string='Test Result',
        tracking=True
    )
    expiry_date = fields.Date(
        string='Expiry Date',required=True,
        tracking=True
    )
    status = fields.Selection([
        ('valid', 'Valid'),
        ('due', 'Due'),
        ('done', 'Done')
    ], string='Status', default='due', tracking=True)
    certificate_attachment = fields.Binary(
        string='Certificate',
        help='Attach certificate document'
    )
    certificate_filename = fields.Char(string='Filename')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('environmental.testing') or 'New'
        return super(EnvironmentalTesting, self).create(vals_list)

