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

class GatePass(models.Model):
    _name = 'gate.pass'
    _description = 'Gate Pass'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Gate Pass #', required=True, copy=False, readonly=True,default='NEW')

    type = fields.Selection([
        ('visitor', 'Visitor'),
        ('employee', 'Employee'),
        ('company_vehicle', 'Company Vehicle'),
    ], string='Type of Gate Pass', required=True)

    item_name = fields.Char(string='Item')
    item_description = fields.Text(string='Item Description / Details')
    vehicle_id = fields.Many2one('fleet.vehicle',string='Vehicle #')
    date = fields.Datetime(string='Date', default=fields.Datetime.now)
    image = fields.Binary(string='Vehicle Image')
    document = fields.Binary(string='Document')
    document_name = fields.Char(string="Document Name")

    requested_by = fields.Many2one('hr.employee', string='Requested by', default=lambda self: self.env.user)
    approved_by = fields.Many2one('res.users', string='Approved by')
    status = fields.Selection([
        ('draft', 'Draft'),
        ('requested', 'Requested'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    ], string='Status', default='draft', tracking=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals.get('name') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('gate.pass') or 'New'
        records = super().create(vals_list)
        for record in records:
            if record.vehicle_id:
                gate_entry = self.env['gate.in.out'].search([
                    ('vehicle_id', '=', record.vehicle_id.id),
                    ('status', '=', 'in'),
                ], limit=1)
                if gate_entry:
                    gate_entry.digital_gate_pass = record.id
        return records


