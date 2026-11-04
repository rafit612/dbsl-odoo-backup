# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################
from odoo import models, fields,api,_
from odoo.exceptions import UserError
from odoo.exceptions import ValidationError

class SaleOrder(models.Model):
    _inherit = 'sale.order'

    contract_ids = fields.One2many(
        'workshop.quotation.contract',
        'sale_order_id',
        string='Contracts'
    )
    contract_id = fields.Many2one(
        'workshop.quotation.contract',
        string="Contract",
        readonly=True,
        copy=False
    )
    approved_by = fields.Many2one('res.users', string="Approved By", readonly=True)
    state = fields.Selection(selection_add=[
        ('waiting_approval', 'Waiting for Approval'),
        ('approved', 'Approved'),
    ], ondelete={'waiting_approval': 'set default', 'approved': 'set default'}, default='draft')
    contract_count = fields.Integer(string='Contract Count', compute='_compute_contract_count')
    description = fields.Html(string="Description")
    origin_id = fields.Many2one('dev.city.registered', string="Origin", tracking=True)
    destination_id = fields.Many2one('dev.city.registered', string="Destination", tracking=True)
    project_duration_value = fields.Integer(string="Project Duration")
    project_duration_unit = fields.Selection(
        [
            ('days', 'Days'),
            ('months', 'Months'),
            ('years', 'Years'),
        ],
        string="Duration Unit",
        default='days'
    )

    job_execution_id = fields.Many2one('job.execution',string="Job Execution")
    
    
    def action_view_project_ids(self):
        self.ensure_one()
        if not self.order_line:
            return {'type': 'ir.actions.act_window_close'}

        sorted_line = self.order_line.sorted('sequence')
        default_sale_line = next((
            sol for sol in sorted_line if sol.product_id.type == 'service'
        ), self.env['sale.order.line'])
        project_ids = self.project_ids
        print("project_ids========",project_ids)
        partner = self.partner_shipping_id or self.partner_id
        print("partner=======",partner)

        action = self.env['ir.actions.actions']._for_xml_id('project.open_view_project_all')
        action['domain'] = [
            '|',
            ('sale_order_id', '=', self.id),
            ('id', 'in', project_ids.ids),
        ]
        print("action============",action)
        action['context'] = {
            **self.env.context,
            'default_partner_id': partner.id,
            'default_sale_order_id': self.id,
            'default_reinvoiced_sale_order_id': self.id,
            'default_sale_line_id': default_sale_line.id,
            'default_allow_billable': 1,
            'from_sale_order_action': True,
            'default_job_execution_id': self.job_execution_id.id,
        }
        return action
        
        
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:

            if not vals.get("name") or vals["name"] == _("New"):
                
                partner = self.env["res.partner"].browse(vals.get("partner_id"))
                state = partner.state_id

                if not state or not state.code:
                    raise UserError(
                        _("Please configure 'Sale Order Prefix Code' "
                          "on the customer's state before creating a Sale Order.")
                    )

                prefix_code = state.code

                seq = self.env["ir.sequence"].next_by_code("sale.order") or "00001"
                seq = seq.replace("S", "")

                vals["name"] = f"CS-{prefix_code}-{seq}"

        return super().create(vals_list)
        
        
    @api.constrains('project_duration_value')
    def _check_project_duration_value(self):
        for record in self:
            if record.project_duration_value <= 0:
                raise ValidationError("Project Duration value must be greater than zero.")

    def action_send_mail_to_manager(self, **kwargs):
        template = self.env.ref('dev_garage_workshop.email_template_send_so_to_manager', raise_if_not_found=False)
        for order in self:
            if template:
                template.send_mail(order.id, force_send=True)
            order.state = 'waiting_approval'

    @api.model
    def order_url(self):
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        return f"{base_url}/web#id={self.id}&model=sale.order&view_type=form"

    @api.depends('contract_ids')
    def _compute_contract_count(self):
        for order in self:
            order.contract_count = len(order.contract_ids)

    def action_view_contracts(self):
        self.ensure_one()
        action = self.env.ref('dev_garage_workshop.action_workshop_contract').read()[0]
        if self.contract_count == 1:
            action['views'] = [(self.env.ref('dev_garage_workshop.view_workshop_contract_form').id, 'form')]
            action['res_id'] = self.contract_ids.id
        else:
            action['domain'] = [('sale_order_id', '=', self.id)]
        return action


    def action_approve(self):
        for order in self:
            if order.state not in ['draft', 'sent', 'waiting_approval']:
                raise UserError("Only draft or sent orders can be approved.")
            order.write({
                'state': 'approved',
                'approved_by': self.env.user.id,
            })
        return True

    def action_set_to_draft(self):
        for order in self:
            if order.state == 'waiting_approval':
                order.write({
                    'state': 'draft',
                    'signature': False,
                    'signed_by': False,
                    'signed_on': False,
                })

    def _confirmation_error_message(self):
        """ Return whether order can be confirmed or not if not then returm error message. """
        self.ensure_one()
        if self.state not in {'draft', 'sent','approved'}:
            return _("Some orders are not in a state requiring confirmation.")
        if any(
                not line.display_type
                and not line.is_downpayment
                and not line.product_id
                for line in self.order_line
        ):
            return _("A line on these orders missing a product, you cannot confirm it.")

        return False

    trip_count = fields.Integer(string="Trips", compute="_compute_trip_count")

    def _compute_trip_count(self):
        for order in self:
            projects = self.env['project.project'].search([('sale_order_id', '=', order.id)])
            trips = self.env['fleet.vehicle.log.contract'].search([('project_id', 'in', projects.ids)])
            order.trip_count = len(trips)

    def action_view_trips(self):
        self.ensure_one()
        # Find related projects
        projects = self.env['project.project'].search([('sale_order_id', '=', self.id)])
        # Find trips from those projects
        trip_ids = self.env['fleet.vehicle.log.contract'].search([('project_id', 'in', projects.ids)]).ids

        action = self.env.ref("dev_garage_workshop.action_fleet_trip_sheet_custom").sudo().read()[0]
        if len(trip_ids) > 1:
            action['domain'] = [('id', 'in', trip_ids)]
        elif len(trip_ids) == 1:
            action['views'] = [(self.env.ref('dev_garage_workshop.view_fleet_trip_sheet_form_custom').id, 'form')]
            action['res_id'] = trip_ids[0]
        else:
            return {'type': 'ir.actions.act_window_close'}
        return action

class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    is_changed = fields.Boolean(
        string="Changed Line",
        default=False
    )

    def write(self, vals):
        for line in self:
            if "price_unit" in vals:
                new_price = vals.get("price_unit")
                old_price = line.price_unit
                if new_price < old_price:
                    vals["is_changed"] = True
                else:
                    vals["is_changed"] = False
        return super(SaleOrderLine, self).write(vals)

class JobExecution(models.Model):
    _name = 'job.execution'
    _description = 'Job Execution'

    name = fields.Char(string="Name", required=True)
    # job_id = fields.Many2one('job.job', string="Job")
