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
from odoo.exceptions import ValidationError

class FleetTripSheet(models.Model):
    _inherit = 'fleet.vehicle.log.contract'
    _rec_name = 'mr_trip_no'

    mr_trip_no = fields.Char(string='M Trip #', default='New', tracking=True)
    start_location_id = fields.Many2one(
        'dev.city.registered',
        string="Start Location",
        tracking=True,
        
    )
    reporting_date = fields.Datetime(string='Reporting Date', tracking=True)
    start_time = fields.Float(string='Start Time', tracking=True)
    end_time = fields.Float(string='End Time', tracking=True)
    vehicle_type = fields.Selection([
        ('own', 'Own'),
        ('rented', 'Rented'),
    ], string="Vehicle Type", tracking=True)
    driver_id = fields.Many2one('res.partner', string="InvisibleDriver Name", tracking=True)
    employee_id = fields.Many2one('hr.employee', string="Driver Name", tracking=True)
    driver_assistant_id = fields.Many2one('res.partner', string="Driver Assistant", tracking=True)
    status = fields.Selection([
        ("upcoming", "Upcoming"),
        ("running", "Running"),
        ("closed", "Closed"),
        ("outgoing", "Outgoing"),
        ("cancel", "Cancelled"),
    ], string=" Contract Status", default="upcoming", tracking=True)
    cost_center_id = fields.Many2one('account.analytic.account', string="Cost Center", tracking=True)
    department = fields.Many2one("dev.department", string="Department", tracking=True)
    supervisor_id = fields.Many2one('res.users', string='Supervisor', tracking=True)
    supervisors_id = fields.Many2one('hr.employee', string='Supervisors', tracking=True)
    client_ref = fields.Char(string='Client Ref #', tracking=True)
    segment_id = fields.Many2one("dev.segment", string="Segment", tracking=True)
    route_id = fields.Many2one('route.planning', string="Route", tracking=True)
    owner_id = fields.Many2one('res.users', string='Owners', tracking=True)
    owners_id  = fields.Many2one('res.partner', string='Owner', tracking=True)
    sub_type_id = fields.Many2one('contract.type', string="Service Sub Type", tracking=True)
    type_id = fields.Many2one('project.type', string='Type Name', tracking=True)
    shift = fields.Char(string='Shift', tracking=True)
    category = fields.Many2one('fleet.vehicle.model.category', string='Category', tracking=True)
    project_id = fields.Many2one('project.project', string="Project", tracking=True)
    vehicle_id = fields.Many2one(
        'fleet.vehicle',
        string="Vehicle",
        tracking=True,
        required=True
    )
    project_service_line_vehicle_ids = fields.Many2many(
        'fleet.vehicle',
        compute='_compute_service_line_vehicles',
        string="Project Vehicles"
    )
    
    daily_log_ids = fields.One2many('vehicle.daily.log', 'trip_id', string="Daily Logs")
    expense_ids = fields.One2many("project.expense", "trip_id", string="Trip Expenses")
    log_line_ids = fields.One2many('fleet.vehicle.advance.recovery', 'contract_id', string='Log Lines')
    fuel_log_ids = fields.One2many('vehicle.fuel.log', 'contract_id', string="Fuel Logs")
    amount = fields.Float(string="Amount", tracking=True)
    bilty_file = fields.Binary(string="Bilty File", attachment=True)
    bilty_file_name = fields.Char(string="Bilty Number")
    repair_order_ids = fields.One2many('repair.order', 'trip_id', string="Repair Orders")
    total_fuel = fields.Float(string="Total Fuel (Liters)", compute="_compute_fuel_totals", store=True)
    consumed_fuel = fields.Float(string="Consumed Fuel (Liters)")
    remaining_fuel = fields.Float(string="Remaining Fuel (Liters)", compute="_compute_remaining_fuel", store=True)
    origin_id = fields.Many2one('dev.city.registered', string="Origin", tracking=True)
    destination_id = fields.Many2one('dev.city.registered', string="Destination", tracking=True)

    purchaser_id = fields.Many2one('res.partner',related='project_id.partner_id', string='Client ok')
    
    @api.depends('fuel_log_ids.liter')
    def _compute_fuel_totals(self):
        for rec in self:
            total = 0.0
            for line in rec.fuel_log_ids:
                total += line.liter
            rec.total_fuel = total

    @api.depends('total_fuel', 'consumed_fuel')
    def _compute_remaining_fuel(self):
        for rec in self:
            rec.remaining_fuel = rec.total_fuel - rec.consumed_fuel if rec.total_fuel else 0.0
            
    # @api.model_create_multi
    # def create(self, vals_list):
    #     for vals in vals_list:
    #         if vals.get('name', 'New') == 'New':
    #             vals['name'] = self.env['ir.sequence'].next_by_code('fleet.vehicle.log.contract') or 'New'
    #     return super(FleetTripSheet, self).create(vals_list)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('mr_trip_no', 'New') == 'New':
                seq = self.env['ir.sequence'].next_by_code('fleet.vehicle.log.contract') or 'New'
                
                # Prepend Project Job No if available
                project_id = vals.get('project_id')
                if project_id:
                    project = self.env['project.project'].browse(project_id)
                    if project.job_no:
                        seq = f"{project.job_no}/{seq}"
                
                vals['mr_trip_no'] = seq
        res =  super().create(vals_list)
        print ("res====ppp==",res)
        print ("res====ppp==",res.project_id.partner_id)
        res._onchange_project_id_sync()
        res.purchaser_id = res.project_id.partner_id
        
        return res
    
    def button_running(self):
        self.status = 'running'

    def button_closed(self):
        self.status = 'closed'

    def button_outgoing(self):
        self.status = 'outgoing'

    def button_cancel(self):
        self.status = 'cancel'

    duration = fields.Integer(
        string="Duration (Days)",
        compute="_compute_duration",
        store=True
    )
    total_days = fields.Integer(
        string="Total Days",
        compute="_compute_duration",
        store=True
    )
    approved_by = fields.Many2one(
        'res.users',
        string="Approved By", tracking=True
    )

    @api.depends('start_date', 'expiration_date')
    def _compute_duration(self):
        for rec in self:
            if rec.start_date and rec.expiration_date:
                start = fields.Date.from_string(rec.start_date)
                end = fields.Date.from_string(rec.expiration_date)
                rec.duration = (end - start).days
                rec.total_days = rec.duration
            else:
                rec.duration = 0
                rec.total_days = 0

    def action_create_repair_order(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Repair Order',
            'res_model': 'repair.order',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_trip_id': self.id,
            },
        }
    @api.constrains('status', 'bilty_file', 'reporting_date')
    def _check_closed_requirements(self):
        for rec in self:
            if rec.status == 'closed':
                if not rec.reporting_date:
                    raise ValidationError("You cannot close the Trip without setting a Reporting Date.")
                if not rec.bilty_file:
                    raise ValidationError("You cannot close the Trip without uploading the Bilty File.")

    @api.constrains('start_date', 'expiration_date')
    def _check_dates(self):
        for rec in self:
            if rec.start_date and rec.expiration_date:
                if rec.expiration_date <= rec.start_date:
                    raise ValidationError(
                        _("Expiration Date must be greater than Start Date.")
                    )

    @api.constrains('reporting_date', 'date')
    def _check_reporting_date(self):
        for rec in self:
            if rec.reporting_date and rec.date:
                if rec.reporting_date.date() <= rec.date:
                    raise ValidationError(
                        _("Reporting Date must be after Expected Return Date.")
                    )

    @api.depends('project_id.service_line_ids.fleet_id')
    def _compute_service_line_vehicles(self):
        for rec in self:
            vehicle_ids = []
            if rec.project_id:
                for line in rec.project_id.service_line_ids:
                    if line.fleet_id:
                        vehicle_ids.append(line.fleet_id.id)
            rec.project_service_line_vehicle_ids = [(6, 0, vehicle_ids)]

    project_trip_counter = fields.Integer(string="Project Count", compute="_compute_project_count")

    def action_view_project_from_trip(self):
        for rec in self:
            projects = self.env['project.project'].search([('id', '=', rec.project_id.id)])
            action = self.env["ir.actions.actions"]._for_xml_id('project.open_view_project_all')
            if len(projects) > 1:
                action['domain'] = [('id', 'in', projects.ids)]
            elif len(projects) == 1:
                action['views'] = [(self.env.ref('project.edit_project').id, 'form')]
                action['res_id'] = projects.id
            else:
                action = {'type': 'ir.actions.act_window_close'}
            return action

    def _compute_project_count(self):
        for rec in self:
            rec.project_trip_counter = 1 if rec.project_id else 0

    def action_view_fuel_logs_from_contract(self):
        for rec in self:
            logs = self.env['vehicle.fuel.log'].search([('contract_id', '=', rec.id)])
            action = self.env["ir.actions.actions"]._for_xml_id(
                'dev_garage_workshop.action_vehicle_fuel_log')
            if len(logs) > 1:
                action['domain'] = [('id', 'in', logs.ids)]
            elif len(logs) == 1:
                action['views'] = [(self.env.ref('dev_garage_workshop.view_vehicle_fuel_log_form').id,
                                    'form')]
                action['res_id'] = logs.id
            else:
                action = {'type': 'ir.actions.act_window_close'}
            return action

    project_trip_counter = fields.Integer(string="Fuel Log Count", compute="_compute_fuel_log_count")

    def _compute_fuel_log_count(self):
        for rec in self:
            rec.project_trip_counter = self.env['vehicle.fuel.log'].search_count([('contract_id', '=', rec.id)])

    def action_view_log_lines(self):
        for rec in self:
            logs = rec.log_line_ids
            action = self.env["ir.actions.actions"]._for_xml_id(
                'dev_garage_workshop.action_fleet_vehicle_advance_recovery')
            if len(logs) > 1:
                action['domain'] = [('id', 'in', logs.ids)]
            elif len(logs) == 1:
                action['views'] = [(self.env.ref('dev_garage_workshop.view_fleet_vehicle_advance_recovery_form').id,
                                    'form')]
                action['res_id'] = logs.id
            else:
                action = {'type': 'ir.actions.act_window_close'}
            return action

    log_line_count = fields.Integer(string="Log Line Count", compute="_compute_log_line_count")

    def _compute_log_line_count(self):
        for rec in self:
            rec.log_line_count = len(rec.log_line_ids)

    @api.onchange('vehicle_id')
    def _onchange_vehicle_id_set_category(self):
        for rec in self:
            if rec.vehicle_id:
                rec.category = rec.vehicle_id.model_id.category_id
                rec.driver_id = rec.vehicle_id.driver_id if rec.vehicle_id.driver_id else False
            else:
                rec.category = False
                rec.driver_id = False

    @api.onchange('project_id')
    def _onchange_project_id_sync(self):
        """ Sync fields from Project including Client from Contract """
        print ("ggg==============")
        if self.project_id:
            if self.project_id.partner_id:
                self.purchaser_id = self.project_id.partner_id
            if self.project_id.origin_id:
                self.origin_id = self.project_id.origin_id
                self.start_location_id = self.project_id.origin_id
            if self.project_id.destination_id:
                self.destination_id = self.project_id.destination_id
            if self.project_id.sub_type_id:
                self.sub_type_id = self.project_id.sub_type_id
            if self.project_id.project_ref_no:
                self.client_ref = self.project_id.project_ref_no
            if self.project_id.segment_id:
                self.segment_id = self.project_id.segment_id

    attachment_count = fields.Integer(string='Attachment Trip Count', compute='_compute_attachment_count_trip')

    def _compute_attachment_count_trip(self):
        for rec in self:
            rec.attachment_count = self.env['ir.attachment'].search_count([
                ('res_model', '=', self._name),
                ('res_id', '=', rec.id)
            ])

    def action_view_attachments_trip(self):
        self.ensure_one()
        Attachment = self.env['ir.attachment']
        attachments = Attachment.search([
            ('res_model', '=', self._name),
            ('res_id', '=', self.id)
        ])
        if not attachments:
            return {'type': 'ir.actions.act_window_close'}
        action = self.env["ir.actions.actions"]._for_xml_id('base.action_attachment')
        action['domain'] = [
            ('res_model', '=', self._name),
            ('res_id', '=', self.id)
        ]
        if len(attachments) == 1:
            action['views'] = [(self.env.ref('base.view_attachment_form').id, 'form')]
            action['res_id'] = attachments.id

        return action

    def action_view_bilty_from_trip(self):
        for rec in self:
            attachments = self.env['ir.attachment'].search([
                ('res_model', '=', self._name),
                ('res_id', '=', rec.id),
                ('res_field', '=', 'bilty_file')
            ])
            if attachments:
                return {
                    'type': 'ir.actions.act_window',
                    'res_model': 'ir.attachment',
                    'domain': [('id', 'in', attachments.ids)],
                    'views': [(self.env.ref('mail.view_document_file_kanban').id, 'kanban'),
                              (self.env.ref('base.view_attachment_form').id, 'form'),
                              ],
                    'context': dict(self.env.context),
                }
            return {'type': 'ir.actions.act_window_close'}

    bilty_count = fields.Integer(compute="_compute_bilty_count")
    
    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
    )

    def _compute_bilty_count(self):
        for rec in self:
            rec.bilty_count = self.env['ir.attachment'].search_count([
                ('res_model', '=', self._name),
                ('res_id', '=', rec.id),
                ('res_field', '=', 'bilty_file')
            ])

    repair_order_count = fields.Integer(
        string="Repair Orders Count",
        compute="_compute_repair_order_count"
    )
    def action_view_repair_orders(self):
        self.ensure_one()
        repair_ids = self.repair_order_ids.ids
        action = self.env.ref("repair.action_repair_order_tree").sudo().read()[0]
        if len(repair_ids) > 1:
            action['domain'] = [('id', 'in', repair_ids)]
        elif len(repair_ids) == 1:
            action['views'] = [(self.env.ref('repair.view_repair_order_form').id, 'form')]
            action['res_id'] = repair_ids[0]
        else:
            return {'type': 'ir.actions.act_window_close'}
        return action

    def _compute_repair_order_count(self):
        for record in self:
            record.repair_order_count = len(record.repair_order_ids)

    # total_advance_amount = fields.Monetary(
    #     string="Total Advances / Recovery",
    #     compute="_compute_summary",
    #     currency_field="currency_id"
    # )
    # total_fuel_amount = fields.Monetary(
    #     string="Total Fuel",
    #     compute="_compute_summary",
    #     currency_field="currency_id"
    # )
    # total_trip_expense_amount = fields.Monetary(
    #     string="Total Trip Expenses",
    #     compute="_compute_summary",
    #     currency_field="currency_id"
    # )
    # total_trip_amount = fields.Monetary(
    #     string="P/L",
    #     compute="_compute_summary",
    #     currency_field="currency_id"
    # )
    total_trip_revenue_amount = fields.Monetary(string="Total Trip Revenue" , currency_field="currency_id")
    total_advance_amount = fields.Monetary(
        string="Total Advances / Recovery",
        compute="_compute_summary",
        store=True,
        currency_field="currency_id"
    )

    total_fuel_amount = fields.Monetary(
        string="Total Fuel",
        compute="_compute_summary",
        store=True,
        currency_field="currency_id"
        )

    total_trip_expense_amount = fields.Monetary(
        string="Total Trip Expenses",
        compute="_compute_summary",
        store=True,
        currency_field="currency_id"
        )

    total_trip_amount = fields.Monetary(
        string="P/L",
        compute="_compute_pl",
        store=True,
        currency_field="currency_id"
        )
    
        

    @api.depends('log_line_ids.amount', 'fuel_log_ids.amount', 'expense_ids.rate')
    def _compute_summary(self):
        for rec in self:
            total_advance = sum(line.amount or 0.0 for line in rec.log_line_ids)
            total_fuel = sum(line.amount or 0.0 for line in rec.fuel_log_ids)
            total_expenses = sum(exp.rate or 0.0 for exp in rec.expense_ids if exp.expense_for == 'trip')
            rec.total_advance_amount = total_advance
            rec.total_fuel_amount = total_fuel
            rec.total_trip_expense_amount = total_expenses

    @api.depends(
        'total_trip_revenue_amount',
        'total_fuel_amount',
        'total_trip_expense_amount'
    )
    def _compute_pl(self):
        for rec in self:
          

            rec.total_trip_amount = (
                (rec.total_trip_revenue_amount or 0.0)
                - (rec.total_fuel_amount or 0.0)
                - (rec.total_trip_expense_amount or 0.0)
            )





class VehicleDailyLog(models.Model):
    _name = "vehicle.daily.log"
    _description = "Vehicle Daily Log"

    trip_id = fields.Many2one('fleet.vehicle.log.contract', string="Trip")
    start_time = fields.Datetime(string="Start Time")
    end_time = fields.Datetime(string="End Time")
    total_days = fields.Float(string="Total Days", compute="_compute_total_time", store=True)
    total_hour = fields.Char(string="Total Hour", compute="_compute_total_time", store=True)
    starting_km = fields.Float(string="Starting Km")
    ending_km = fields.Float(string="Ending Km")
    total_km = fields.Float(string="Total Km", compute="_compute_total_km", store=True)
    remarks = fields.Text(string="Remarks")

    @api.depends('start_time', 'end_time')
    def _compute_total_time(self):
        for rec in self:
            if rec.start_time and rec.end_time:
                duration = rec.end_time - rec.start_time
                rec.total_days = duration.days + duration.seconds / 86400
                hours = duration.total_seconds() // 3600
                minutes = (duration.total_seconds() % 3600) // 60
                rec.total_hour = f"{int(hours):02d}:{int(minutes):02d}"
            else:
                rec.total_days = 0.0
                rec.total_hour = "00:00"

    @api.depends('starting_km', 'ending_km')
    def _compute_total_km(self):
        for rec in self:
            if rec.starting_km and rec.ending_km:
                rec.total_km = rec.ending_km - rec.starting_km
            else:
                rec.total_km = 0.0



class AccountMove(models.Model):
    _inherit = 'account.move'

    trip_id = fields.Many2one('fleet.vehicle.log.contract', string="Trip")

class RepairOrder(models.Model):
    _inherit = 'repair.order'

    trip_id = fields.Many2one('fleet.vehicle.log.contract',string="Trip Sheet",ondelete="cascade")
