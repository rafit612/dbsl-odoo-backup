##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################
from odoo import models, fields, api

class ExternalClientVehicle(models.Model):
    _name = 'external.client.vehicle'
    _description = 'External Client Vehicle'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    client_id = fields.Many2one(
        'res.partner',
        string='Client',
        required=True,
        tracking=True
    )
    vehicle_ids = fields.One2many(
        'external.client.vehicle.list',
        'external_vehicle_id',
        string="Vehicle List"
    )


class ExternalClientVehicleList(models.Model):
    _name = 'external.client.vehicle.list'
    _description = 'External Client Vehicle List'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    external_vehicle_id = fields.Many2one(
        'external.client.vehicle',
        string="External Vehicle",
        required=True,
        tracking=True
    )

    vehicle_number = fields.Char(string='Vehicle #', required=True, tracking=True)
    city = fields.Char(string='City', required=True, tracking=True)
    make = fields.Char(string='Make', required=True, tracking=True)
    colour = fields.Char(string='Colour', tracking=True)
    engine_number = fields.Char(string='Engine Number', tracking=True)
    chassis_number = fields.Char(string='Chassis Number', tracking=True)
    remarks = fields.Text(string='Remarks', tracking=True)

