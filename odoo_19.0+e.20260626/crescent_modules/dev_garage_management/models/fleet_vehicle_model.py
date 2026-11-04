# -*- coding: utf-8 -*-
from odoo import models, fields, api

class FleetVehicleModel(models.Model):
    _inherit = 'fleet.vehicle.model'

    vehicle_ids = fields.One2many('fleet.vehicle', 'model_id', string='Vehicles')
    all_license_plates = fields.Char(string='License Plates', compute='_compute_all_license_plates', store=True)

    @api.depends('vehicle_ids.license_plate')
    def _compute_all_license_plates(self):
        for rec in self:
            plates = rec.vehicle_ids.mapped('license_plate')
            rec.all_license_plates = ", ".join(filter(None, plates))
