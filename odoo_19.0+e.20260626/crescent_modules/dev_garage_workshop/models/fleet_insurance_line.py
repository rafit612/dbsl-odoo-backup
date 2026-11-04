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

class FleetInsuranceLine(models.Model):
    _name = 'fleet.insurance.line'
    _description = 'Fleet Meter Line'

    vehicle_id = fields.Many2one('fleet.vehicle', string="Vehicle", ondelete='cascade')
    insurer_id = fields.Many2one(
        'res.partner',
        string="Insurer",
        domain="[('is_insurer', '=', True)]"
    )
    policy_no = fields.Char(string="Policy Number")
    start_date = fields.Date(string="Start Date")
    expiry_date = fields.Date(string="Expiry Date")
    sum_insured = fields.Float(string="Sum Insured")
    premium_amt = fields.Float(string="Premium Amount")


class DriverLineDetail(models.Model):
    _name = 'driver.line.detail'
    _description = 'Driver Line Detail'

    vehicle_id = fields.Many2one('fleet.vehicle', string="Vehicle", ondelete='cascade')
    driver_id = fields.Many2one(
        'res.partner',
        string="Invisible Driver",
        domain="[('is_driver', '=', True)]",
        ondelete='cascade'
    )
    employee_id = fields.Many2one(
        'hr.employee',
        string="Driver",
        ondelete='cascade'
    )

    start_date = fields.Date(string="Start Date")
    end_date = fields.Date(string="End Date")
    notes = fields.Text(string="Notes")


class DriverHelperLineDetail(models.Model):
    _name = 'driver.helper.line.detail'
    _description = 'Driver Helper Line Detail'

    vehicle_id = fields.Many2one('fleet.vehicle', string="Vehicle", ondelete='cascade')
    driver_id = fields.Many2one(
        'res.partner',
        string="Invisible Driver",
        domain="[('is_driver', '=', True)]",
        ondelete='cascade'
    )
    employee_id = fields.Many2one(
        'hr.employee',
        string="Driver",
        ondelete='cascade'
    )

    start_date = fields.Date(string="Start Date")
    end_date = fields.Date(string="End Date")
    notes = fields.Text(string="Notes")
