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


class FleetInspectionChecklist(models.Model):
    _name = 'fleet.inspection.checklist'
    _description = 'Fleet Inspection Checklist'

    name = fields.Char(string='Checklist No')
    date = fields.Date(string='Date', required=True)
    time = fields.Float(string='Time', required=True)
    frequency = fields.Selection([
        ('daily', 'Daily'),
        ('weekly', 'Weekly'),
        ('monthly', 'Monthly'),
    ], string='Frequency')
    location = fields.Many2one('stock.location', string='Location')
    checked_by = fields.Many2one('res.users', string='Checked By')
    # template_id = fields.Many2one('fleet.inspection.template', string='Template')
    vehicle_id = fields.Many2one('fleet.vehicle', string='Vehicle', required=True)

    line_ids = fields.One2many('fleet.inspection.checklist.line', 'checklist_id', string='Checklist Lines')


class FleetInspectionChecklistLine(models.Model):
    _name = 'fleet.inspection.checklist.line'
    _description = 'Fleet Inspection Checklist Line'

    checklist_id = fields.Many2one('fleet.inspection.checklist', string='Checklist')
    group_name = fields.Char(string='Group')
    item_name = fields.Char(string='Checklist Item')
    status = fields.Selection([
        ('ok', 'OK'),
        ('not_ok', 'Not OK'),
    ], string='Status')
    comments = fields.Char(string='Comments')
    repair_required = fields.Boolean(string='Repair Required')


