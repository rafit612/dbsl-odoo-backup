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

class WasteDisposal(models.Model):
    _name = 'waste.disposal'
    _description = 'Waste Disposal'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'doc_number'

    doc_number = fields.Char(string='Disposal Doc #', readonly=True, copy=False, default='New', tracking=True)
    disposal_date = fields.Datetime(string='Disposal Date', required=True, tracking=True)
    location = fields.Many2one('dev.location',string='Disposal Location', required=True)
    vehicle_id = fields.Many2one('fleet.vehicle',string='Vehicle #', required=True)
    arrival_time = fields.Datetime(string='Arrival Time')
    departure_time = fields.Datetime(string='Departure Time')
    waste_type_id = fields.Many2one('waste.type', string='Type of Waste', required=True)
    remarks = fields.Text(string='Remarks')

    line_ids = fields.One2many('waste.disposal.line', 'disposal_id', string='Waste Items')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('doc_number', 'New') == 'New':
                vals['doc_number'] = self.env['ir.sequence'].next_by_code('waste.disposal') or 'New'
        return super().create(vals_list)


class WasteDisposalLine(models.Model):
    _name = 'waste.disposal.line'
    _description = 'Waste Disposal Line'

    disposal_id = fields.Many2one('waste.disposal', string='Disposal Reference', required=True, ondelete='cascade')
    waste_type_id = fields.Many2one('waste.type', string='Type of Waste', required=True)
    quantity = fields.Float(string='Quantity', required=True)
    uom_id = fields.Many2one('uom.uom', string='Unit', required=True)
    total = fields.Float(string='Total', compute='_compute_total', store=True)

    @api.depends('quantity')
    def _compute_total(self):
        for line in self:
            # Assuming total = quantity for simplicity, modify if needed
            line.total = line.quantity

class WasteType(models.Model):
    _name = 'waste.type'
    _description = 'Waste Type'

    name = fields.Char(string='Waste Type', required=True)

