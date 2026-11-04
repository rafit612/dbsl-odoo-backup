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

class DevFleetVehicleModel(models.Model):
    _inherit = 'fleet.vehicle.model'


    notes = fields.Html("Remark")

class DevSegment(models.Model):
    _name = 'dev.segment'
    _description = 'Segment Detail'

    name = fields.Char("Segment")
    notes = fields.Html("Remark")


class DevOwner(models.Model):
    _name = 'dev.owner'
    _description = 'Owner Detail'

    name = fields.Char("Owner")
    notes = fields.Html("Remark")


class DevCylinder(models.Model):
    _name = 'dev.cylinder'
    _description = 'Cylinder Detail'

    name = fields.Char("Cylinder")
    notes = fields.Html("Remark")


class DevVehicleMake(models.Model):
    _name = 'dev.vehicle.make'
    _description = 'Vehicle Make'

    name = fields.Char("Vehicle")
    notes = fields.Html("Remark")


class DevBodySize(models.Model):
    _name = 'dev.body.size'
    _description = 'Body Size'

    name = fields.Char("Body Size")
    notes = fields.Html("Remark")

class DevEngineModel(models.Model):
    _name = 'dev.engine.model'
    _description = 'Engine Model'

    name = fields.Char("Engine Model")
    notes = fields.Html("Remark")


class DevEngineCapacity(models.Model):
    _name = 'dev.engine.capacity'
    _description = 'Engine Capacity'

    name = fields.Char("Engine Capacity")
    notes = fields.Html("Remark")

class DevEngineMake(models.Model):
    _name = 'dev.engine.make'
    _description = 'Engine Make'

    name = fields.Char("Engine Make")
    notes = fields.Html("Remark")


class DevFleetColor(models.Model):
    _name = 'dev.fleet.color'
    _description = 'Fleet Color'

    name = fields.Char("Fleet Color")
    notes = fields.Html("Remark")

class DevTireSize(models.Model):
    _name = 'dev.tire.size'
    _description = 'Tire Size'

    name = fields.Char("Tire Size")
    notes = fields.Html("Remark")

class DevTransmissionMake(models.Model):
    _name = 'dev.transmission.make'
    _description = 'Transmission Make'

    name = fields.Char("Transmission Make")
    notes = fields.Html("Remark")

class DevTransmissionModel(models.Model):
    _name = 'dev.transmission.model'
    _description = 'Transmission Model'

    name = fields.Char("Transmission Model")
    notes = fields.Html("Remark")

class DevFuelTankCapacity(models.Model):
    _name = 'dev.fuel.tank.capacity'
    _description = 'Fuel Tank Capacity'

    name = fields.Char("Fuel Tank Capacity")
    notes = fields.Html("Remark")

class DevNoofAxles(models.Model):
    _name = 'dev.noofaxles'
    _description = 'NoofAxles'

    name = fields.Char("No of Axles")
    notes = fields.Html("Remark")

class DevFlyJibLength(models.Model):
    _name = 'dev.fly.jib.length'
    _description = 'Fly Jib Length'

    name = fields.Char("Fly Jib Length")
    notes = fields.Html("Remark")

class DevUnladenWeight(models.Model):
    _name = 'dev.unladen.weight'
    _description = 'Unladen Weight'

    name = fields.Char("Unladen Weight")
    notes = fields.Html("Remark")

class DevNoOfWheels(models.Model):
    _name = 'dev.noof.wheels'
    _description = 'No Of Wheels'

    name = fields.Char("No Of Wheels")
    notes = fields.Html("Remark")

class DevDepartment(models.Model):
    _name = 'dev.department'
    _description = 'Department'

    name = fields.Char("Department")
    notes = fields.Html("Remark")

class DevEngineOilCapacity(models.Model):
    _name = 'dev.engine.oil.capacity'
    _description = 'Engine Oil Capacity'

    name = fields.Char("Engine Oil Capacity")
    notes = fields.Html("Remark")

class DevTankSize(models.Model):
    _name = 'dev.tank.size'
    _description = 'Tank Size'

    name = fields.Char("Tank Size")
    notes = fields.Html("Remark")

class DevHydraulicTankCapacity(models.Model):
    _name = 'dev.hydraulic.tank.capacity'
    _description = 'Hydraulic Tank Capacity'

    name = fields.Char("Hydraulic Tank Capacity")
    notes = fields.Html("Remark")

class DevRegisteredWeight(models.Model):
    _name = 'dev.registered.weight'
    _description = 'Registered Weight'

    name = fields.Char("Registered Weight")
    notes = fields.Html("Remark")

class DevBoomLengthJibLength(models.Model):
    _name = 'boom.length.fly.jib.length'
    _description = 'Boom Length With Fly Jib Length'

    name = fields.Char("Registered Weight")
    notes = fields.Html("Remark")

class DevMaximumLadenWeight(models.Model):
    _name = 'dev.maximum.laden.weight'
    _description = 'Maximum Laden Weight'

    name = fields.Char("Maximum Laden Weight")
    notes = fields.Html("Remark")

class DevBoomLength(models.Model):
    _name = 'dev.boom.length'
    _description = 'Boom Length'

    name = fields.Char("Boom Length")
    notes = fields.Html("Remark")


class FleetTyreBrand(models.Model):
    _name = 'fleet.tyre.brand'
    _description = 'Tyre Brand'

    name = fields.Char("Brand Name", required=True)
    image = fields.Image("Image")

class DevTrailerSize(models.Model):
    _name = 'dev.trailer.size'
    _description = 'Trailer Size'

    name = fields.Char("Trailer Size", required=True)

class DevTrailerType(models.Model):
    _name = 'dev.trailer.type'
    _description = 'Trailer Type'

    name = fields.Char("Trailer Type", required=True)

class QHSCTemplate(models.Model):
    _name = 'qhsc.template'
    _description = 'QHSE Template'

    name = fields.Char("QHSE Template", required=True)
    client_id = fields.Many2one('res.partner', string="Client")
    template_line_ids = fields.One2many('project.qhsc.template.line', 'template_id', string="QHSE Templates Line")

class FleetWorkshop(models.Model):
    _name = 'fleet.workshop'
    _description = 'Fleet Workshop'

    code = fields.Char(string="Sub Code")
    name = fields.Char(string="Workshop", required=True)
    is_company_owned = fields.Boolean(string="Company Owned")
    vendor_id = fields.Many2one('res.partner', string="Vendor")
    city_id = fields.Many2one('dev.city.registered', string="City")
    cost_center_id = fields.Many2one('account.analytic.account', string="Cost Center")
    all_city = fields.Boolean(string="All")
    address = fields.Text(string="Address")
    phone = fields.Char(string="Phone")
    fax = fields.Char(string="Fax")
    email = fields.Char(string="Email")
    remarks = fields.Text(string="Remarks")

class ContractType(models.Model):
    _name = 'contract.type'
    _description = 'Contract Type'

    name = fields.Char("Contract Type", required=True)


class ProjectType(models.Model):
    _name = 'project.type'
    _description = 'Project Type'

    name = fields.Char("Project Type", required=True)

class DocumentType(models.Model):
    _name = 'document.type'
    _description = 'Project Type'

    name = fields.Char("Document Type", required=True)


class DevLocation(models.Model):
    _name = 'dev.location'
    _description = 'Location'

    name = fields.Char("Location")
