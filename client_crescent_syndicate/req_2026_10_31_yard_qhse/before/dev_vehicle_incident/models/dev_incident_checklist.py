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


class IncidentChecklistCategory(models.Model):
    _name = 'dev.incident.checklist.category'
    _description = 'Incident Checklist Category'

    name = fields.Char(string='Name', required=True)
    checklist_ids = fields.One2many('dev.incident.checklist', 'category_id', string='Checklist')


class IncidentChecklist(models.Model):
    _name = 'dev.incident.checklist'
    _description = 'Incident Checklist (Template)'
    _rec_name = 'code'

    type_id = fields.Many2one("dev.incident.type", string="Incident Type")
    category_id = fields.Many2one("dev.incident.checklist.category", string="Checklist Category")
    code = fields.Char(string='Code')
    question = fields.Text(string='Question', required=True)
    value = fields.Selection([
        ('yes', 'Yes'),
        ('no', 'No'),
        ('na', 'N/A'),
    ], string='Value')
    required = fields.Boolean(string='Required')
    remarks = fields.Text(string='Remarks')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('category_id') and (not vals.get('code') or vals.get('code') == 'NEW'):
                category_id = vals['category_id']
                last_count = self.search_count([
                    ('category_id', '=', category_id)
                ])
                vals['code'] = str(last_count + 1)
        return super().create(vals_list)


class IncidentChecklistLine(models.Model):
    _name = 'dev.incident.checklist.line'
    _description = 'Incident Checklist Line'

    incident_id = fields.Many2one("dev.incident", string="Incident", ondelete="cascade")
    category_id = fields.Many2one("dev.incident.checklist.category", string="Checklist Category")
    code = fields.Char(string='Code', readonly=True)
    question = fields.Text(string='Question', required=True)
    value = fields.Selection([
        ('yes', 'Yes'),
        ('no', 'No'),
        ('na', 'N/A'),
    ], string='Value')
    required = fields.Boolean(string='Required')
    remarks = fields.Text(string='Remarks')
