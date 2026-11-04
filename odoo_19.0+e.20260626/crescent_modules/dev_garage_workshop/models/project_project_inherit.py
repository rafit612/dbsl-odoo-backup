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
from odoo.exceptions import UserError
from datetime import timedelta


class ProjectProjectStage(models.Model):
    _inherit = 'project.project.stage'


    is_qhsc_required = fields.Boolean(string="Is QHSC Required")
    is_done = fields.Boolean(string="Is Done Stage")

    @api.constrains('is_done')
    def _check_is_done(self):
        for stage in self:
            if stage.is_done:
                other_done_stages = self.search([('is_done', '=', True), ('id', '!=', stage.id)])
                if other_done_stages:
                    raise UserError(_("Only one stage can be marked as 'Is Done Stage'. '%s' is already marked as such.") % other_done_stages[0].name)


class ProjectProject(models.Model):
    _inherit = 'project.project'

    job_no = fields.Char(string="Job No")
    job_date = fields.Datetime(string="Job Date")
    service_line_ids = fields.One2many('project.service.line', 'project_id', string="Service Lines")
    segment_id = fields.Many2one('dev.segment', string="Segment")
    cost_center_id = fields.Many2one('account.analytic.account', string="Cost Center")
    work_order_id = fields.Many2one('workshop.quotation.contract',string="Contract")
    project_ref_no = fields.Char(string="Project Ref #")
    sub_type_id = fields.Many2one('contract.type', string="Service Type")
    sale_order_id = fields.Many2one('sale.order', string="Sale Order", compute='_compute_sale_order_id', store=True, readonly=True)
    origin_id = fields.Many2one('dev.city.registered', string="Origin", tracking=True)
    destination_id = fields.Many2one('dev.city.registered', string="Destination", tracking=True)
    job_execution_id = fields.Many2one('job.execution', string="Job Execution")
    project_status = fields.Selection([
        ('planned', 'Planned'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ], string="Project Status", default='planned')

    is_qhsc_required = fields.Boolean(
        string="Is QHSC Required",
        related="stage_id.is_qhsc_required",
        store=True
    )
    is_done = fields.Boolean(
        string="Is Done",
        related="stage_id.is_done",
        store=True
    )

    @api.depends('sale_line_id')
    def _compute_sale_order_id(self):
        for record in self:
            if record.sale_line_id:
                record.sale_order_id = record.sale_line_id.order_id
            elif not record.sale_order_id:
                record.sale_order_id = False

    @api.onchange('stage_id')
    def _onchange_stage_id_qhsc(self):
        if not self.stage_id:
            return

        # Check stage requirement
        if self.stage_id.is_qhsc_required:

            # User not allowed
            if not self.env.user.has_group('dev_garage_workshop.group_admin_qhse_id'):

                # Revert to previous stage
                self.stage_id = self._origin.stage_id.id if self._origin.stage_id else False

                return {
                    'warning': {
                        'title': _("Access Denied"),
                        'message': _(
                            "You are not allowed to move this record to the selected stage "
                            "because it requires QHSE rights."
                        )
                    }
                }



    ordered_by = fields.Many2one('res.partner', string="Ordered By")
    description1 = fields.Html(string=" Job Description")
    equipment_ids = fields.One2many(
        "dev.maintenance.equipment",
        "project_id",
        string="Equipments"
    )
    expense_ids = fields.One2many(
        "project.expense",
        "project_id",
        string="Expenses",
    )
    employee_work_ids = fields.One2many(
        'project.employee.work', 'project_id', string="Employee Works"
    )
    amount = fields.Monetary(
    string="Total Trip Revenue",
    compute="_compute_total_trip_revenue",
    store=True,
    currency_field="currency_id"
)
    trip_ids = fields.One2many(
    'fleet.vehicle.log.contract',
    'project_id',
    string="Trips"
)

    

    @api.onchange('sale_order_id')
    def _onchange_sale_order_id_sync(self):
        """ Update fields immediately in UI when Sale Order changes """
        if self.sale_order_id:
            order = self.sale_order_id
            self.origin_id = order.origin_id
            self.destination_id = order.destination_id
            self.project_ref_no = order.client_order_ref
            self.description1 = order.description
            self.work_order_id = order.contract_id
            if order.contract_id:
                self.sub_type_id = order.contract_id.type_id
                self.partner_id = order.contract_id.partner_id
            self.job_execution_id = order.job_execution_id

            # Update Job No prefix
            if self.job_no:
                seq = self.job_no.split('/')[-1]
                self.job_no = f"{order.name}/{seq}"
        else:
            # If Sale Order is cleared, remove the prefix from Job No
            if self.job_no and '/' in self.job_no:
                self.job_no = self.job_no.split('/')[-1]

    @api.onchange('work_order_id')
    def _onchange_work_order_id_set_service_type(self):
        """ Derive Service Type from Contract """
        if self.work_order_id:
            self.sub_type_id = self.work_order_id.type_id
            self.partner_id = self.work_order_id.partner_id

    @api.model_create_multi
    def create(self, vals_list):
        projects = super().create(vals_list)

        for project, vals in zip(projects, vals_list):
            # Auto Job No
            if not vals.get('job_no'):
                seq = self.env['ir.sequence'].next_by_code('project.project') or _('New')
                
                # Check for Sale Order (passed in vals or computed in project)
                so_id = vals.get('sale_order_id') or project.sale_order_id.id
                if so_id:
                    order = self.env['sale.order'].browse(so_id)
                    project.job_no = f"{order.name}/{seq}"
                else:
                    project.job_no = seq

            # Sync other Sale Order values if linked
            if project.sale_order_id:
                project._sync_with_sale_order()

        return projects

    def write(self, vals):
        res = super(ProjectProject, self).write(vals)
        if 'sale_order_id' in vals:
            self._sync_with_sale_order()
        return res

    def _sync_with_sale_order(self):
        """ Helper to sync fields from linked Sale Order """
        for rec in self:
            sync_vals = {}
            if rec.sale_order_id:
                order = rec.sale_order_id
                sync_vals.update({
                    'origin_id': order.origin_id.id,
                    'destination_id': order.destination_id.id,
                    'project_ref_no': order.client_order_ref,
                    'description1': order.description,
                    'work_order_id': order.contract_id.id if order.contract_id else False,
                    'sub_type_id': order.contract_id.type_id.id if (order.contract_id and order.contract_id.type_id) else False,
                    'partner_id': order.contract_id.partner_id.id if (order.contract_id and order.contract_id.partner_id) else rec.partner_id.id,
                    'job_execution_id': order.job_execution_id.id if order.job_execution_id else False,
                })
                # Check Job No prefix
                if rec.job_no:
                    seq = rec.job_no.split('/')[-1]
                    new_job_no = f"{order.name}/{seq}"
                    if rec.job_no != new_job_no:
                        sync_vals['job_no'] = new_job_no
            else:
                # If cleared, revert to sequence only
                if rec.job_no and '/' in rec.job_no:
                    sync_vals['job_no'] = rec.job_no.split('/')[-1]

            if sync_vals:
                super(ProjectProject, rec).write(sync_vals)

    total_vehicle = fields.Integer(string="Total Vehicle", compute="_compute_total_vehicle", store=True)

    @api.depends('service_line_ids.fleet_id')
    def _compute_total_vehicle(self):
        for project in self:
            project.total_vehicle = len(project.service_line_ids.mapped('fleet_id'))

    total_resources = fields.Integer(string="Total Resources", compute="_compute_total_resources", store=True)

    @api.depends('employee_work_ids.employee_id')
    def _compute_total_resources(self):
        for project in self:
            project.total_resources = len(project.employee_work_ids.mapped('employee_id'))

    total_equipment = fields.Integer(string="Total Equipment", compute="_compute_total_equipment", store=True)

    @api.depends('equipment_ids.equipment_id')
    def _compute_total_equipment(self):
        for project in self:
            project.total_equipment = len(project.equipment_ids.mapped('equipment_id'))

    # def action_create_trip_direct(self):
    #     self.ensure_one()

    #     if not self.service_line_ids:
    #         raise UserError("No vehicles found in Service Lines!")
    #     vehicle_ids = []
    #     for line in self.service_line_ids:
    #         if line.fleet_id:
    #             if line.fleet_id.sudo().exists():
    #                 vehicle_ids.append(line.fleet_id.id)
    #             else:
    #                 raise UserError(_("The vehicle selected in one of the service lines (ID %s) no longer exists.") % line.fleet_id.id)
        
    #     if not vehicle_ids:
    #         raise UserError(_("No valid vehicles found in Service Lines! Please ensure vehicles exist in the system."))

    #     trip_vals = {
    #         'project_id': self.id,
    #         'vehicle_id': vehicle_ids[0],
    #         'status': 'upcoming',
    #         'start_date': fields.Date.today(),
    #         'expiration_date': fields.Date.today() + timedelta(days=7),
    #         'vehicle_type': 'own',
    #         'owner_id': self.user_id.id if self.user_id else False,
    #         'purchaser_id': self.partner_id.id if self.partner_id else False,
    #         'reporting_date': fields.Datetime.now(),
    #         'sub_type_id': self.sub_type_id.id if self.sub_type_id else False,
    #         'start_location_id': self.origin_id.id,
    #         'destination_id': self.destination_id.id,
    #         'company_id': self.service_line_ids.filtered(lambda l: l.fleet_id.id == vehicle_ids[0]).fleet_id.sudo().company_id.id or self.company_id.id,
    #     }
    #     # print("ttt==========",trip_vals)
    #     self.env['fleet.vehicle.log.contract'].sudo().create(trip_vals)

    # def action_create_trip_direct(self):
    #     self.ensure_one()

    #     if not self.service_line_ids:
    #         raise UserError(_("No vehicles found in Service Lines!"))

    #     vehicles = self.env['fleet.vehicle']

    #     for line in self.service_line_ids:
    #         if line.fleet_id:
    #             vehicle = line.fleet_id.sudo().exists()
    #             if not vehicle:
    #                 raise UserError(
    #                     _("The vehicle selected in one of the service lines (ID %s) no longer exists.")
    #                     % line.fleet_id.id
    #                 )
    #             vehicles |= vehicle

    #     if not vehicles:
    #         raise UserError(_("No valid vehicles found in Service Lines!"))

    #     vehicle = vehicles[0]  # sudoed record

    #     trip_vals = {
    #         'project_id': self.id,
    #         'vehicle_id': vehicle.id,   # safe
    #         'status': 'upcoming',
    #         'start_date': fields.Date.today(),
    #         'expiration_date': fields.Date.today() + timedelta(days=7),
    #         'vehicle_type': 'own',
    #         'owner_id': self.user_id.id if self.user_id else False,
    #         'purchaser_id': self.partner_id.id if self.partner_id else False,
    #         'reporting_date': fields.Datetime.now(),
    #         'sub_type_id': self.sub_type_id.id if self.sub_type_id else False,
    #         'start_location_id': self.origin_id.id,
    #         'destination_id': self.destination_id.id,
    #         'company_id': vehicle.company_id.id or self.company_id.id,
    #     }

    #     self.env['fleet.vehicle.log.contract'].sudo().create(trip_vals)


    trip_counter = fields.Integer(string="Trip Count", compute="_compute_trip_count")

    def action_view_project_trips(self):
        for rec in self:
            trips = self.env['fleet.vehicle.log.contract'].search([('project_id', '=', rec.id)])
            action = self.env["ir.actions.actions"]._for_xml_id('dev_garage_workshop.action_fleet_trip_sheet_custom')
            if len(trips) > 1:
                action['domain'] = [('id', 'in', trips.ids)]
            elif len(trips) == 1:
                action['views'] = [(self.env.ref('dev_garage_workshop.view_fleet_trip_sheet_form_custom').id, 'form')]
                action['res_id'] = trips.id
            else:
                action = {'type': 'ir.actions.act_window_close'}
            return action

    def _compute_trip_count(self):
        for rec in self:
            rec.trip_counter = self.env['fleet.vehicle.log.contract'].search_count([('project_id', '=', rec.id)])

    def action_distribute_amount(self):
        for rec in self:
            trips = self.env['fleet.vehicle.log.contract'].search([('project_id', '=', rec.id)])
            if trips:
                per_trip_amount = rec.amount / len(trips) if len(trips) else 0.0
                for trip in trips:
                    if not trip.amount:  # only if empty
                        trip.amount = per_trip_amount

    def action_create_invoice(self):
        pass

    def action_open_project_qhsc_detail(self):
        if not self.env.user.has_group('dev_garage_workshop.group_admin_qhse_id'):
            raise UserError(_("You are not allowed to access QHSE details."))
        
        qhsc_line = self.env['project.qhsc.line'].search([('project_id', '=', self.id)], limit=1)
        
        context = {
            'default_project_id': self.id,
            'default_client_id': self.partner_id.id,
            'default_user_id': self.user_id.id,
            'default_job_no': self.job_no,
        }
        
        # Remove the logic to pre-fill lines here to avoid duplication with onchange_project_id
        if not qhsc_line:
            pass

        return {
            'name': 'QHSE Detail',
            'type': 'ir.actions.act_window',
            'res_model': 'project.qhsc.line',
            'view_mode': 'form',
            'res_id': qhsc_line.id if qhsc_line else False,
            'target': 'current',
            'context': context
        }

    qhsc_template_line_count = fields.Integer(
        string="QHSE Templates Count",
        compute='_compute_qhsc_template_line_count'
    )

    def _compute_qhsc_template_line_count(self):
        for rec in self:
            rec.qhsc_template_line_count = self.env['project.qhsc.template.line'].search_count([
                ('project_line_id.project_id', '=', rec.id)
            ])

    def action_open_qhsc_templates(self):
        self.ensure_one()
        template_lines = self.env['project.qhsc.template.line'].search([
            ('project_line_id.project_id', '=', self.id)
        ])
        if not template_lines:
            return {'type': 'ir.actions.act_window_close'}
        action = self.env["ir.actions.actions"]._for_xml_id(
            'dev_garage_workshop.action_project_qhsc_template_line_simple')
        action['domain'] = [('id', 'in', template_lines.ids)]
        return action
    

    @api.depends('trip_ids.total_trip_revenue_amount')
    def _compute_total_trip_revenue(self):
        for project in self:
            trips = self.env['fleet.vehicle.log.contract'].search([
                ('project_id', '=', project.id)
            ])
            project.amount = sum(trips.mapped('total_trip_revenue_amount'))
            print("project.amount================",project.amount)

class ProjectServiceLine(models.Model):
    _name = 'project.service.line'
    _description = 'Project Service Line'
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']

    project_id = fields.Many2one('project.project', string="Project")
    fleet_id = fields.Many2one('fleet.vehicle', string="Fleet")
    qty = fields.Float(string="Quantity")
    price = fields.Monetary(string="Price",currency_field="currency_id")
    driver = fields.Many2one('res.partner', string="Invisible Driver")
    employee_id = fields.Many2one('hr.employee', string="Driver")
    last_odometer = fields.Float(string="Last Odometer")
    status = fields.Selection([
        ('available', 'Available'),
        ('assigned', 'Assigned'),
        ('in_transit', 'In Transit / On Duty'),
        ('completed', 'Completed / Returned'),
        ('maintenance', 'Under Maintenance'),
        ('inactive', 'Inactive / Blocked'),
    ], string="Status", default='available', tracking=True)
    currency_id = fields.Many2one(
        'res.currency',
        string="Currency",
        default=lambda self: self.env.company.currency_id.id
    )

    @api.onchange('fleet_id')
    def _onchange_fleet_id_set_driver(self):
        for rec in self:
            rec.driver = rec.fleet_id.driver_id if rec.fleet_id and rec.fleet_id.driver_id else False
            rec.employee_id = rec.fleet_id.employee_id if rec.fleet_id and rec.fleet_id.employee_id else False

    def action_create_trip_direct(self):
        self.ensure_one()
        if not self.fleet_id:
            raise UserError(_("Please select a Fleet first!"))
            
        if not self.fleet_id.sudo().exists():
            raise UserError(_("The selected vehicle (ID %s) does not exist or has been deleted.") % self.fleet_id.id)

        project = self.project_id
        # # Ensure the vehicle is accessible and its data is flushed to avoid access errors
        # # during record creation, especially when triggered via automated flows like Sale Orders.
        # self.fleet_id.sudo().read(['name', 'company_id'])
        # self.env['fleet.vehicle'].flush_model(['company_id'])
        # if not project.sudo().exists():
        #     raise UserError(_("The project record (ID %s) does not exist or has been deleted.") % project.id)
        # print ("self.fleet_id========",self.fleet_id)
        # print ("self.fleet_id========",self.fleet_id.activity_user_id)
        trip_vals = {
            'project_id': project.id,
            'vehicle_id': self.fleet_id.id,
            'status': 'upcoming',
            'start_date': fields.Date.today(),
            'expiration_date': fields.Date.today() + timedelta(days=7),
            'vehicle_type': 'own',
            'owner_id': project.user_id.id if project.user_id else False,
            'purchaser_id': project.partner_id.id if project and project.partner_id else False,
            'employee_id': self.employee_id.id if self.employee_id else False,
            'reporting_date': fields.Datetime.now(),
            'sub_type_id': project.sub_type_id.id if project.sub_type_id else False,
            'start_location_id': project.origin_id.id,
            'origin_id': project.origin_id.id,
            'destination_id': project.destination_id.id,
            'driver_id': self.driver.id if self.driver else False,
            'total_trip_revenue_amount': self.price,
            'amount': self.price,
            'user_id':project.user_id and project.user_id.id or False,
            'company_id': self.fleet_id.sudo().company_id.id or project.company_id.id,
        }
        print("trip_vals====aaaa=========", trip_vals)
        trip = self.env['fleet.vehicle.log.contract'].sudo().create(trip_vals)
        print("trip=========", trip)
        # trip.purchaser_id = project.partner_id.id if project and project.partner_id else False
        return {
            'name': _('Trip'),
            'type': 'ir.actions.act_window',
            'res_model': 'fleet.vehicle.log.contract',
            'res_id': trip.id,
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'allowed_company_ids': self.env.user.company_ids.ids,
                'default_company_id': trip.company_id.id,
            }
        }


class ProjectEmployeeWork(models.Model):
    _name = 'project.employee.work'
    _description = 'Project Employee Work'
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']

    project_id = fields.Many2one('project.project', string="Project", ondelete='cascade')
    employee_id = fields.Many2one('hr.employee', string="Employee", required=True)
    employee_name = fields.Char(string="Employee Name")
    designation = fields.Char(string="Designation")

    planned_work = fields.Float(string="Planned Work (hrs)")
    actual_work = fields.Float(string="Actual Work (hrs)")
    per_hour_rate = fields.Monetary(
        string="Per Hour Rate",
        currency_field="currency_id"
    )
    amount = fields.Monetary(
        string="Amount",
        compute="_compute_amount",
        store=True,
        currency_field="currency_id"
    )
    status = fields.Selection([
        ('draft', 'Draft'),
        ('not_paid', 'Not Paid'),
        ('paid', 'Paid'),
    ], string="Status", default='draft', tracking=True)
    currency_id = fields.Many2one(
        'res.currency',
        string="Currency",
        default=lambda self: self.env.company.currency_id.id
    )

    @api.depends('actual_work', 'per_hour_rate')
    def _compute_amount(self):
        for rec in self:
            rec.amount = rec.actual_work * rec.per_hour_rate

    @api.onchange('employee_id')
    def _onchange_employee_id(self):
        for rec in self:
            if rec.employee_id:
                rec.employee_name = rec.employee_id.name or ''
                rec.designation = rec.employee_id.job_id.name or ''  # use job_id name
            else:
                rec.employee_name = ''
                rec.designation = ''


class ProjectQhscLine(models.Model):
    _name = "project.qhsc.line"
    _description = "Project QHSE Lines"
    _rec_name = 'project_id'
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']

    project_id = fields.Many2one('project.project', string="Project", required=True, ondelete='cascade')
    job_no = fields.Char(string="Job No", readonly=True)
    client_id = fields.Many2one('res.partner', string="Client", readonly=True)
    user_id = fields.Many2one('res.users', string="Project Manager", readonly=True)
    qhsc_template_line_ids = fields.One2many('project.qhsc.template.line', 'project_line_id', string="QHSE Templates")
    date = fields.Datetime(string="Date", default=fields.Datetime.now)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('completed', 'Completed'),
        ('cancel', 'Cancelled'),
    ], string="Status", default='draft')

    @api.onchange('project_id')
    def onchange_project_id(self):
        if self.project_id:
            self.client_id = self.project_id.partner_id.id
            self.user_id = self.project_id.user_id.id
            self.job_no = self.project_id.job_no
            
            # Load templates matching the client - only if lines are empty to avoid duplication
            if self.project_id.partner_id and not self.qhsc_template_line_ids:
                template_ids = self.env['qhsc.template'].search([('client_id', '=', self.project_id.partner_id.id)])
                if template_ids:
                    lines = []
                    for template in template_ids:
                        for t_line in template.template_line_ids.filtered(lambda l: not l.project_line_id):
                            lines.append((0, 0, {
                                'template_id': template.id,
                                'name': t_line.name,
                                'value': t_line.value,
                                'state': t_line.state,
                            }))
                    self.qhsc_template_line_ids = lines

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            # Auto-populate client details from project if not provided
            if vals.get('project_id') and not vals.get('client_id'):
                project = self.env['project.project'].browse(vals.get('project_id'))
                vals['client_id'] = project.partner_id.id
                vals['user_id'] = project.user_id.id
                vals['job_no'] = project.job_no

            # Load templates if client_id is present and no templates provided
            if vals.get('client_id') and not vals.get('qhsc_template_line_ids'):
                templates = self.env['qhsc.template'].search([('client_id', '=', vals.get('client_id'))])
                if templates:
                    template_lines = []
                    for temp in templates:
                        for t_line in temp.template_line_ids.filtered(lambda l: not l.project_line_id):
                            template_lines.append((0, 0, {
                                'template_id': temp.id,
                                'name': t_line.name,
                                'value': t_line.value,
                                'state': t_line.state,
                            }))
                    vals['qhsc_template_line_ids'] = template_lines
        return super(ProjectQhscLine, self).create(vals_list)
    
    def action_completed(self):
        self.state = 'completed'

    def action_cancel(self):
        self.state = 'cancel'

    def action_draft(self):
        self.state='draft'
        
    all_template_done = fields.Boolean(
        string="All Templates Done",
        compute="_compute_all_template_done",
        store=True
    )

    @api.depends('qhsc_template_line_ids.state')
    def _compute_all_template_done(self):
        for rec in self:
            if rec.qhsc_template_line_ids:
                rec.all_template_done = all(
                    line.state == 'done'
                    for line in rec.qhsc_template_line_ids
                )
            else:
                rec.all_template_done = False        
    def action_send_to_manager(self):
        for record in self:
            if not record.user_id or not record.user_id.email:
                raise UserError("Project Manager email is not set.")

            template = self.env.ref(
                'dev_garage_workshop.email_template_qhsc_send_manager',
                raise_if_not_found=False
            )

            if not template:
                raise UserError("Email template not found.")

            template.send_mail(record.id, force_send=True)

        return True

class ProjectQhscTemplateLine(models.Model):
    _name = "project.qhsc.template.line"
    _description = "Project QHSE Template Line"
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']

    project_line_id = fields.Many2one("project.qhsc.line", string="QHSC Line", ondelete="cascade")
    template_id = fields.Many2one("qhsc.template", string="Template", required=True)
    name = fields.Char(string="Name", required=True)
    value = fields.Char(string="Value", required=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('completed', 'Completed'),
         ('done', 'Done'),
         ('pending','Pending'),
        ('cancel', 'Cancelled'),
    ], default='pending', string="Status")

    def action_completed(self):
        self.state = 'done'

    def action_cancel(self):
        self.state = 'cancel'
    def action_done(self):
        self.state = 'done'

    def action_draft(self):
        self.state='pending'





