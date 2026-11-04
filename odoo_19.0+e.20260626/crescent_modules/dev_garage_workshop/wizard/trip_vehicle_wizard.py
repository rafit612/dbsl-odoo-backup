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

class FleetTripVehicleWizard(models.TransientModel):
    _name = "fleet.trip.vehicle.wizard"
    _description = "Wizard to Change Vehicle"

    vehicle_id = fields.Many2one(
        'fleet.vehicle',
        string="New Vehicle",
        required=True
    )
    contract_id = fields.Many2one(
        'fleet.vehicle.log.contract',
        string="Trip Sheet",
        required=True
    )

    def action_confirm(self):
        self.contract_id.vehicle_id = self.vehicle_id
        return {'type': 'ir.actions.act_window_close'}

