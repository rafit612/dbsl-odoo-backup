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


class CalibrationTransaction(models.Model):
    _name = 'calibration.transaction'
    _description = 'Calibration Transaction'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(
        string='Calibration Transaction #',
        required=True,
        copy=False,
        readonly=True,
        default='New',
        tracking=True
    )
    calibration_date = fields.Datetime(
        string='Calibration Date',
        tracking=True, required=True
    )
    calibration_by = fields.Char(
        string='Calibration By',
        help='Name of person who performed the calibration',
        tracking=True, required=True
    )
    remarks = fields.Text(
        string='Remarks',
        help='Add remarks if any',
        tracking=True
    )
    next_calibration_date = fields.Date(
        string='Next Calibration Date',
        help='Date when next calibration is due',
        tracking=True
    )
    vehicle_id = fields.Many2one(
        'fleet.vehicle',
        string='Vehicle',
        tracking=True,
    )
    equipment_id = fields.Many2one(
        'dev.maintenance.equipment',
        string='Equipment',
        tracking=True,
    )
    partner_id = fields.Many2one('res.partner',string='Calibration By Vendor')

    status = fields.Selection([
        ('draft', 'Draft'),
        ('completed', 'Completed')], 
        string='Status', default='draft', required=True, tracking=True)
    
    
    
    def draft_state(self):
        self.status = 'draft'
    
    def completed_state(self):
        self.status = 'completed'
    
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('calibration.transaction') or 'New'
        return super().create(vals_list)
    
    
    
    
    
        
        
