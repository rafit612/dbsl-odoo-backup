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
from datetime import datetime

class GateInOut(models.Model):
    _name = 'gate.in.out'
    _description = 'Gate In / Out Entry'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Visit #', required=True, copy=False, readonly=True,default='New')

    vehicle_id = fields.Many2one('fleet.vehicle',string="Vehicle #", required=True, tracking=True)
    type = fields.Selection([
        ('equipment', 'Equipment'),
        ('vehicle', 'Vehicle'),
        ('visitor', 'Visitor'),
        ('employee', 'Employee'),
    ], string='Type', required=True)

    digital_gate_pass = fields.Many2one('gate.pass', string="Gate Pass #")
    employee_id = fields.Many2one('hr.employee', string='Employee')
    visitor_name = fields.Char(string='Visitor Name')
    visitor_contact = fields.Char(string='Visitor Contact #')
    purpose_of_visit = fields.Char(string='Purpose of Visit')
    item_description = fields.Text(string='Items Description')

    date = fields.Datetime(string='Date', default=fields.Datetime.now)
    image = fields.Binary(string='Vehicle Image')
    document = fields.Binary(string='Document')
    document_name = fields.Char(string="Document Name")

    status = fields.Selection([
        ('draft', 'Draft'),
        ('in', 'In'),
        ('out', 'Out'),
    ], string='Status', default='draft', tracking=True)

    # in_out_log = fields.Text(string='In/Out Log')
    check_in = fields.Datetime(string='Check In')
    check_in_user_id = fields.Many2one('res.users', string='Check In User')
    check_out = fields.Datetime(string='Check Out')
    check_out_user_id = fields.Many2one('res.users', string='Check Out User')

    @api.onchange('vehicle_id')
    def _onchange_vehicle_id(self):
        for rec in self:
            if rec.vehicle_id:
                rec.employee_id = rec.vehicle_id.employee_id
            else:
                rec.employee_id = False
    
    def action_draft_state(self):
        for rec in self:
            rec.status = 'draft'

    def action_in_state(self):
        for rec in self:
            rec.status = 'in'
            rec.check_in = fields.Datetime.now()
            rec.check_in_user_id = self.env.user.id
    
    def action_out_state(self):
        for rec in self:
            rec.status = 'out'
            rec.check_out = fields.Datetime.now()
            rec.check_out_user_id = self.env.user.id
    
    # @api.constrains('vehicle_id', 'status')
    # def _check_vehicle_in_status(self):
    #     for rec in self:
    #         if rec.status == 'in':
    #             duplicate = self.search([
    #                 ('id', '!=', rec.id),
    #                 ('vehicle_id', '=', rec.vehicle_id.id),
    #                 ('status', '=', 'in')
    #             ], limit=1)
    #             if duplicate:
    #                 raise ValidationError(_("Vehicle %s is already 'In' (Record: %s). Please check out the previous entry before setting another record to 'In'.") % (rec.vehicle_id.display_name, duplicate.name))

    @api.constrains('vehicle_id', 'status')
    def _check_vehicle_in_status(self):
        for rec in self:
            if rec.vehicle_id:
                duplicate = self.search([
                    ('id', '!=', rec.id),
                    ('vehicle_id', '=', rec.vehicle_id.id),
                    ('status', '=', 'in')
                ], limit=1)

                if duplicate:
                    raise ValidationError(_(
                        "Vehicle %s already has an active 'In' record (%s). "
                        "Please check out the previous entry before creating or setting another record to 'In'."
                    ) % (rec.vehicle_id.display_name, duplicate.name))
    
    @api.model_create_multi
    def create(self, vals_list):
        if isinstance(vals_list, dict):
            vals_list = [vals_list]

        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('gate.in.out') or 'New'

        return super().create(vals_list)

