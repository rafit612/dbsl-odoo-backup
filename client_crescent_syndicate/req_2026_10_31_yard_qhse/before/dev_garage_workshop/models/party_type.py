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

class PartyType(models.Model):
    _name = 'party.type'
    _description = 'Party Type'

    name = fields.Char(string='Name', required=True)
    code = fields.Char(string='Code')