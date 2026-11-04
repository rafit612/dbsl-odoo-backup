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

class FleetVehicle(models.Model):
    _inherit = 'fleet.vehicle'

    name = fields.Char("Vehicle Number")
    employee_id = fields.Many2one('hr.employee', string="Drivers")
    supervisor_id = fields.Many2one('res.partner', string="Supervisor")

    # @api.onchange('employee_id')
    # def _onchange_employee_id_sync(self):
    #     if self.employee_id and self.employee_id.work_contact_id:
    #         self.driver_id = self.employee_id.work_contact_id.id
        
    #     elif self.employee_id and self.employee_id.user_id:
    #         self.driver_id = self.employee_id.user_id.partner_id.id
    #     else:
    #         self.driver_id = False
    
    @api.onchange('employee_id')
    def _onchange_employee_id_sync(self):
        if self.employee_id:
            # Sync the standard driver_id (partner)
            driver_id = self.employee_id.work_contact_id.id if self.employee_id.work_contact_id else False
            if not driver_id and self.employee_id.user_id:
                driver_id = self.employee_id.user_id.partner_id.id
            
            self.driver_id = driver_id
            
            # Populate driver_line_ids (One2many)
            # we use (5, 0, 0) to clear the existing list, then (0, 0, vals) to add the current selection.
            self.driver_line_ids = [(5, 0, 0), (0, 0, {
                'employee_id': self.employee_id.id,
                'driver_id': driver_id,
                # 'start_date': fields.Date.today(), # Populating start date as well
            })]
        else:
            self.driver_id = False
            self.driver_line_ids = [(5, 0, 0)]
    
    
    
    salary = fields.Float("Salary")
    cell_no = fields.Integer("Cell NO")
    gl_cost_center = fields.Char("GL Cost Center")
    meter_line_ids = fields.One2many('fleet.meter.line', 'vehicle_id', string="Meter Lines")
    pm_opening_line_ids = fields.One2many('fleet.pm.opening.line', 'vehicle_id', string="PM Opening Lines")
    warranty_line_ids = fields.One2many('fleet.warranty.line', 'vehicle_id', string="Warranty Lines")
    insurance_line_ids = fields.One2many('fleet.insurance.line', 'vehicle_id', string="Insurance Lines")
    driver_line_ids = fields.One2many('driver.line.detail', 'vehicle_id', string="Driver Lines")
    driver_helper_line_ids = fields.One2many('driver.helper.line.detail', 'vehicle_id', string="Driver Helper Lines")
    accident_line_ids = fields.One2many("dev.accident.detail",'vehicle_id',string="Accident")
    gallery_ids = fields.One2many('dev.image.gallery', 'vehicle_id', string='Image Gallery')
    # date = fields.Date("Date")
    note = fields.Html("Note")
    trailer_ids = fields.One2many('fleet.vehicle.trailer', 'vehicle_id', string='Trailers')
    attachment_ids = fields.One2many(
        'ir.attachment', 'res_id',
        domain="[('res_model', '=', 'fleet.vehicle'), ('type', '=', 'binary')]",
        string="Fleet Documents"
    )
    cost_center_id = fields.Many2one('account.analytic.account', string="Cost Center")
    equipment_owner = fields.Selection([('own', 'Own'), ('rented', 'Rented')], string="Equipment Owner")
    tyre_ids = fields.One2many('fleet.vehicle.tyre', 'vehicle_id', string='Tyres')
    assigned_tyre_ids = fields.One2many('fleet.tyre', 'vehicle_id', string='Assigned Tyres')
    tracker_line_ids = fields.One2many('fleet.tracker.line', 'vehicle_id', string="Trackers")
    fuel_log_ids = fields.One2many(
        'vehicle.fuel.log',
        'vehicle_id',
        string="Fuel Logs"
    )
    fuel_log_count = fields.Integer(
        string="Fuel Logs Count",
        compute="_compute_fuel_log_count"
    )
    equipment_ids = fields.One2many(
        'maintenance.equipment',
        'vehicle_id',
        string="Equipment"
    )
    document_ids = fields.One2many(
        'dev.vehicle.document',
        'vehicle_id',
        string="Document"
    )

    def action_view_fuel_logs(self):
        self.ensure_one()
        fuel_log_ids = self.fuel_log_ids.ids
        action = self.env.ref("dev_garage_workshop.action_vehicle_fuel_log").sudo().read()[0]
        if len(fuel_log_ids) > 1:
            action['domain'] = [('id', 'in', fuel_log_ids)]
        elif len(fuel_log_ids) == 1:
            action['views'] = [(self.env.ref('dev_garage_workshop.view_vehicle_fuel_log_form').id, 'form')]
            action['res_id'] = fuel_log_ids[0]
        else:
            return {'type': 'ir.actions.act_window_close'}
        return action

    def _compute_fuel_log_count(self):
        for record in self:
            record.fuel_log_count = len(record.fuel_log_ids.ids)

    equipment_count = fields.Integer(
        string="Equipment Count",
        compute='_compute_equipment_count'
    )

    def _compute_equipment_count(self):
        for vehicle in self:
            vehicle.equipment_count = len(vehicle.equipment_ids)

    def view_equipment(self):
        self.ensure_one()
        equipment_ids = self.equipment_ids.ids
        action = self.env.ref("maintenance.hr_equipment_action").sudo().read()[0]
        if len(equipment_ids) > 1:
            action['domain'] = [('id', 'in', equipment_ids)]
        elif len(equipment_ids) == 1:
            action['views'] = [(self.env.ref('maintenance.hr_equipment_view_form').id, 'form')]
            action['res_id'] = equipment_ids[0]
        else:
            return {'type': 'ir.actions.act_window_close'}
        return action

    documents_count = fields.Integer(
        string="Documents Count",
        compute='_compute_documents_count'
    )

    @api.depends('document_ids')
    def _compute_documents_count(self):
        for vehicle in self:
            vehicle.documents_count = len(vehicle.document_ids)

    def action_view_vehicle_documents(self):
        """Open related vehicle documents in list or form view."""
        self.ensure_one()
        documents = len(self.document_ids)

        if documents == 1:
            # Single document — open form view directly
            form_view = self.env.ref('dev_garage_workshop.form_dev_vehicle_document')
            return {
                'name': 'Document',
                'res_model': 'dev.vehicle.document',
                'res_id': self.document_ids.id,
                'view_mode': 'form',
                'views': [(form_view.id, 'form')],
                'type': 'ir.actions.act_window',
                'target': 'current',
            }

        elif documents > 1:
            # Multiple documents — open tree + form view
            tree_view = self.env.ref('dev_garage_workshop.tree_dev_vehicle_document')
            form_view = self.env.ref('dev_garage_workshop.form_dev_vehicle_document')
            return {
                'name': 'Documents',
                'res_model': 'dev.vehicle.document',
                'type': 'ir.actions.act_window',
                'view_mode': 'list,form',
                'views': [(tree_view.id, 'list'), (form_view.id, 'form')],
                'domain': [('id', 'in', self.document_ids.ids)],
                'target': 'current',
            }

        else:
            return True

class DevImageGallery(models.Model):
    _name = 'dev.image.gallery'
    _description = " Image Gallery"

    name = fields.Char(string="Image Name")
    image = fields.Image(string="Image")
    vehicle_id = fields.Many2one('fleet.vehicle', string="Vehicle")

