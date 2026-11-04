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

class ImmediateCause(models.Model):
    _name = 'immediate.cause'
    _description = 'Immediate Cause'

    name = fields.Char(string='Immediate Cause')
    immediate_cause_ids = fields.Many2many('dev.immediate.cause',string='Immediate Causes')
    investigation_result = fields.Html(string='Investigation Result')
    incident_id = fields.Many2one(
        'dev.incident',
        string="Incident",
        ondelete="cascade"
    )


class DevImmediateCause(models.Model):
    _name = 'dev.immediate.cause'
    _description = 'Immediate Cause'
    _order = 'name'

    name = fields.Char(string='Immediate Cause', required=True)

